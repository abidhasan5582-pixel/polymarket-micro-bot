from __future__ import annotations

import pytest

from src.fees.breakeven import FeeBreakevenCalculator
from src.fees.models import FeeModel
from src.strategies.mean_reversion import MeanReversionStrategy
from src.strategies.momentum import MomentumStrategy
from src.strategies.value import ValueStrategy

FEE_MODEL = FeeModel(
    fee_per_share_buy=0.02,
    fee_per_share_sell=0.02,
    fee_per_share_resolve=0.00,
    maker_discount=0.0,
    min_fee_per_order=0.05,
    max_fee_per_order=5.0,
)
BREAKEVEN = FeeBreakevenCalculator(FEE_MODEL)


@pytest.mark.asyncio
async def test_value_strategy_rejects_no_probability() -> None:
    strategy = ValueStrategy(BREAKEVEN, min_edge_multiplier=2.0)
    result = await strategy.evaluate("m1", 0.50, 10.0, estimated_true_prob=None)
    assert result.signal is False


@pytest.mark.asyncio
async def test_value_strategy_rejects_small_edge() -> None:
    strategy = ValueStrategy(BREAKEVEN, min_edge_multiplier=2.0)
    result = await strategy.evaluate("m1", 0.50, 10.0, estimated_true_prob=0.51)
    assert result.signal is False


@pytest.mark.asyncio
async def test_value_strategy_accepts_large_edge() -> None:
    strategy = ValueStrategy(BREAKEVEN, min_edge_multiplier=1.0)
    result = await strategy.evaluate("m1", 0.50, 10.0, estimated_true_prob=0.60)
    assert result.signal is True
    assert result.side.value == "YES"
    assert result.expected_value_per_share == 0.60


@pytest.mark.asyncio
async def test_mean_reversion_needs_history() -> None:
    strategy = MeanReversionStrategy(BREAKEVEN, window=20, deviation_threshold=2.0)
    result = await strategy.evaluate("m1", 0.50, 10.0)
    assert result.signal is False
    assert "insufficient_history" in result.reason


@pytest.mark.asyncio
async def test_mean_reversion_rejects_small_deviation() -> None:
    strategy = MeanReversionStrategy(BREAKEVEN, window=5, deviation_threshold=3.0)
    for p in [0.50, 0.51, 0.49, 0.50, 0.51, 0.50, 0.49, 0.50]:
        strategy.record_price("m1", p)
    result = await strategy.evaluate("m1", 0.50, 10.0)
    assert result.signal is False


@pytest.mark.asyncio
async def test_momentum_needs_history() -> None:
    strategy = MomentumStrategy(BREAKEVEN, fast_window=5, slow_window=20)
    result = await strategy.evaluate("m1", 0.50, 10.0)
    assert result.signal is False
    assert "insufficient_history" in result.reason


@pytest.mark.asyncio
async def test_momentum_rejects_small_crossover() -> None:
    strategy = MomentumStrategy(BREAKEVEN, fast_window=3, slow_window=6)
    for p in [0.50, 0.50, 0.50, 0.50, 0.50, 0.50, 0.50]:
        strategy.record_price("m1", p)
    result = await strategy.evaluate("m1", 0.50, 10.0)
    assert result.signal is False
