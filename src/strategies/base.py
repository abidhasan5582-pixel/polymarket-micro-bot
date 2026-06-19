from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from src.fees.advanced_filter import AdvancedFeeFilter, ExecutionContext, FeeDecision
from src.fees.breakeven import FeeBreakevenCalculator


class Side(Enum):
    YES = "YES"
    NO = "NO"


@dataclass
class TradeDecision:
    signal: bool = False
    side: Side = Side.YES
    expected_value_per_share: float = 0.0
    fee_per_share: float = 0.0
    entry_price: float = 0.0
    confidence: float = 0.0
    reason: str = ""
    fee_decision: FeeDecision | None = None
    forced_exit_price: float | None = None


class BaseStrategy(ABC):
    def __init__(
        self,
        breakeven_calc: FeeBreakevenCalculator,
        fee_filter: AdvancedFeeFilter | None = None,
    ) -> None:
        self.breakeven_calc = breakeven_calc
        self.fee_filter = fee_filter

    @abstractmethod
    async def evaluate(
        self,
        market_id: str,
        price: float,
        shares: float,
        estimated_true_prob: float | None = None,
    ) -> TradeDecision:
        ...

    def _check_edge(self, price: float, expected_value: float, shares: float, is_maker: bool = False) -> float:
        breakeven = self.breakeven_calc.calculate(entry_price=price, shares=shares, is_maker=is_maker)
        edge = expected_value - price - breakeven.min_edge_required
        return edge

    def _validate_fee(
        self,
        context: ExecutionContext,
        entry_price: float,
        shares: float,
        target_price: float | None = None,
        estimated_move: float | None = None,
    ) -> FeeDecision:
        if self.fee_filter is None:
            return FeeDecision(passed=True, reason="no_fee_filter")
        return self.fee_filter.evaluate(context, entry_price, shares, target_price, estimated_move)
