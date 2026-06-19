from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.fees.advanced_filter import AdvancedFeeFilter, ExecutionContext
from src.fees.breakeven import FeeBreakevenCalculator
from src.fees.models import FeeModel
from src.market.parser import MarketData, OrderbookData
from src.strategies.base import BaseStrategy, Side, TradeDecision
from src.utils.helpers import round_price
from src.utils.logging import get_logger

logger = get_logger(__name__)


class OrderbookSnapshot:
    def __init__(self, bid_size: float, ask_size: float, best_bid: float, best_ask: float) -> None:
        self.bid_size = bid_size
        self.ask_size = ask_size
        self.best_bid = best_bid
        self.best_ask = best_ask
        self.imbalance_ratio = (bid_size / ask_size) if ask_size > 0 else 999.0


class WhaleAbsorption(BaseStrategy):
    def __init__(
        self,
        breakeven_calc: FeeBreakevenCalculator,
        fee_model: FeeModel,
        fee_filter: AdvancedFeeFilter | None = None,
        min_whale_size_usd: float = 50.0,
        absorption_timeout_seconds: int = 10,
        min_rebound_edge_cents: float = 4.0,
    ) -> None:
        super().__init__(breakeven_calc, fee_filter)
        self.fee_model = fee_model
        self.min_whale_size_usd = min_whale_size_usd
        self.absorption_timeout_seconds = absorption_timeout_seconds
        self.min_rebound_edge_cents = min_rebound_edge_cents
        self._previous_snapshots: dict[str, OrderbookSnapshot] = {}
        self._whale_alerts: dict[str, dict[str, Any]] = {}

    async def evaluate(
        self,
        market_id: str,
        price: float,
        shares: float,
        estimated_true_prob: float | None = None,
        is_maker: bool = False,
    ) -> TradeDecision:
        return TradeDecision(signal=False, reason="use_evaluate_orderbook")

    async def evaluate_orderbook(
        self,
        market: MarketData,
        orderbook: OrderbookData,
        available_cash: float,
    ) -> TradeDecision:
        mid = market.condition_id
        total_bid_size = sum(level.size for level in orderbook.bids)
        total_ask_size = sum(level.size for level in orderbook.asks)

        snapshot = OrderbookSnapshot(
            bid_size=total_bid_size,
            ask_size=total_ask_size,
            best_bid=orderbook.best_bid,
            best_ask=orderbook.best_ask,
        )

        prev = self._previous_snapshots.get(mid)
        self._previous_snapshots[mid] = snapshot

        if prev is None:
            return TradeDecision(signal=False, reason="first_snapshot")

        decision = self._check_whale_entry(mid, snapshot, prev, market, orderbook, available_cash)
        if decision is not None and decision.signal:
            return decision

        decision = self._check_absorption_rebound(mid, snapshot, orderbook, available_cash)
        if decision is not None and decision.signal:
            return decision

        self._prune_stale_alerts()
        return TradeDecision(signal=False, reason="no_whale_pattern")

    def _check_whale_entry(
        self,
        mid: str,
        snapshot: OrderbookSnapshot,
        prev: OrderbookSnapshot,
        market: MarketData,
        orderbook: OrderbookData,
        available_cash: float,
    ) -> TradeDecision | None:
        ask_delta = snapshot.ask_size - prev.ask_size
        bid_delta = snapshot.bid_size - prev.bid_size

        whale_on_ask = ask_delta > 0 and (ask_delta * orderbook.best_ask) >= self.min_whale_size_usd
        whale_on_bid = bid_delta > 0 and (bid_delta * orderbook.best_bid) >= self.min_whale_size_usd

        if not whale_on_ask and not whale_on_bid:
            return None

        whale_side = "ask" if whale_on_ask else "bid"
        whale_size = ask_delta if whale_on_ask else bid_delta
        whale_price = orderbook.best_ask if whale_on_ask else orderbook.best_bid
        whale_value = round(whale_size * whale_price, 2)

        self._whale_alerts[mid] = {
            "condition_id": mid,
            "market_question": market.question,
            "whale_side": whale_side,
            "whale_size_shares": whale_size,
            "whale_value_usd": whale_value,
            "whale_price": whale_price,
            "detected_at": datetime.now(timezone.utc).isoformat(),
        }

        logger.info(
            "whale_detected",
            market=market.question[:40],
            side=whale_side,
            shares=round(whale_size, 1),
            value=whale_value,
        )

        return None

    def _check_absorption_rebound(
        self,
        mid: str,
        snapshot: OrderbookSnapshot,
        orderbook: OrderbookData,
        available_cash: float,
    ) -> TradeDecision | None:
        alert = self._whale_alerts.get(mid)
        if alert is None:
            return None

        detected_at = datetime.fromisoformat(alert["detected_at"])
        elapsed = (datetime.now(timezone.utc) - detected_at).total_seconds()
        if elapsed > self.absorption_timeout_seconds:
            del self._whale_alerts[mid]
            return None

        if alert["whale_side"] == "ask":
            bid_recovered = snapshot.bid_size > 0 and snapshot.best_bid > alert["whale_price"]
            if not bid_recovered:
                return None

            entry_price = orderbook.best_ask
            exit_target = round_price(entry_price + (self.min_rebound_edge_cents / 100.0))
            if entry_price <= 0 or available_cash < self.min_whale_size_usd * 0.1:
                return None

            shares = int(available_cash / entry_price)
            if shares < 1:
                return None

            fee_check = self._validate_fee(
                ExecutionContext.STANDARD_TAKER,
                entry_price, float(shares),
                target_price=exit_target,
            )
            if not fee_check.passed:
                logger.debug("whale_rejected_by_fee_filter", reason=fee_check.reason)
                return TradeDecision(signal=False, reason=f"whale_fee_rejected_{fee_check.reason}")

            logger.info(
                "whale_absorption_buy",
                market=alert["market_question"][:40],
                entry=entry_price,
                target=exit_target,
                shares=shares,
            )
            del self._whale_alerts[mid]

            return TradeDecision(
                signal=True,
                side=Side.YES,
                entry_price=entry_price,
                expected_value_per_share=round_price(exit_target),
                fee_per_share=0.02,
                confidence=0.75,
                reason=f"whale_absorption_buy_{entry_price:.4f}",
                fee_decision=fee_check,
            )

        else:
            ask_recovered = snapshot.ask_size > 0 and snapshot.best_ask < alert["whale_price"]
            if not ask_recovered:
                return None

            entry_price = orderbook.best_bid
            exit_target = round_price(entry_price - (self.min_rebound_edge_cents / 100.0))
            if entry_price <= 0 or available_cash < self.min_whale_size_usd * 0.1:
                return None

            shares = int(available_cash / entry_price)
            if shares < 1:
                return None

            fee_check = self._validate_fee(
                ExecutionContext.STANDARD_TAKER,
                entry_price, float(shares),
                target_price=exit_target,
            )
            if not fee_check.passed:
                logger.debug("whale_rejected_by_fee_filter", reason=fee_check.reason)
                return TradeDecision(signal=False, reason=f"whale_fee_rejected_{fee_check.reason}")

            logger.info(
                "whale_absorption_sell",
                market=alert["market_question"][:40],
                entry=entry_price,
                target=exit_target,
                shares=shares,
            )
            del self._whale_alerts[mid]

            return TradeDecision(
                signal=True,
                side=Side.NO,
                entry_price=entry_price,
                expected_value_per_share=round_price(exit_target),
                fee_per_share=0.02,
                confidence=0.75,
                reason=f"whale_absorption_sell_{entry_price:.4f}",
                fee_decision=fee_check,
            )

    def _prune_stale_alerts(self) -> None:
        now = datetime.now(timezone.utc)
        stale = [
            mid for mid, alert in self._whale_alerts.items()
            if (now - datetime.fromisoformat(alert["detected_at"])).total_seconds() > self.absorption_timeout_seconds
        ]
        for mid in stale:
            del self._whale_alerts[mid]
