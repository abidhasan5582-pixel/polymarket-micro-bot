from __future__ import annotations

from typing import Any

from src.fees.calculator import PerShareCalculator
from src.fees.models import FeeModel
from src.portfolio.manager import PortfolioManager
from src.risk.micro_limits import MicroLimits
from src.utils.logging import get_logger

logger = get_logger(__name__)


class BacktestEngine:
    def __init__(
        self,
        fee_model: FeeModel,
        micro_limits: MicroLimits,
        starting_capital: float = 30.0,
    ) -> None:
        self.fee_calculator = PerShareCalculator(fee_model)
        self.micro_limits = micro_limits
        self.portfolio = PortfolioManager(starting_capital=starting_capital)

    def run(self, price_series: list[dict[str, Any]]) -> dict[str, Any]:
        for bar in price_series:
            mid_price = bar.get("mid", bar.get("price", 0))
            if mid_price <= 0:
                continue
        logger.info("backtest_complete", bars=len(price_series), equity=self.portfolio.total_equity)
        return self.portfolio.state_dict()
