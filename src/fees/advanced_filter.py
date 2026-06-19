from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from src.fees.calculator import PerShareCalculator
from src.fees.models import FeeModel
from src.utils.helpers import round_price, safe_div
from src.utils.logging import get_logger

logger = get_logger(__name__)


class ExecutionContext(Enum):
    MAKER_SPREAD = "maker_spread"
    STANDARD_TAKER = "standard_taker"
    BLIND_ALPHA = "blind_alpha"


@dataclass
class FeeDecision:
    passed: bool = False
    reason: str = ""
    forced_exit_price: float | None = None
    fee_drag_pct: float = 0.0
    total_fees: float = 0.0
    fee_per_share: float = 0.0


class AdvancedFeeFilter:
    def __init__(self, fee_model: FeeModel) -> None:
        self.fee_model = fee_model
        self.calculator = PerShareCalculator(fee_model)

    def evaluate(
        self,
        context: ExecutionContext,
        entry_price: float,
        shares: float,
        target_price: float | None = None,
        estimated_move: float | None = None,
    ) -> FeeDecision:
        if context == ExecutionContext.MAKER_SPREAD:
            return self._evaluate_maker_spread(entry_price, shares, target_price)

        if context == ExecutionContext.STANDARD_TAKER:
            return self._evaluate_standard_taker(entry_price, shares, target_price)

        if context == ExecutionContext.BLIND_ALPHA:
            return self._evaluate_blind_alpha(entry_price, shares, target_price, estimated_move)

        return FeeDecision(passed=False, reason="unknown_context")

    def _evaluate_maker_spread(
        self,
        entry_price: float,
        shares: float,
        target_price: float | None,
    ) -> FeeDecision:
        buy_fee = self.calculator.calculate_order_fee(shares, is_maker=True, is_buy=True)
        sell_fee = self.calculator.calculate_order_fee(shares, is_maker=True, is_buy=False)
        total_fees = round_price(buy_fee + sell_fee)

        if total_fees > 0.0:
            logger.warning(
                "maker_fee_security_warning",
                total_fees=total_fees,
                reason="maker context got non-zero fees — maker_discount may not be 1.0",
            )
            return FeeDecision(
                passed=False,
                reason=f"maker_fee_{total_fees:.4f}_not_zero",
                total_fees=total_fees,
            )

        expected_edge = abs(target_price - entry_price) if target_price and entry_price else 0.0
        if expected_edge > 0.0 or target_price is None:
            return FeeDecision(
                passed=True,
                reason="pure_spread_capture_zero_fees",
                fee_per_share=0.0,
                total_fees=0.0,
            )

        return FeeDecision(passed=False, reason=f"edge_{expected_edge:.4f}_not_positive")

    def _evaluate_standard_taker(
        self,
        entry_price: float,
        shares: float,
        target_price: float | None,
    ) -> FeeDecision:
        if target_price is None or entry_price <= 0:
            return FeeDecision(passed=False, reason="no_target_or_entry_price")

        buy_fee = self.calculator.calculate_order_fee(shares, is_maker=False, is_buy=True)
        sell_fee = self.calculator.calculate_order_fee(shares, is_maker=False, is_buy=False)
        total_fees = round_price(buy_fee + sell_fee)

        gross_profit = abs(target_price - entry_price) * shares
        if gross_profit <= 0:
            return FeeDecision(passed=False, reason="no_gross_profit", total_fees=total_fees)

        fee_drag_pct = round_price(safe_div(total_fees, gross_profit, 0.0) * 100.0)
        fee_per_share = round_price(safe_div(total_fees, shares, 0.0))

        breakeven_exit = round_price(entry_price + fee_per_share)
        side_is_yes = target_price > entry_price
        if side_is_yes:
            if target_price < breakeven_exit:
                edge_cents = round_price((target_price - entry_price) * 100.0)
                breakeven_cents = round_price((breakeven_exit - entry_price) * 100.0)
                return FeeDecision(
                    passed=False,
                    reason=f"edge_{edge_cents}c_below_breakeven_{breakeven_cents}c",
                    total_fees=total_fees,
                    fee_drag_pct=fee_drag_pct,
                    fee_per_share=fee_per_share,
                )
        else:
            if target_price > breakeven_exit:
                edge_cents = round_price((entry_price - target_price) * 100.0)
                breakeven_cents = round_price((entry_price - breakeven_exit) * 100.0)
                return FeeDecision(
                    passed=False,
                    reason=f"edge_{edge_cents}c_below_breakeven_{breakeven_cents}c",
                    total_fees=total_fees,
                    fee_drag_pct=fee_drag_pct,
                    fee_per_share=fee_per_share,
                )

        if fee_drag_pct > 30.0:
            return FeeDecision(
                passed=False,
                reason=f"fee_drag_{fee_drag_pct:.1f}%_exceeds_30%_threshold",
                total_fees=total_fees,
                fee_drag_pct=fee_drag_pct,
                fee_per_share=fee_per_share,
            )

        return FeeDecision(
            passed=True,
            reason=f"standard_taker_edge_positive_drag_{fee_drag_pct:.1f}%",
            total_fees=total_fees,
            fee_drag_pct=fee_drag_pct,
            fee_per_share=fee_per_share,
        )

    def _evaluate_blind_alpha(
        self,
        entry_price: float,
        shares: float,
        target_price: float | None,
        estimated_move: float | None,
    ) -> FeeDecision:
        buy_fee = self.calculator.calculate_order_fee(shares, is_maker=False, is_buy=True)
        if estimated_move is not None and estimated_move > 0:
            forced_exit = round_price(entry_price + (estimated_move * 0.5))
        elif target_price is not None:
            forced_exit = target_price
        else:
            forced_exit = entry_price

        logger.info(
            "blind_alpha_fee_bypass",
            entry=entry_price,
            forced_exit=forced_exit,
            entry_fee=buy_fee,
            estimated_move=estimated_move,
        )

        return FeeDecision(
            passed=True,
            reason="blind_alpha_entry_bypass",
            forced_exit_price=forced_exit,
            total_fees=buy_fee,
        )
