from __future__ import annotations

from src.portfolio.manager import PortfolioManager
from src.portfolio.position import Position
from src.strategies.base import Side


def test_portfolio_starts_at_30_dollars() -> None:
    pm = PortfolioManager(starting_capital=30.0)
    assert pm.cash == 30.0
    assert pm.total_equity == 30.0
    assert pm.open_position_count == 0


def test_add_position_reduces_cash() -> None:
    pm = PortfolioManager(starting_capital=30.0)
    pos = Position(
        id="test_1",
        market_id="market_1",
        side=Side.YES,
        entry_price=0.50,
        shares=10.0,
        cost_basis=5.0,
    )
    assert pm.add_position(pos) is True
    assert pm.cash == 25.0
    assert pm.open_position_count == 1
    assert pm.current_exposure == 5.0


def test_insufficient_cash_rejects_position() -> None:
    pm = PortfolioManager(starting_capital=5.0)
    pos = Position(
        id="test_1",
        market_id="market_1",
        side=Side.YES,
        entry_price=0.50,
        shares=20.0,
        cost_basis=10.0,
    )
    assert pm.add_position(pos) is False
    assert pm.cash == 5.0


def test_close_position_updates_cash_and_pnl() -> None:
    pm = PortfolioManager(starting_capital=30.0)
    pos = Position(
        id="test_1",
        market_id="market_1",
        side=Side.YES,
        entry_price=0.50,
        shares=10.0,
        cost_basis=5.0,
        entry_fee=0.20,
    )
    pm.add_position(pos)
    closed = pm.close_position("test_1", exit_price=0.60, exit_fee=0.20)
    assert closed is not None
    assert pm.cash == 30.0 + 1.0 - 0.20  # 30-5+6-0.20
    assert pm.total_gross_pnl == 1.0  # (0.60-0.50)*10
    assert pm.total_fees_paid == 0.40  # 0.20 entry + 0.20 exit


def test_win_rate_calculation() -> None:
    pm = PortfolioManager(starting_capital=30.0)
    for i in range(3):
        pos = Position(
            id=f"w{i}",
            market_id=f"m{i}",
            side=Side.YES,
            entry_price=0.50,
            shares=10.0,
            cost_basis=5.0,
            entry_fee=0.05,
        )
        pm.add_position(pos)
        pm.close_position(f"w{i}", exit_price=0.60, exit_fee=0.05)
    for i in range(2):
        pos = Position(
            id=f"l{i}",
            market_id=f"m{i}",
            side=Side.YES,
            entry_price=0.60,
            shares=10.0,
            cost_basis=6.0,
            entry_fee=0.05,
        )
        pm.add_position(pos)
        pm.close_position(f"l{i}", exit_price=0.55, exit_fee=0.05)
    assert pm.win_rate == 60.0


def test_has_position_in_market() -> None:
    pm = PortfolioManager(starting_capital=30.0)
    pos = Position(
        id="t1",
        market_id="m1",
        side=Side.YES,
        entry_price=0.50,
        shares=10.0,
        cost_basis=5.0,
    )
    pm.add_position(pos)
    assert pm.has_position_in_market("m1") is True
    assert pm.has_position_in_market("m2") is False
