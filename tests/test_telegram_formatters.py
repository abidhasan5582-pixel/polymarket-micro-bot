from __future__ import annotations

from src.telegram.formatters import format_alert


def test_format_trade_opened() -> None:
    data = {
        "position": {
            "market_question": "Will BTC reach 100k?",
            "side": "YES",
            "entry_price": 0.45,
            "shares": 10.0,
            "cost_basis": 4.50,
            "breakeven_price": 0.47,
            "take_profit": 0.52,
        }
    }
    result = format_alert("trade_opened", data)
    assert "TRADE OPENED" in result
    assert "0.45" in result
    assert "0.47" in result


def test_format_trade_closed() -> None:
    data = {
        "position": {
            "market_question": "Will BTC reach 100k?",
            "entry_price": 0.45,
            "shares": 10.0,
            "entry_fee": 0.20,
        },
        "exit_price": 0.55,
        "sell_fee": 0.20,
    }
    result = format_alert("trade_closed", data)
    assert "TRADE CLOSED" in result
    assert "1.00" in result  # gross pnl = (0.55-0.45)*10
    assert "0.40" in result  # total fees
    assert "0.60" in result  # net pnl


def test_format_fee_trap() -> None:
    data = {
        "market": "Some Market",
        "expected_edge": 1.0,
        "fee_breakeven": 2.0,
    }
    result = format_alert("fee_trap", data)
    assert "FEE TRAP REJECTED" in result


def test_format_circuit_breaker() -> None:
    data = {"reason": "daily_drawdown_-3.00"}
    result = format_alert("circuit_breaker", data)
    assert "CIRCUIT BREAKER TRIGGERED" in result


def test_format_bot_started() -> None:
    data = {"message": "Bot Online"}
    result = format_alert("bot_started", data)
    assert "Bot Online" in result


def test_default_format() -> None:
    data = {"message": "Generic message"}
    result = format_alert("unknown_type", data)
    assert "Generic message" in result
