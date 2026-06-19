from __future__ import annotations

from src.config.loader import Settings
from src.risk.circuit_breaker import CircuitBreaker
from src.risk.micro_limits import MicroLimits


def _settings() -> Settings:
    return Settings(
        starting_capital=30.0,
        max_position_size=5.0,
        max_total_exposure=20.0,
        max_daily_drawdown=3.0,
        max_daily_fee_spend=0.50,
        max_consecutive_losses=3,
    )


def test_cannot_open_position_larger_than_bankroll() -> None:
    settings = _settings()
    limits = MicroLimits(settings)
    valid, reason = limits.validate_position(shares=12.0, entry_price=0.50, current_cash=30.0)
    assert not valid
    assert "max_position" in reason


def test_max_exposure_blocks_fifth_trade() -> None:
    settings = _settings()
    limits = MicroLimits(settings)
    # 4 positions at $5 each = $20 exposure
    current_exposure = 20.0
    shares = limits.calculate_max_share_size(entry_price=0.50, current_exposure=current_exposure)
    assert shares == 0.0


def test_circuit_breaker_triggers_at_3_dollar_drawdown() -> None:
    settings = _settings()
    cb = CircuitBreaker(settings)
    assert not cb.is_tripped
    cb.record_trade_result(net_pnl=-1.0, fees=0.1)
    assert not cb.is_tripped
    cb.record_trade_result(net_pnl=-2.0, fees=0.1)
    assert cb.is_tripped
    assert "daily_drawdown" in cb.trip_reason


def test_circuit_breaker_triggers_on_fee_spend() -> None:
    settings = _settings()
    cb = CircuitBreaker(settings)
    assert not cb.is_tripped
    cb.record_trade_result(net_pnl=0.1, fees=0.30)
    assert not cb.is_tripped
    cb.record_trade_result(net_pnl=0.1, fees=0.30)
    assert cb.is_tripped
    assert "fee_spend" in cb.trip_reason


def test_circuit_breaker_triggers_on_consecutive_losses() -> None:
    settings = Settings(
        starting_capital=30.0,
        max_position_size=5.0,
        max_total_exposure=20.0,
        max_daily_drawdown=10.0,
        max_daily_fee_spend=10.0,
        max_consecutive_losses=3,
    )
    cb = CircuitBreaker(settings)
    cb.record_trade_result(net_pnl=-0.1, fees=0.05)
    cb.record_trade_result(net_pnl=-0.1, fees=0.05)
    cb.record_trade_result(net_pnl=-0.1, fees=0.05)
    assert cb.is_tripped
    assert "consecutive_losses" in cb.trip_reason


def test_manual_resume_clears_circuit_breaker() -> None:
    settings = _settings()
    cb = CircuitBreaker(settings)
    cb.record_trade_result(net_pnl=-3.0, fees=0.1)
    assert cb.is_tripped
    cb.manual_resume()
    assert not cb.is_tripped


def test_validate_position_ok() -> None:
    settings = _settings()
    limits = MicroLimits(settings)
    valid, reason = limits.validate_position(shares=5.0, entry_price=0.50, current_cash=30.0)
    assert valid
    assert reason == "ok"


def test_validate_position_insufficient_cash() -> None:
    settings = _settings()
    limits = MicroLimits(settings)
    valid, reason = limits.validate_position(shares=100.0, entry_price=0.50, current_cash=30.0)
    assert not valid


def test_calculate_size_fractional_shares() -> None:
    settings = _settings()
    limits = MicroLimits(settings)
    # $4 budget at $0.65 = 6.15 shares
    shares = limits.calculate_size(budget=4.0, entry_price=0.65)
    assert round(shares, 2) == 6.15
