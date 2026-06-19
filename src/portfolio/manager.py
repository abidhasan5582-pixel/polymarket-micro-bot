from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from src.portfolio.position import Position
from src.utils.helpers import round_price, round_shares
from src.utils.logging import get_logger

logger = get_logger(__name__)

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
TRADES_FILE = DATA_DIR / "trades.json"


class PortfolioManager:
    def __init__(self, starting_capital: float = 30.0, trades_file: Path = TRADES_FILE) -> None:
        self.starting_capital = starting_capital
        self.cash = starting_capital
        self.positions: dict[str, Position] = {}
        self.closed_positions: list[Position] = []
        self.total_fees_paid: float = 0.0
        self.total_gross_pnl: float = 0.0
        self.total_net_pnl: float = 0.0
        self.trades_file = trades_file

    @property
    def total_equity(self) -> float:
        return round_price(self.cash + self.open_position_value)

    @property
    def open_position_value(self) -> float:
        return round_price(sum(p.current_value for p in self.positions.values() if p.is_open))

    @property
    def open_position_count(self) -> int:
        return sum(1 for p in self.positions.values() if p.is_open)

    @property
    def current_exposure(self) -> float:
        return round_price(sum(p.cost_basis for p in self.positions.values() if p.is_open))

    @property
    def win_count(self) -> int:
        return sum(1 for p in self.closed_positions if self._is_winner(p))

    @property
    def loss_count(self) -> int:
        return sum(1 for p in self.closed_positions if not self._is_winner(p))

    @property
    def win_rate(self) -> float:
        total = self.win_count + self.loss_count
        if total == 0:
            return 0.0
        return round_price(self.win_count / total * 100.0, 2)

    def add_position(self, position: Position) -> bool:
        if position.cost_basis > self.cash:
            logger.warning("insufficient_cash", cost=position.cost_basis, cash=self.cash)
            return False
        self.cash = round_price(self.cash - position.cost_basis)
        self.positions[position.id] = position
        logger.info("position_opened", id=position.id, cost=position.cost_basis, cash_remaining=self.cash)
        return True

    def close_position(self, position_id: str, exit_price: float, exit_fee: float = 0.0) -> Position | None:
        position = self.positions.get(position_id)
        if position is None or not position.is_open:
            return None

        gross_pnl = round_price((exit_price - position.entry_price) * position.shares)
        net_pnl = round_price(gross_pnl - exit_fee - position.entry_fee)

        position.is_open = False
        proceeds = round_price(position.shares * exit_price)
        self.cash = round_price(self.cash + proceeds - exit_fee)
        self.total_fees_paid = round_price(self.total_fees_paid + position.entry_fee + exit_fee)
        self.total_gross_pnl = round_price(self.total_gross_pnl + gross_pnl)
        self.total_net_pnl = round_price(self.total_net_pnl + net_pnl)

        closed = Position(
            id=position.id,
            market_id=position.market_id,
            market_question=position.market_question,
            side=position.side,
            entry_price=position.entry_price,
            shares=position.shares,
            cost_basis=position.cost_basis,
            breakeven_price=position.breakeven_price,
            entry_fee=position.entry_fee,
            exit_price=exit_price,
            exit_fee=exit_fee,
            gross_pnl=gross_pnl,
            net_pnl=net_pnl,
            entry_time=position.entry_time,
            is_open=False,
        )
        self.closed_positions.append(closed)
        del self.positions[position_id]

        logger.info(
            "position_closed", id=position_id, gross_pnl=gross_pnl, net_pnl=net_pnl, cash=self.cash
        )
        return closed

    def get_open_position(self, market_id: str, condition_id: str = "") -> Position | None:
        for pos in self.positions.values():
            if not pos.is_open:
                continue
            if condition_id and pos.condition_id == condition_id:
                return pos
            if pos.market_id == market_id:
                return pos
        return None

    def has_position_in_market(self, market_id: str, condition_id: str = "") -> bool:
        return self.get_open_position(market_id, condition_id) is not None

    def state_dict(self) -> dict:
        return {
            "starting_capital": self.starting_capital,
            "cash": self.cash,
            "total_equity": self.total_equity,
            "open_position_value": self.open_position_value,
            "current_exposure": self.current_exposure,
            "open_position_count": self.open_position_count,
            "total_fees_paid": self.total_fees_paid,
            "total_gross_pnl": self.total_gross_pnl,
            "total_net_pnl": self.total_net_pnl,
            "win_count": self.win_count,
            "loss_count": self.loss_count,
            "win_rate": self.win_rate,
        }

    @staticmethod
    def _is_winner(position: Position) -> bool:
        return position.net_pnl > 0

    def save(self) -> None:
        self.trades_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "starting_capital": self.starting_capital,
            "cash": self.cash,
            "total_fees_paid": self.total_fees_paid,
            "total_gross_pnl": self.total_gross_pnl,
            "total_net_pnl": self.total_net_pnl,
            "closed_positions": [p.to_dict() for p in self.closed_positions],
        }
        try:
            self.trades_file.write_text(json.dumps(payload, indent=2, default=str))
        except OSError as e:
            logger.error("save_trades_failed", error=str(e))

    def _load(self) -> None:
        if not self.trades_file.exists():
            return
        try:
            data = json.loads(self.trades_file.read_text())
            self.starting_capital = float(data.get("starting_capital", self.starting_capital))
            self.cash = float(data.get("cash", self.cash))
            self.total_fees_paid = float(data.get("total_fees_paid", 0))
            self.total_gross_pnl = float(data.get("total_gross_pnl", 0))
            self.total_net_pnl = float(data.get("total_net_pnl", 0))
            self.closed_positions = [Position.from_dict(p) for p in data.get("closed_positions", [])]
            logger.info("trades_loaded", closed=len(self.closed_positions))
        except (json.JSONDecodeError, OSError, Exception) as e:
            logger.error("load_trades_failed", error=str(e))
