from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any


class VirtualStatus(Enum):
    PENDING_FILL = "PENDING_VIRTUAL_FILL"
    FILLED = "VIRTUALLY_FILLED"
    PENDING_CLOSE = "PENDING_VIRTUAL_CLOSE"
    CLOSED = "CLOSED"


@dataclass
class VirtualOrder:
    id: str
    market_id: str
    token_id: str
    condition_id: str
    side: str  # "YES" or "NO"
    limit_price: float
    shares: float
    intent_price: float
    status: VirtualStatus = VirtualStatus.PENDING_FILL
    fill_price: float | None = None
    fill_time: str | None = None
    entry_fee: float = 0.0
    slippage: float = 0.0
    exit_price: float | None = None
    exit_fee: float = 0.0
    gross_pnl: float = 0.0
    net_pnl: float = 0.0
    close_reason: str = ""
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VirtualOrder:
        data = dict(data)
        data["status"] = VirtualStatus(data.get("status", VirtualStatus.PENDING_FILL.value))
        return cls(**data)


SHADOW_STATE_FILE = (
    Path(__file__).resolve().parent.parent.parent / "data" / "shadow_state.json"
)


def save_virtual_orders(orders: list[VirtualOrder]) -> None:
    SHADOW_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        SHADOW_STATE_FILE.write_text(
            json.dumps([o.to_dict() for o in orders], indent=2, default=str)
        )
    except OSError as e:
        from src.utils.logging import get_logger
        get_logger(__name__).error("save_virtual_orders_failed", error=str(e))


def load_virtual_orders() -> list[VirtualOrder]:
    if not SHADOW_STATE_FILE.exists():
        return []
    try:
        data = json.loads(SHADOW_STATE_FILE.read_text())
        return [VirtualOrder.from_dict(o) for o in data]
    except (json.JSONDecodeError, OSError, Exception) as e:
        from src.utils.logging import get_logger
        get_logger(__name__).error("load_virtual_orders_failed", error=str(e))
        return []
