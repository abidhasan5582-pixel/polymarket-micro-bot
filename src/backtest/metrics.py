from __future__ import annotations

from src.utils.helpers import safe_div


class BacktestMetrics:
    def __init__(self, starting_capital: float = 30.0) -> None:
        self.starting_capital = starting_capital
        self.total_trades = 0
        self.wins = 0
        self.losses = 0
        self.total_gross_pnl = 0.0
        self.total_net_pnl = 0.0
        self.total_fees = 0.0
        self.ending_capital = starting_capital

    @property
    def win_rate(self) -> float:
        return safe_div(self.wins, self.total_trades, 0.0) * 100.0

    @property
    def fee_drag_pct(self) -> float:
        return safe_div(self.total_fees, abs(self.total_gross_pnl) + self.total_fees, 0.0) * 100.0

    @property
    def total_return_pct(self) -> float:
        return safe_div(self.total_net_pnl, self.starting_capital, 0.0) * 100.0

    def to_dict(self) -> dict:
        return {
            "starting_capital": self.starting_capital,
            "ending_capital": self.ending_capital,
            "total_trades": self.total_trades,
            "wins": self.wins,
            "losses": self.losses,
            "win_rate": round(self.win_rate, 2),
            "total_gross_pnl": round(self.total_gross_pnl, 2),
            "total_fees": round(self.total_fees, 2),
            "total_net_pnl": round(self.total_net_pnl, 2),
            "fee_drag_pct": round(self.fee_drag_pct, 2),
            "total_return_pct": round(self.total_return_pct, 2),
        }
