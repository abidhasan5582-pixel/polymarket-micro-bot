from __future__ import annotations

from src.fees.advanced_filter import AdvancedFeeFilter, ExecutionContext
from src.fees.breakeven import FeeBreakevenCalculator
from src.strategies.base import BaseStrategy, Side, TradeDecision
from src.utils.helpers import round_price
from src.utils.logging import get_logger

logger = get_logger(__name__)


class MeanReversionStrategy(BaseStrategy):
    def __init__(
        self,
        breakeven_calc: FeeBreakevenCalculator,
        fee_filter: AdvancedFeeFilter | None = None,
        window: int = 20,
        deviation_threshold: float = 2.0,
    ) -> None:
        super().__init__(breakeven_calc, fee_filter)
        self.window = window
        self.deviation_threshold = deviation_threshold
        self._price_history: dict[str, list[float]] = {}

    def record_price(self, market_id: str, price: float) -> None:
        if market_id not in self._price_history:
            self._price_history[market_id] = []
        self._price_history[market_id].append(price)
        if len(self._price_history[market_id]) > self.window * 2:
            self._price_history[market_id] = self._price_history[market_id][-self.window * 2:]

    async def evaluate(
        self,
        market_id: str,
        price: float,
        shares: float,
        estimated_true_prob: float | None = None,
        is_maker: bool = False,
    ) -> TradeDecision:
        history = self._price_history.get(market_id, [])
        if len(history) < self.window:
            return TradeDecision(signal=False, reason="insufficient_history")

        recent = history[-self.window:]
        mean_price = sum(recent) / len(recent)
        variance = sum((p - mean_price) ** 2 for p in recent) / len(recent)
        std_dev = variance ** 0.5

        if std_dev == 0:
            return TradeDecision(signal=False, reason="zero_volatility")

        z_score = (price - mean_price) / std_dev
        abs_z = abs(z_score)

        if abs_z < self.deviation_threshold:
            return TradeDecision(signal=False, reason=f"z_score_{abs_z:.2f}_below_threshold")

        expected_reversion = mean_price
        edge = self._check_edge(price, expected_reversion, shares, is_maker)

        if edge <= 0:
            return TradeDecision(signal=False, reason=f"edge_{edge:.4f}_not_profitable_after_fees")

        side = Side.YES if z_score < 0 else Side.NO
        expected_value = mean_price if side == Side.YES else (1.0 - mean_price)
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
            confidence=round_price(min(1.0, abs_z / 5.0)),
            reason=f"mean_reversion_z_{abs_z:.2f}",
            fee_decision=fee_check,
        )
