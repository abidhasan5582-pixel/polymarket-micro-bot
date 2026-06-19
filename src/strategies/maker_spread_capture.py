from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.fees.advanced_filter import AdvancedFeeFilter, ExecutionContext
from src.fees.breakeven import FeeBreakevenCalculator
from src.fees.models import FeeModel
from src.market.parser import MarketData, OrderbookData
from src.strategies.base import BaseStrategy, Side, TradeDecision
from src.utils.logging import get_logger

logger = get_logger(__name__)


class MakerSpreadCapture(BaseStrategy):
    def __init__(
        self,
        breakeven_calc: FeeBreakevenCalculator,
        fee_model: FeeModel,
        fee_filter: AdvancedFeeFilter | None = None,
        min_spread_cents: float = 3.0,
        max_position_age_seconds: int = 300,
    ) -> None:
        from src.execution.order_builder import OrderBuilder

        super().__init__(breakeven_calc, fee_filter)
        self.fee_model = fee_model
        self.order_builder = OrderBuilder(fee_model)
        self.min_spread_cents = min_spread_cents
        self.max_position_age_seconds = max_position_age_seconds
        self.active_legs: dict[str, dict[str, Any]] = {}

    async def evaluate(
        self,
        market_id: str,
        price: float,
        shares: float,
        estimated_true_prob: float | None = None,
        is_maker: bool = False,
    ) -> TradeDecision:
        return TradeDecision(signal=False, reason="use_evaluate_spread")

    async def evaluate_spread(
        self,
        market: MarketData,
        orderbook: OrderbookData,
        portfolio: PortfolioManager,
    ) -> TradeDecision:
        from src.execution.order_builder import OrderType

        mid = market.condition_id
        if mid in self.active_legs:
            return TradeDecision(signal=False, reason="already_active")

        if orderbook.best_bid <= 0 or orderbook.best_ask <= 0:
            return TradeDecision(signal=False, reason="no_orderbook")

        spread = round((orderbook.best_ask - orderbook.best_bid) * 100, 2)
        if spread < self.min_spread_cents:
            return TradeDecision(signal=False, reason=f"spread_{spread}c_below_min_{self.min_spread_cents}c")

        fee_check = self._validate_fee(
            ExecutionContext.MAKER_SPREAD,
            orderbook.best_bid,
            1.0,
            target_price=orderbook.best_ask,
        )
        if not fee_check.passed:
            return TradeDecision(signal=False, reason=f"fee_filter_rejected_{fee_check.reason}")

        available_cash = portfolio.cash
        half_cash = available_cash / 2.0
        buy_price = orderbook.best_bid
        sell_price = orderbook.best_ask
        shares_buy = int(half_cash / buy_price) if buy_price > 0 else 0
        shares_sell = int(half_cash / sell_price) if sell_price > 0 else 0
        shares = min(shares_buy, shares_sell)
        if shares < 1:
            return TradeDecision(signal=False, reason="insufficient_capital")

        cost_buy = round(shares * buy_price, 2)
        cost_sell = round(shares * sell_price, 2)
        reserved = cost_buy + cost_sell
        if reserved > available_cash:
            scale = available_cash / reserved
            shares = max(1, int(shares * scale))

        token_id = market.token_ids[0] if market.token_ids else ""
        buy_order = self.order_builder.build_order(
            market_id=market.id,
            condition_id=mid,
            token_id=token_id,
            side=Side.YES,
            entry_price=buy_price,
            shares=float(shares),
            prefer_limit=True,
        )
        buy_order.is_maker = True
        buy_order.order_type = OrderType.LIMIT

        sell_order = self.order_builder.build_order(
            market_id=market.id,
            condition_id=mid,
            token_id=token_id,
            side=Side.NO,
            entry_price=sell_price,
            shares=float(shares),
            prefer_limit=True,
        )
        sell_order.is_maker = True
        sell_order.order_type = OrderType.LIMIT

        self.active_legs[mid] = {
            "market_id": market.id,
            "condition_id": mid,
            "token_id": token_id,
            "buy_order": buy_order,
            "sell_order": sell_order,
            "buy_price": buy_price,
            "sell_price": sell_price,
            "shares": shares,
            "reserved": round(shares * (buy_price + sell_price), 2),
            "placed_at": datetime.now(timezone.utc).isoformat(),
        }

        logger.info(
            "maker_spread_legs_placed",
            market=market.question[:40],
            buy_at=buy_price,
            sell_at=sell_price,
            shares=shares,
            spread_cents=spread,
        )

        return TradeDecision(
            signal=True,
            side=Side.YES,
            expected_value_per_share=round(sell_price - buy_price, 4),
            entry_price=buy_price,
            fee_per_share=0.0,
            confidence=0.9,
            reason=f"maker_spread_{spread}c",
        )

    def check_filled_leg(self, condition_id: str, side: str) -> None:
        leg = self.active_legs.get(condition_id)
        if leg is None:
            return
        side_key = "buy_order" if side == "YES" else "sell_order"
        other_key = "sell_order" if side == "YES" else "buy_order"
        logger.info(
            "maker_leg_filled",
            condition_id=condition_id,
            side=side,
            cancel_side=other_key,
        )
        del self.active_legs[condition_id]

    def cancel_stale_legs(self) -> list[dict[str, Any]]:
        now = datetime.now(timezone.utc)
        stale: list[str] = []
        for mid, leg in self.active_legs.items():
            placed = datetime.fromisoformat(leg["placed_at"])
            age = (now - placed).total_seconds()
            if age > self.max_position_age_seconds:
                stale.append(mid)
        result: list[dict[str, Any]] = []
        for mid in stale:
            leg = self.active_legs.pop(mid)
            result.append(leg)
            logger.info("maker_leg_expired", condition_id=mid, age=self.max_position_age_seconds)
        return result

    @property
    def reserved_capital(self) -> float:
        return round(sum(leg["reserved"] for leg in self.active_legs.values()), 2)
