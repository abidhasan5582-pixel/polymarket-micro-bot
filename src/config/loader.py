from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        extra="ignore",
    )

    # Polymarket
    polymarket_api_key: str = ""
    polymarket_private_key: str = ""
    polymarket_chain_id: int = 137
    polymarket_base_url: str = "https://clob.polymarket.com"

    # Telegram
    telegram_bot_token: str = ""
    telegram_allowed_ids: list[int] = []

    # Mode
    demo_mode: bool = True

    # Bankroll
    starting_capital: float = 30.0

    # Fees
    fee_per_share_buy: float = 0.02
    fee_per_share_sell: float = 0.02
    fee_per_share_resolve: float = 0.00
    maker_discount: float = 1.0
    min_fee_per_order: float = 0.05
    max_fee_per_order: float = 5.0

    # Scanner
    scanner_max_pages: int = 5

    # Risk
    max_position_size: float = 5.0
    max_total_exposure: float = 20.0
    max_daily_drawdown: float = 3.0
    max_daily_fee_spend: float = 0.50
    max_consecutive_losses: int = 3
    min_liquidity: float = 500.0
    price_lower_bound: float = 0.10
    price_upper_bound: float = 0.90
    pre_resolution_exit_hours: int = 48

    # Dashboard
    dashboard_host: str = "0.0.0.0"
    dashboard_port: int = 8080

    # Strategies
    enabled_strategies: list[str] = ["value", "mean_reversion", "momentum", "maker_spread_capture", "news_spike_sniper", "whale_absorption"]
    value_min_edge_multiplier: float = 2.0
    mean_reversion_window: int = 20
    mean_reversion_deviation_threshold: float = 2.0
    momentum_fast_window: int = 5
    momentum_slow_window: int = 20

    # Maker Spread Capture
    maker_spread_min_spread_cents: float = 3.0
    maker_spread_max_position_age_seconds: int = 300

    # News Spike Sniper
    news_spike_api_key: str = ""
    news_spike_keyword_mapping: str = "config/keywords.yaml"
    news_spike_max_slippage_cents: float = 5.0
    news_spike_auto_exit_seconds: int = 45

    # Whale Absorption
    whale_min_size_usd: float = 50.0
    whale_absorption_timeout_seconds: int = 10
    whale_min_rebound_edge_cents: float = 4.0

    @classmethod
    def from_yaml_and_env(cls, yaml_path: str | Path = "config/settings.yaml") -> Settings:
        yaml_path = Path(yaml_path)
        dotenv_path = yaml_path.parent.parent / ".env"
        if dotenv_path.exists():
            load_dotenv(dotenv_path)
        yaml_values: dict[str, Any] = {}
        if yaml_path.exists():
            with open(yaml_path) as f:
                raw = yaml.safe_load(f) or {}
            yaml_values = _flatten_yaml(raw)
        env_values: dict[str, Any] = {}
        for k, v in os.environ.items():
            if k.startswith("POLYMARKET_") or k.startswith("TELEGRAM_"):
                key = k.lower()
                env_values[key] = _parse_env_value(key, v)
        merged = {**yaml_values, **env_values}
        return cls(**merged)


_LIST_FIELDS: set[str] = {
    "telegram_allowed_ids",
    "enabled_strategies",
}


def _parse_env_value(key: str, value: str) -> Any:
    if key in _LIST_FIELDS:
        parts = [p.strip() for p in value.split(",") if p.strip()]
        if key == "telegram_allowed_ids":
            return [int(p) for p in parts]
        return parts
    return value


_KEY_MAP: dict[str, str] = {
    "mode_demo": "demo_mode",
    "bankroll_starting_capital": "starting_capital",
    "strategies_enabled": "enabled_strategies",
    "strategies_maker_spread_capture_min_spread_cents": "maker_spread_min_spread_cents",
    "strategies_maker_spread_capture_max_position_age_seconds": "maker_spread_max_position_age_seconds",
    "strategies_news_spike_sniper_news_api_key": "news_spike_api_key",
    "strategies_news_spike_sniper_keyword_mapping": "news_spike_keyword_mapping",
    "strategies_news_spike_sniper_max_slippage_allowed_cents": "news_spike_max_slippage_cents",
    "strategies_news_spike_sniper_auto_exit_seconds": "news_spike_auto_exit_seconds",
    "strategies_whale_absorption_min_whale_size_usd": "whale_min_size_usd",
    "strategies_whale_absorption_absorption_timeout_seconds": "whale_absorption_timeout_seconds",
    "strategies_whale_absorption_min_rebound_edge_cents": "whale_min_rebound_edge_cents",
}


def _flatten_yaml(obj: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in obj.items():
        flat_key = f"{prefix}_{key}" if prefix else key
        if isinstance(value, dict):
            result.update(_flatten_yaml(value, flat_key))
        else:
            mapped = _KEY_MAP.get(flat_key, flat_key)
            result[mapped] = value
    return result
