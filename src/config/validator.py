from __future__ import annotations

from src.config.loader import Settings


def validate_settings(settings: Settings) -> list[str]:
    errors: list[str] = []

    if settings.starting_capital <= 0:
        errors.append("starting_capital must be positive")

    if settings.max_position_size > settings.starting_capital:
        errors.append("max_position_size cannot exceed starting_capital")

    if settings.max_total_exposure > settings.starting_capital:
        errors.append("max_total_exposure cannot exceed starting_capital")

    if settings.max_position_size <= 0:
        errors.append("max_position_size must be positive")

    if settings.max_total_exposure <= 0:
        errors.append("max_total_exposure must be positive")

    if settings.max_daily_drawdown <= 0:
        errors.append("max_daily_drawdown must be positive")

    if settings.max_daily_fee_spend <= 0:
        errors.append("max_daily_fee_spend must be positive")

    if settings.fee_per_share_buy < 0:
        errors.append("fee_per_share_buy cannot be negative")

    if settings.fee_per_share_sell < 0:
        errors.append("fee_per_share_sell cannot be negative")

    if settings.min_fee_per_order < 0:
        errors.append("min_fee_per_order cannot be negative")

    if settings.max_fee_per_order < settings.min_fee_per_order:
        errors.append("max_fee_per_order must be >= min_fee_per_order")

    if settings.price_lower_bound >= settings.price_upper_bound:
        errors.append("price_lower_bound must be < price_upper_bound")

    if settings.min_liquidity <= 0:
        errors.append("min_liquidity must be positive")

    if not settings.demo_mode:
        if not settings.polymarket_api_key:
            errors.append("POLYMARKET_API_KEY required when demo_mode is false")
        if not settings.polymarket_private_key:
            errors.append("POLYMARKET_PRIVATE_KEY required when demo_mode is false")

    return errors
