from __future__ import annotations

from src.config.loader import Settings
from src.utils.helpers import clamp, round_price, round_shares, safe_div


class MicroLimits:
    def __init__(self, settings: Settings) -> None:
        self.max_position_size = settings.max_position_size
        self.max_total_exposure = settings.max_total_exposure
        self.max_daily_drawdown = settings.max_daily_drawdown
        self.max_daily_fee_spend = settings.max_daily_fee_spend
        self.max_consecutive_losses = settings.max_consecutive_losses
        self.starting_capital = settings.starting_capital
        self.min_fee_per_order = settings.min_fee_per_order

    def calculate_size(self, budget: float, entry_price: float) -> float:
        if entry_price <= 0:
            return 0.0
        raw_shares = budget / entry_price
        return round_shares(clamp(raw_shares, 0.0, raw_shares))

    def calculate_max_share_size(self, entry_price: float, current_exposure: float) -> float:
        if entry_price <= 0:
            return 0.0
        available_slots = (self.max_total_exposure - current_exposure) / self.max_position_size
        if available_slots <= 0:
            return 0.0
        budget = min(self.max_position_size, self.max_total_exposure - current_exposure)
        if budget <= 0:
            return 0.0
        return self.calculate_size(budget, entry_price)

    def validate_position(self, shares: float, entry_price: float, current_cash: float) -> tuple[bool, str]:
        cost = round_price(shares * entry_price)
        if cost > current_cash:
            return False, f"cost_{cost}_exceeds_cash_{current_cash}"
        if cost > self.max_position_size:
            return False, f"cost_{cost}_exceeds_max_position_{self.max_position_size}"
        if cost <= 0:
            return False, "zero_or_negative_cost"
        if cost < self.min_fee_per_order * 2:
            return False, f"cost_{cost}_too_small_relative_to_min_fee_{self.min_fee_per_order}"
        return True, "ok"
