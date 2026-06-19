from __future__ import annotations

import base64
from typing import Any

import aiohttp

from src.config.loader import Settings
from src.utils.logging import get_logger

logger = get_logger(__name__)


class PolymarketClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.base_url = settings.polymarket_base_url.rstrip("/")
        self.session: aiohttp.ClientSession | None = None
        self._api_key = settings.polymarket_api_key

    async def start(self) -> None:
        self.session = aiohttp.ClientSession(
            base_url=self.base_url,
            timeout=aiohttp.ClientTimeout(total=15),
        )

    async def stop(self) -> None:
        if self.session:
            await self.session.close()
            self.session = None

    async def fetch_markets(
        self,
        limit: int = 100,
        next_cursor: str | None = None,
    ) -> dict[str, Any]:
        if not self.session:
            raise RuntimeError("Client not started")
        try:
            params: dict[str, str | int] = {"limit": limit}
            if next_cursor:
                params["next_cursor"] = next_cursor
            async with self.session.get("/markets", params=params) as resp:
                if resp.status != 200:
                    logger.error("markets_api_error", status=resp.status)
                    return {"data": [], "next_cursor": None, "count": 0}
                return await resp.json()
        except aiohttp.ClientError as e:
            logger.error("markets_fetch_error", error=str(e))
            return {"data": [], "next_cursor": None, "count": 0}

    async def fetch_markets_page(
        self, limit: int = 100, cursor: str | None = None
    ) -> list[dict[str, Any]]:
        resp = await self.fetch_markets(limit=limit, next_cursor=cursor)
        return resp.get("data", [])

    async def fetch_orderbook(self, token_id: str) -> dict[str, Any]:
        if not self.session:
            raise RuntimeError("Client not started")
        try:
            async with self.session.get(
                "/book", params={"token_id": token_id}
            ) as resp:
                if resp.status != 200:
                    logger.debug(
                        "orderbook_api_error",
                        status=resp.status,
                        token_id=token_id[:20],
                    )
                    return {}
                return await resp.json()
        except aiohttp.ClientError as e:
            logger.error("orderbook_fetch_error", token_id=token_id[:20], error=str(e))
            return {}

    async def fetch_ticker(self, market_id: str) -> dict[str, Any] | None:
        if not self.session:
            raise RuntimeError("Client not started")
        try:
            async with self.session.get(f"/markets/{market_id}") as resp:
                if resp.status != 200:
                    return None
                return await resp.json()
        except aiohttp.ClientError as e:
            logger.error("ticker_fetch_error", market=market_id, error=str(e))
            return None

    async def fetch_price_history(
        self, market_id: str, interval: str = "1h"
    ) -> list[dict[str, Any]]:
        if not self.session:
            raise RuntimeError("Client not started")
        try:
            async with self.session.get(
                "/prices/history",
                params={"market": market_id, "interval": interval},
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
                if isinstance(data, list):
                    return data
                return data.get("history", [])
        except aiohttp.ClientError as e:
            logger.error("price_history_fetch_error", market=market_id, error=str(e))
            return []
