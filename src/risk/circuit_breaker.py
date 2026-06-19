from __future__ import annotations

from datetime import date

from src.config.loader import Settings
from src.utils.helpers import round_price
from src.utils.logging import get_logger

logger = get_logger(__name__)


class CircuitBreaker:
    def __init__(self, settings: Settings) -> None:
        self.max_daily_drawdown = settings.max_daily_drawdown
        self.max_daily_fee_spend = settings.max_daily_fee_spend
        self.max_consecutive_losses = settings.max_consecutive_losses

        self._tripped: bool = False
        self._daily_drawdown: float = 0.0
        self._daily_fee_spend: float = 0.0
        self._consecutive_losses: int = 0
        self._current_date: date = date.today()
        self._trip_reason: str = ""

    @property
    def is_tripped(self) -> bool:
        self._check_date_reset()
        return self._tripped

    @property
    def trip_reason(self) -> str:
        return self._trip_reason

    @property
    def daily_drawdown(self) -> float:
        self._check_date_reset()
        return self._daily_drawdown

    @property
    def daily_fee_spend(self) -> float:
        self._check_date_reset()
        return self._daily_fee_spend

    @property
    def consecutive_losses(self) -> int:
        self._check_date_reset()
        return self._consecutive_losses

    def record_trade_result(self, net_pnl: float, fees: float) -> None:
        self._check_date_reset()
        if net_pnl < 0:
            self._daily_drawdown = round_price(self._daily_drawdown + abs(net_pnl))
            self._consecutive_losses += 1
        else:
            self._consecutive_losses = 0
        self._daily_fee_spend = round_price(self._daily_fee_spend + fees)
        self._check_limits()

    def record_unrealized_drawdown(self, amount: float) -> None:
        self._check_date_reset()
        self._daily_drawdown = round_price(max(self._daily_drawdown, amount))

    def reset(self) -> None:
        self._tripped = False
        self._daily_drawdown = 0.0
        self._daily_fee_spend = 0.0
        self._consecutive_losses = 0
        self._trip_reason = ""

    def manual_resume(self) -> None:
        logger.info("circuit_breaker_manually_resumed")
        self.reset()

    def _check_date_reset(self) -> None:
        today = date.today()
        if today != self._current_date:
            logger.info("circuit_breaker_daily_reset", previous_date=self._current_date.isoformat())
            self.reset()
            self._current_date = today

    def _check_limits(self) -> None:
        if self._tripped:
            return
        if self._daily_drawdown >= self.max_daily_drawdown:
            self._tripped = True
            self._trip_reason = f"daily_drawdown_{self._daily_drawdown}_exceeds_{self.max_daily_drawdown}"
            logger.warning("circuit_breaker_tripped", reason=self._trip_reason)
        elif self._daily_fee_spend >= self.max_daily_fee_spend:
            self._tripped = True
            self._trip_reason = f"daily_fee_spend_{self._daily_fee_spend}_exceeds_{self.max_daily_fee_spend}"
            logger.warning("circuit_breaker_tripped", reason=self._trip_reason)
        elif self._consecutive_losses >= self.max_consecutive_losses:
            self._tripped = True
            self._trip_reason = f"consecutive_losses_{self._consecutive_losses}_exceeds_{self.max_consecutive_losses}"
            logger.warning("circuit_breaker_tripped", reason=self._trip_reason)

    def state_dict(self) -> dict:
        self._check_date_reset()
        return {
            "is_tripped": self._tripped,
            "trip_reason": self._trip_reason,
            "daily_drawdown": self._daily_drawdown,
            "daily_fee_spend": self._daily_fee_spend,
            "consecutive_losses": self._consecutive_losses,
            "max_daily_drawdown": self.max_daily_drawdown,
            "max_daily_fee_spend": self.max_daily_fee_spend,
            "max_consecutive_losses": self.max_consecutive_losses,
        }
