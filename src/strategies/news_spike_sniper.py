from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import aiohttp
import yaml

from src.config.loader import Settings
from src.fees.advanced_filter import AdvancedFeeFilter, ExecutionContext
from src.fees.breakeven import FeeBreakevenCalculator
from src.fees.models import FeeModel
from src.strategies.base import BaseStrategy, Side, TradeDecision
from src.utils.logging import get_logger

logger = get_logger(__name__)

NEWS_POLL_INTERVAL = 60


class KeywordEntry:
    def __init__(self, data: dict[str, Any]) -> None:
        self.polymarket_id: str = str(data.get("polymarket_id", ""))
        self.question: str = str(data.get("question", ""))
        self.keywords: list[str] = list(data.get("keywords", []))
        self.direction: str = str(data.get("direction", "YES"))

    def matches(self, text: str) -> bool:
        lower_text = text.lower()
        return any(kw.lower() in lower_text for kw in self.keywords)


class NewsSpikeSniper(BaseStrategy):
    def __init__(
        self,
        breakeven_calc: FeeBreakevenCalculator,
        fee_model: FeeModel,
        settings: Settings,
        fee_filter: AdvancedFeeFilter | None = None,
    ) -> None:
        from src.execution.order_builder import OrderBuilder

        super().__init__(breakeven_calc, fee_filter)
        self.fee_model = fee_model
        self.order_builder = OrderBuilder(fee_model)
        self.settings = settings
        self.keyword_file = Path(settings.news_spike_keyword_mapping)
        self.last_poll_time: float = 0.0
        self.keyword_entries: list[KeywordEntry] = []
        self.active_snipes: dict[str, dict[str, Any]] = {}
        self._load_keywords()

    def _load_keywords(self) -> None:
        if not self.keyword_file.exists():
            logger.warning("keyword_file_not_found", path=str(self.keyword_file))
            return
        try:
            raw = yaml.safe_load(self.keyword_file.read_text()) or {}
            entries = raw.get("markets", [])
            self.keyword_entries = [KeywordEntry(e) for e in entries if e.get("polymarket_id")]
            logger.info("keywords_loaded", count=len(self.keyword_entries))
        except Exception as e:
            logger.error("keyword_load_failed", error=str(e))

    async def evaluate(
        self,
        market_id: str,
        price: float,
        shares: float,
        estimated_true_prob: float | None = None,
        is_maker: bool = False,
    ) -> TradeDecision:
        return TradeDecision(signal=False, reason="use_poll_news")

    async def poll_news(self) -> list[TradeDecision]:
        now = datetime.now(timezone.utc).timestamp()
        if now - self.last_poll_time < NEWS_POLL_INTERVAL:
            return []
        self.last_poll_time = now

        api_key = self.settings.news_spike_api_key
        if not api_key:
            return []

        decisions: list[TradeDecision] = []
        try:
            articles = await self._fetch_news(api_key)
            for article in articles:
                title = article.get("title", "")
                description = article.get("description", "")
                combined = f"{title} {description}"
                for entry in self.keyword_entries:
                    if entry.matches(combined) and entry.polymarket_id not in self.active_snipes:
                        dec = self._build_snipe_decision(entry)
                        if dec.signal:
                            decisions.append(dec)
        except Exception as e:
            logger.error("news_poll_failed", error=str(e))

        return decisions

    async def _fetch_news(self, api_key: str) -> list[dict[str, Any]]:
        url = (
            f"https://newsapi.org/v2/top-headlines"
            f"?apiKey={api_key}&language=en&pageSize=10"
        )
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=10) as resp:
                    if resp.status != 200:
                        logger.warning("news_api_error", status=resp.status)
                        return []
                    data = await resp.json()
                    return data.get("articles", [])
        except Exception as e:
            logger.debug("news_fetch_failed", error=str(e))
            return []

    def _build_snipe_decision(self, entry: KeywordEntry) -> TradeDecision:
        side = Side.YES if entry.direction.upper() == "YES" else Side.NO
        self.active_snipes[entry.polymarket_id] = {
            "entry_id": entry.polymarket_id,
            "question": entry.question,
            "side": side.value,
            "sniped_at": datetime.now(timezone.utc).isoformat(),
        }

        fee_check = self._validate_fee(
            ExecutionContext.BLIND_ALPHA,
            entry_price=0.0,
            shares=1.0,
            target_price=None,
            estimated_move=0.10,
        )
        forced_exit = fee_check.forced_exit_price

        logger.info(
            "news_spike_snipe_triggered",
            market=entry.polymarket_id,
            question=entry.question[:40],
            direction=side.value,
            forced_exit=forced_exit,
        )
        return TradeDecision(
            signal=True,
            side=side,
            entry_price=-1.0,
            expected_value_per_share=0.0,
            fee_per_share=0.0,
            confidence=0.95,
            reason=f"news_spike_{entry.polymarket_id}",
            fee_decision=fee_check,
            forced_exit_price=forced_exit,
        )

    def is_active_snipe(self, condition_id: str) -> bool:
        return condition_id in self.active_snipes

    def resolve_snipe(self, condition_id: str) -> None:
        self.active_snipes.pop(condition_id, None)
