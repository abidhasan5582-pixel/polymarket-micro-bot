from __future__ import annotations

from src.execution.order_builder import OrderBuilder, OrderType
from src.fees.models import FeeModel
from src.strategies.base import Side


def _order_builder() -> OrderBuilder:
    return OrderBuilder(FeeModel(
        fee_per_share_buy=0.02,
        fee_per_share_sell=0.02,
        fee_per_share_resolve=0.00,
        maker_discount=0.0,
        min_fee_per_order=0.05,
        max_fee_per_order=5.0,
    ))


def test_build_limit_order() -> None:
    builder = _order_builder()
    order = builder.build_order(
        market_id="m1",
        condition_id="cond_1",
        token_id="tok_1",
        side=Side.YES,
        entry_price=0.50,
        shares=10.0,
        prefer_limit=True,
    )
    assert order.market_id == "m1"
    assert order.side == Side.YES
    assert order.order_type == OrderType.LIMIT
    assert order.is_maker is True
    assert order.price == 0.50


def test_take_profit_calculation() -> None:
    builder = _order_builder()
    order = builder.build_order(
        market_id="m1",
        condition_id="cond_1",
        token_id="tok_1",
        side=Side.YES,
        entry_price=0.50,
        shares=10.0,
        prefer_limit=True,
    )
    # fee_gap = 0.04 (10 shares, buy $0.20 + sell $0.20 = $0.40 / 10 = 0.04)
    # take_profit = 0.50 + (2 * 0.04) = 0.58
    assert order.take_profit == 0.58


def test_stop_loss_calculation() -> None:
    builder = _order_builder()
    order = builder.build_order(
        market_id="m1",
        condition_id="cond_1",
        token_id="tok_1",
        side=Side.YES,
        entry_price=0.50,
        shares=10.0,
        prefer_limit=True,
    )
    # stop_loss = 0.50 - 0.04 = 0.46
    assert order.stop_loss == 0.46


def test_breakeven_price() -> None:
    builder = _order_builder()
    order = builder.build_order(
        market_id="m1",
        condition_id="cond_1",
        token_id="tok_1",
        side=Side.YES,
        entry_price=0.50,
        shares=10.0,
        prefer_limit=True,
    )
    assert order.breakeven_price == 0.54
