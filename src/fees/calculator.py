from __future__ import annotations

from src.fees.models import FeeModel, TradeResult
from src.utils.helpers import round_price, round_shares, safe_div


class PerShareCalculator:
    def __init__(self, fee_model: FeeModel) -> None:
        self.fee_model = fee_model

    def calculate_order_fee(
        self,
        shares: float,
        is_maker: bool = False,
        is_buy: bool = True,
    ) -> float:
        rate = self.fee_model.fee_per_share_buy if is_buy else self.fee_model.fee_per_share_sell
        discount = self.fee_model.maker_discount if is_maker else 0.0
        raw_fee = shares * rate * (1.0 - discount)
        if raw_fee <= 0.0:
            return 0.0
        clamped = max(self.fee_model.min_fee_per_order, min(self.fee_model.max_fee_per_order, raw_fee))
        return round_price(clamped)

    def calculate_round_trip_fees(
        self,
        shares: float,
        is_maker_buy: bool = False,
        is_maker_sell: bool = False,
    ) -> float:
        buy_fee = self.calculate_order_fee(shares, is_maker=is_maker_buy, is_buy=True)
        sell_fee = self.calculate_order_fee(shares, is_maker=is_maker_sell, is_buy=False)
        resolve_fee = shares * self.fee_model.fee_per_share_resolve
        return round_price(buy_fee + sell_fee + resolve_fee)

    def calculate_trade_result(
        self,
        entry_price: float,
        exit_price: float,
        shares: float,
        is_maker_buy: bool = False,
        is_maker_sell: bool = False,
    ) -> TradeResult:
        gross_pnl = (exit_price - entry_price) * shares
        total_fees = self.calculate_round_trip_fees(shares, is_maker_buy=is_maker_buy, is_maker_sell=is_maker_sell)
        net_pnl = round_price(gross_pnl - total_fees)
        fee_per_share = round_price(safe_div(total_fees, shares))
        cost_basis = entry_price * shares
        fee_drag_pct = round_price(safe_div(total_fees, cost_basis + total_fees, 0.0) * 100.0)

        return TradeResult(
            gross_pnl=round_price(gross_pnl),
            net_pnl=net_pnl,
            total_fees=total_fees,
            fee_per_share=fee_per_share,
            fee_drag_pct=fee_drag_pct,
            entry_price=entry_price,
            exit_price=exit_price,
            shares=round_shares(shares),
            is_winner=net_pnl > 0,
        )
