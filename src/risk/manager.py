from __future__ import annotations

from src.config.loader import Settings
from src.risk.circuit_breaker import CircuitBreaker
from src.risk.micro_limits import MicroLimits
from src.utils.helpers import round_price
from src.utils.logging import get_logger

logger = get_logger(__name__)


class RiskManager:
    def __init__(
        self,
        settings: Settings,
        circuit_breaker: CircuitBreaker,
        micro_limits: MicroLimits,
    ) -> None:
        self.settings = settings
        self.circuit_breaker = circuit_breaker
        self.micro_limits = micro_limits

    def calculate_size(
        self,
        entry_price: float,
        current_cash: float,
        current_exposure: float,
    ) -> tuple[float, str]:
        if self.circuit_breaker.is_tripped:
            return 0.0, "circuit_breaker_tripped"

        max_shares = self.micro_limits.calculate_max_share_size(entry_price, current_exposure)
        if max_shares <= 0:
            return 0.0, "max_exposure_reached"

        budget = min(
            self.settings.max_position_size,
            current_cash,
        )
        if budget <= 0:
            return 0.0, "no_available_cash"

        raw_shares = budget / entry_price if entry_price > 0 else 0
        shares = min(raw_shares, max_shares)
        valid, reason = self.micro_limits.validate_position(shares, entry_price, current_cash)

        if not valid:
            return 0.0, reason

        return round_price(shares, 2), "ok"
