#!/usr/bin/env python3
"""Run backtests on historical Polymarket data."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.utils.logging import setup_logging, get_logger

setup_logging()
logger = get_logger(__name__)


async def run_backtest() -> None:
    logger.info("backtest_placeholder")
    print("Backtesting engine - load historical data and run strategies")
    print("Usage: python scripts/run_backtest.py --data <csv_path>")


if __name__ == "__main__":
    asyncio.run(run_backtest())
