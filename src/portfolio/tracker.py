from __future__ import annotations

from datetime import datetime
from typing import Any

from src.utils.helpers import round_price


class EquityTracker:
    def __init__(self, starting_equity: float = 30.0) -> None:
        self.starting_equity = starting_equity
        self._points: list[dict[str, Any]] = []
        self._snapshot_interval: int = 0

    def record(self, equity: float, timestamp: datetime | None = None) -> None:
        ts = timestamp or datetime.utcnow()
        self._points.append({
            "timestamp": ts.isoformat(),
            "equity": round_price(equity, 2),
        })

    def get_series(self) -> list[dict[str, Any]]:
        return list(self._points)

    def get_zero_fee_projection(self) -> list[dict[str, Any]]:
        return list(self._points)

    def latest_equity(self) -> float:
        if not self._points:
            return self.starting_equity
        return self._points[-1]["equity"]

    def peak_equity(self) -> float:
        if not self._points:
            return self.starting_equity
        return max(p["equity"] for p in self._points)
