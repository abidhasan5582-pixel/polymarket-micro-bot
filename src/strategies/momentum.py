from __future__ import annotations

from src.fees.advanced_filter import AdvancedFeeFilter, ExecutionContext
from src.fees.breakeven import FeeBreakevenCalculator
from src.strategies.base import BaseStrategy, Side, TradeDecision
from src.utils.helpers import round_price
from src.utils.logging import get_logger

logger = get_logger(__name__)


class MomentumStrategy(BaseStrategy):
    def __init__(
        self,
        breakeven_calc: FeeBreakevenCalculator,
        fee_filter: AdvancedFeeFilter | None = None,
        fast_window: int = 5,
        slow_window: int = 20,
    ) -> None:
        super().__init__(breakeven_calc, fee_filter)
        self.fast_window = fast_window
        self.slow_window = slow_window
        self._price_history: dict[str, list[float]] = {}

    def record_price(self, market_id: str, price: float) -> None:
        if market_id not in self._price_history:
            self._price_history[market_id] = []
        self._price_history[market_id].append(price)
        if len(self._price_history[market_id]) > self.slow_window * 2:
            self._price_history[market_id] = self._price_history[market_id][-self.slow_window * 2:]

    async def evaluate(
        self,
        market_id: str,
        price: float,
        shares: float,
        estimated_true_prob: float | None = None,
        is_maker: bool = False,
    ) -> TradeDecision:
        history = self._price_history.get(market_id, [])
        if len(history) < self.slow_window:
            return TradeDecision(signal=False, reason="insufficient_history")

        fast_prices = history[-self.fast_window:]
        slow_prices = history[-self.slow_window:]

        fast_ma = sum(fast_prices) / len(fast_prices)
        slow_ma = sum(slow_prices) / len(slow_prices)

        crossover = fast_ma - slow_ma
        abs_crossover = abs(crossover)

        if abs_crossover < 0.005:
            return TradeDecision(signal=False, reason=f"crossover_{abs_crossover:.4f}_too_small")

        projected_price = price + crossover
        edge = self._check_edge(price, projected_price, shares, is_maker)

        if edge <= 0:
            return TradeDecision(signal=False, reason=f"edge_{edge:.4f}_not_profitable_after_fees")

        side = Side.YES if crossover > 0 else Side.NO
        expected_value = projected_price if side == Side.YES else (1.0 - projected_price)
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
            confidence=round_price(min(1.0, abs_crossover / 0.05)),
            reason=f"momentum_crossover_{crossover:.4f}",
            fee_decision=fee_check,
        )
