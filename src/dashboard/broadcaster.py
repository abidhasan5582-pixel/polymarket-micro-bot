from __future__ import annotations

import json
from typing import Any

from fastapi import WebSocket

from src.portfolio.manager import PortfolioManager
from src.portfolio.tracker import EquityTracker
from src.risk.circuit_breaker import CircuitBreaker
from src.utils.logging import get_logger

logger = get_logger(__name__)


class DashboardBroadcaster:
    def __init__(
        self,
        portfolio: PortfolioManager,
        equity_tracker: EquityTracker,
        circuit_breaker: CircuitBreaker,
    ) -> None:
        self.portfolio = portfolio
        self.equity_tracker = equity_tracker
        self.circuit_breaker = circuit_breaker
        self._clients: dict[str, WebSocket] = {}
        self._scanner_data: dict[str, object] = {
            "total_scanned": 0,
            "passing_fee_filter": 0,
            "pages_fetched": 0,
            "last_scan_time": None,
            "scanned_markets": [],
        }

    def update_scan(self, total: int, passing: int, pages: int, markets: list[dict] | None = None) -> None:
        self._scanner_data["total_scanned"] = total
        self._scanner_data["passing_fee_filter"] = passing
        self._scanner_data["pages_fetched"] = pages
        self._scanner_data["scanned_markets"] = markets or []
        self._scanner_data["last_scan_time"] = __import__("datetime").datetime.now().isoformat()

    async def connect(self, websocket: WebSocket, key: str) -> None:
        self._clients[key] = websocket
        logger.info("dashboard_client_connected", total=len(self._clients))
        await self._send(websocket, {"type": "connected", "data": self.get_state()})

    async def disconnect(self, key: str) -> None:
        self._clients.pop(key, None)
        logger.info("dashboard_client_disconnected", total=len(self._clients))

    async def handle_message(self, key: str, message: str) -> None:
        try:
            data = json.loads(message)
            if isinstance(data, dict) and data.get("type") == "ping":
                ws = self._clients.get(key)
                if ws:
                    await self._send(ws, {"type": "pong"})
        except (json.JSONDecodeError, Exception) as e:
            logger.debug("dashboard_message_error", error=str(e))

    async def broadcast(self, event_type: str, data: dict[str, Any] | None = None) -> None:
        payload: dict[str, Any] = {"type": event_type}
        if data:
            payload["data"] = data
        payload["state"] = self.get_state()
        dead_keys: list[str] = []
        for key, ws in self._clients.items():
            try:
                await self._send(ws, payload)
            except Exception:
                dead_keys.append(key)
        for key in dead_keys:
            await self.disconnect(key)

    async def broadcast_bankroll(self) -> None:
        await self.broadcast("bankroll_update")

    async def broadcast_trade(self, trade_data: dict[str, Any]) -> None:
        await self.broadcast("new_trade", trade_data)

    async def broadcast_trade_closed(self, trade_data: dict[str, Any]) -> None:
        await self.broadcast("close_trade", trade_data)

    async def broadcast_fee_alert(self, fee_data: dict[str, Any]) -> None:
        await self.broadcast("fee_alert", fee_data)

    async def broadcast_circuit_breaker(self, reason: str) -> None:
        await self.broadcast("circuit_breaker", {"reason": reason})

    async def broadcast_unrealized(self) -> None:
        open_positions = [p.to_dict() for p in self.portfolio.positions.values() if p.is_open]
        await self.broadcast("unrealized_update", {"open_positions": open_positions})

    async def broadcast_scan(self) -> None:
        await self.broadcast("scan_update")

    def get_state(self) -> dict[str, Any]:
        return {
            "portfolio": self.portfolio.state_dict(),
            "circuit_breaker": self.circuit_breaker.state_dict(),
            "equity_series": self.equity_tracker.get_series(),
            "closed_positions": [
                p.to_dict() for p in self.portfolio.closed_positions[-50:]
            ],
            "open_positions": [
                p.to_dict() for p in self.portfolio.positions.values() if p.is_open
            ],
            "scanner": dict(self._scanner_data),
        }

    async def _send(self, ws: WebSocket, payload: dict[str, Any]) -> None:
        await ws.send_text(json.dumps(payload, default=str))
