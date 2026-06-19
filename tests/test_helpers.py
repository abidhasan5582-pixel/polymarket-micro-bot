from __future__ import annotations

from src.utils.helpers import clamp, round_price, round_shares, safe_div


def test_round_price() -> None:
    assert round_price(1.23456, 4) == 1.2346
    assert round_price(0.12345, 2) == 0.12
    assert round_price(0.12999, 2) == 0.13


def test_round_shares() -> None:
    assert round_shares(6.153846, 2) == 6.15
    assert round_shares(10.0, 2) == 10.0


def test_clamp() -> None:
    assert clamp(5.0, 0.0, 10.0) == 5.0
    assert clamp(-1.0, 0.0, 10.0) == 0.0
    assert clamp(15.0, 0.0, 10.0) == 10.0


def test_safe_div() -> None:
    assert safe_div(10.0, 2.0) == 5.0
    assert safe_div(10.0, 0.0) == 0.0
    assert safe_div(10.0, 0.0, default=-1.0) == -1.0
