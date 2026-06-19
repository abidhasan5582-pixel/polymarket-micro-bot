from __future__ import annotations

import json
import asyncio
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from src.dashboard.broadcaster import DashboardBroadcaster
from src.utils.logging import get_logger

logger = get_logger(__name__)

STATIC_DIR = Path(__file__).parent / "static"


def create_app(broadcaster: DashboardBroadcaster | None = None) -> FastAPI:
    app = FastAPI(title="Polymarket Micro-Bot Dashboard")

    @app.get("/")
    async def index() -> HTMLResponse:
        html_path = STATIC_DIR / "index.html"
        if not html_path.exists():
            return HTMLResponse("<h1>Dashboard not found</h1>", status_code=404)
        html = html_path.read_text(encoding="utf-8")
        return HTMLResponse(html)

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket) -> None:
        await websocket.accept()
        ws_key = f"ws_{id(websocket)}"
        if broadcaster:
            await broadcaster.connect(websocket, ws_key)
        try:
            while True:
                data = await websocket.receive_text()
                if broadcaster:
                    await broadcaster.handle_message(ws_key, data)
        except WebSocketDisconnect:
            if broadcaster:
                await broadcaster.disconnect(ws_key)
        except Exception as e:
            logger.error("websocket_error", error=str(e))
            if broadcaster:
                await broadcaster.disconnect(ws_key)

    @app.get("/api/status")
    async def api_status() -> dict[str, Any]:
        if broadcaster:
            return broadcaster.get_state()
        return {"status": "initializing"}

    return app
