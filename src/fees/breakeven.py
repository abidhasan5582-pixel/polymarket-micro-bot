from __future__ import annotations

from src.fees.models import BreakevenResult, FeeModel
from src.utils.helpers import clamp, round_price, safe_div


class FeeBreakevenCalculator:
    def __init__(self, fee_model: FeeModel) -> None:
        self.fee_model = fee_model

    def calculate(
        self,
        entry_price: float,
        shares: float,
        is_maker: bool = False,
    ) -> BreakevenResult:
        buy_fee = self._calculate_single_leg_fee(shares, is_maker, is_buy=True)
        sell_fee = self._calculate_single_leg_fee(shares, is_maker, is_buy=False)
        total_fees = round_price(buy_fee + sell_fee)
        fee_per_share = round_price(safe_div(total_fees, shares, 0.0))

        min_exit = round_price(entry_price + fee_per_share)
        min_exit_capped = clamp(min_exit, 0.0, 1.0)

        breakeven_exit_without_fees = round_price(entry_price)
        edge_required = round_price(min_exit_capped - breakeven_exit_without_fees)
        fee_gap = round_price(fee_per_share)

        return BreakevenResult(
            min_profitable_exit_price=min_exit_capped,
            min_edge_required=max(0.0, edge_required),
            breakeven_exit_without_fees=breakeven_exit_without_fees,
            fee_gap=fee_gap,
        )

    def _calculate_single_leg_fee(self, shares: float, is_maker: bool, is_buy: bool) -> float:
        rate = self.fee_model.fee_per_share_buy if is_buy else self.fee_model.fee_per_share_sell
        discount = self.fee_model.maker_discount if is_maker else 0.0
        raw = shares * rate * (1.0 - discount)
        if raw <= 0.0:
            return 0.0
        return max(self.fee_model.min_fee_per_order, min(self.fee_model.max_fee_per_order, raw))
