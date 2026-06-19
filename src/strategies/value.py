from __future__ import annotations

from src.fees.advanced_filter import AdvancedFeeFilter, ExecutionContext
from src.fees.breakeven import FeeBreakevenCalculator
from src.market.parser import MarketData, OrderbookData
from src.strategies.base import BaseStrategy, Side, TradeDecision
from src.utils.helpers import round_price
from src.utils.logging import get_logger

logger = get_logger(__name__)


class ValueStrategy(BaseStrategy):
    def __init__(
        self,
        breakeven_calc: FeeBreakevenCalculator,
        fee_filter: AdvancedFeeFilter | None = None,
        min_edge_multiplier: float = 2.0,
    ) -> None:
        super().__init__(breakeven_calc, fee_filter)
        self.min_edge_multiplier = min_edge_multiplier

    async def evaluate(
        self,
        market_id: str,
        price: float,
        shares: float,
        estimated_true_prob: float | None = None,
        is_maker: bool = False,
    ) -> TradeDecision:
        if estimated_true_prob is None:
            return TradeDecision(signal=False, reason="no_true_probability")

        edge = self._check_edge(price, estimated_true_prob, shares, is_maker)
        required_edge = self.breakeven_calc.calculate(price, shares, is_maker).min_edge_required * self.min_edge_multiplier

        if edge <= required_edge:
            logger.debug("value_strategy_rejected", market=market_id, edge=edge, required=required_edge)
            return TradeDecision(signal=False, reason=f"edge {edge:.4f} <= required {required_edge:.4f}")

        side = Side.YES if price < estimated_true_prob else Side.NO
        expected_value = estimated_true_prob if side == Side.YES else (1.0 - estimated_true_prob)
        target_exit = expected_value

        fee_check = self._validate_fee(
            ExecutionContext.STANDARD_TAKER,
            price, shares,
            target_price=target_exit,
        )
        if not fee_check.passed:
            return TradeDecision(signal=False, reason=f"fee_filter_rejected_{fee_check.reason}")

        return TradeDecision(
            signal=True,
            side=side,
            expected_value_per_share=round_price(expected_value),
            fee_per_share=round_price(self.breakeven_calc.calculate(price, shares, is_maker).fee_gap),
            entry_price=price,
            confidence=round_price(min(1.0, abs(price - estimated_true_prob) / price)),
            reason=f"value_edge_{edge:.4f}",
            fee_decision=fee_check,
        )
