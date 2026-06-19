from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from src.strategies.base import Side
from src.utils.helpers import round_price, round_shares


@dataclass
class Position:
    id: str = ""
    market_id: str = ""
    condition_id: str = ""
    token_id: str = ""
    market_question: str = ""
    side: Side = Side.YES
    entry_price: float = 0.0
    shares: float = 0.0
    cost_basis: float = 0.0
    breakeven_price: float = 0.0
    stop_loss: float = 0.0
    take_profit: float = 0.0
    entry_fee: float = 0.0
    exit_price: float = 0.0
    exit_fee: float = 0.0
    gross_pnl: float = 0.0
    net_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    entry_time: datetime = field(default_factory=lambda: datetime.utcnow())
    is_open: bool = True

    @property
    def current_value(self) -> float:
        return round_price(self.shares * self.entry_price)

    def unrealized_pnl(self, current_price: float) -> float:
        pnl = (current_price - self.entry_price) * self.shares
        return round_price(pnl)

    def unrealized_net_pnl(self, current_price: float, estimated_exit_fee: float) -> float:
        gross = self.unrealized_pnl(current_price)
        return round_price(gross - estimated_exit_fee - self.entry_fee)

    def close_price_at_target(self, target_pnl_pct: float) -> float:
        return round_price(self.entry_price * (1.0 + target_pnl_pct))

    def to_dict(self) -> dict:
        d: dict = {
            "id": self.id,
            "market_id": self.market_id,
            "condition_id": self.condition_id,
            "token_id": self.token_id,
            "market_question": self.market_question,
            "side": self.side.value,
            "entry_price": self.entry_price,
            "shares": self.shares,
            "cost_basis": self.cost_basis,
            "breakeven_price": self.breakeven_price,
            "stop_loss": self.stop_loss,
            "take_profit": self.take_profit,
            "entry_fee": self.entry_fee,
            "unrealized_pnl": self.unrealized_pnl,
            "entry_time": self.entry_time.isoformat(),
            "is_open": self.is_open,
        }
        if not self.is_open:
            d["exit_price"] = self.exit_price
            d["exit_fee"] = self.exit_fee
            d["gross_pnl"] = self.gross_pnl
            d["net_pnl"] = self.net_pnl
        return d

    @classmethod
    def from_dict(cls, data: dict) -> Position:
        side = Side.YES if data.get("side", "YES") == "YES" else Side.NO
        entry_time_str = data.get("entry_time", "")
        entry_time = datetime.fromisoformat(entry_time_str) if entry_time_str else datetime.utcnow()
        return cls(
            id=str(data.get("id", "")),
            market_id=str(data.get("market_id", "")),
            condition_id=str(data.get("condition_id", "")),
            token_id=str(data.get("token_id", "")),
            market_question=str(data.get("market_question", "")),
            side=side,
            entry_price=float(data.get("entry_price", 0)),
            shares=float(data.get("shares", 0)),
            cost_basis=float(data.get("cost_basis", 0)),
            breakeven_price=float(data.get("breakeven_price", 0)),
            stop_loss=float(data.get("stop_loss", 0)),
            take_profit=float(data.get("take_profit", 0)),
            entry_fee=float(data.get("entry_fee", 0)),
            unrealized_pnl=float(data.get("unrealized_pnl", 0)),
            exit_price=float(data.get("exit_price", 0)),
            exit_fee=float(data.get("exit_fee", 0)),
            gross_pnl=float(data.get("gross_pnl", 0)),
            net_pnl=float(data.get("net_pnl", 0)),
            entry_time=entry_time,
            is_open=bool(data.get("is_open", True)),
        )
