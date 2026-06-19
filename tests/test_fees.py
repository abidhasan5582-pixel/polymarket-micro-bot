from __future__ import annotations

from src.fees.breakeven import FeeBreakevenCalculator
from src.fees.calculator import PerShareCalculator
from src.fees.models import FeeModel


def _default_fee_model() -> FeeModel:
    return FeeModel(
        fee_per_share_buy=0.02,
        fee_per_share_sell=0.02,
        fee_per_share_resolve=0.00,
        maker_discount=0.0,
        min_fee_per_order=0.05,
        max_fee_per_order=5.0,
    )


def test_10_shares_at_50_cents() -> None:
    fee_model = _default_fee_model()
    calculator = PerShareCalculator(fee_model)

    result = calculator.calculate_trade_result(
        entry_price=0.50,
        exit_price=0.55,
        shares=10.0,
        is_maker_buy=False,
        is_maker_sell=False,
    )

    assert result.gross_pnl == 0.50
    assert result.total_fees == 0.40
    assert result.net_pnl == 0.10
    assert result.fee_per_share == 0.04
    assert round(result.fee_drag_pct, 2) == 7.41
    assert result.is_winner is True

    breakeven = FeeBreakevenCalculator(fee_model)
    be_result = breakeven.calculate(entry_price=0.50, shares=10.0, is_maker=False)

    assert be_result.fee_gap == 0.04
    assert be_result.min_profitable_exit_price == 0.54
    assert be_result.min_edge_required == 0.04


def test_1_share_at_90_cents() -> None:
    fee_model = _default_fee_model()
    calculator = PerShareCalculator(fee_model)

    result = calculator.calculate_trade_result(
        entry_price=0.90,
        exit_price=1.00,
        shares=1.0,
        is_maker_buy=False,
        is_maker_sell=False,
    )

    assert result.gross_pnl == 0.10
    assert result.total_fees == 0.10
    assert result.net_pnl == 0.00
    assert result.fee_per_share == 0.10
    assert result.is_winner is False

    breakeven = FeeBreakevenCalculator(fee_model)
    be_result = breakeven.calculate(entry_price=0.90, shares=1.0, is_maker=False)

    assert be_result.fee_gap == 0.10
    assert be_result.min_profitable_exit_price == 1.00
    assert be_result.min_edge_required == 0.10


def test_min_fee_does_not_eat_micro_trade() -> None:
    fee_model = _default_fee_model()
    calculator = PerShareCalculator(fee_model)

    result = calculator.calculate_trade_result(
        entry_price=0.50,
        exit_price=0.52,
        shares=2.0,
        is_maker_buy=False,
        is_maker_sell=False,
    )

    assert result.gross_pnl == 0.04
    assert result.total_fees == 0.10
    assert result.net_pnl == -0.06
    assert result.is_winner is False

    breakeven = FeeBreakevenCalculator(fee_model)
    be_result = breakeven.calculate(entry_price=0.50, shares=2.0, is_maker=False)

    assert be_result.min_profitable_exit_price == 0.55
    assert be_result.min_edge_required == 0.05


def test_maker_discount_eliminates_fees() -> None:
    fee_model = FeeModel(
        fee_per_share_buy=0.02,
        fee_per_share_sell=0.02,
        fee_per_share_resolve=0.00,
        maker_discount=1.0,
        min_fee_per_order=0.05,
        max_fee_per_order=5.0,
    )
    calculator = PerShareCalculator(fee_model)

    result = calculator.calculate_trade_result(
        entry_price=0.50,
        exit_price=0.55,
        shares=10.0,
        is_maker_buy=True,
        is_maker_sell=True,
    )

    assert result.gross_pnl == 0.50
    assert result.total_fees == 0.00
    assert result.net_pnl == 0.50
    assert result.fee_per_share == 0.0


def test_max_fee_cap() -> None:
    fee_model = FeeModel(
        fee_per_share_buy=0.02,
        fee_per_share_sell=0.02,
        fee_per_share_resolve=0.00,
        maker_discount=0.0,
        min_fee_per_order=0.05,
        max_fee_per_order=1.0,
    )
    calculator = PerShareCalculator(fee_model)

    buy_fee = calculator.calculate_order_fee(shares=1000.0, is_maker=False, is_buy=True)
    assert buy_fee == 1.0

    result = calculator.calculate_trade_result(
        entry_price=0.50,
        exit_price=0.55,
        shares=1000.0,
        is_maker_buy=False,
        is_maker_sell=False,
    )

    assert result.total_fees == 2.0
    assert result.fee_per_share == 0.002
