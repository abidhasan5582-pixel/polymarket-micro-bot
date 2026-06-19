from __future__ import annotations

from typing import Any

from src.config.loader import Settings
from src.fees.advanced_filter import AdvancedFeeFilter
from src.fees.breakeven import FeeBreakevenCalculator
from src.fees.models import FeeModel
from src.market.parser import MarketData, OrderbookData
from src.market.scanner import ScannedMarket
from src.strategies.base import Side, TradeDecision
from src.strategies.maker_spread_capture import MakerSpreadCapture
from src.strategies.news_spike_sniper import NewsSpikeSniper
from src.strategies.whale_absorption import WhaleAbsorption
from src.utils.logging import get_logger

logger = get_logger(__name__)

PRIORITY_NEWS = 1
PRIORITY_WHALE = 2
PRIORITY_MAKER = 3
PRIORITY_NONE = 99


class RoutedDecision:
    def __init__(
        self,
        decision: TradeDecision,
        priority: int,
        strategy_name: str,
    ) -> None:
        self.decision = decision
        self.priority = priority
        self.strategy_name = strategy_name


class StrategyRouter:
    def __init__(
        self,
        breakeven_calc: FeeBreakevenCalculator,
        fee_model: FeeModel,
        settings: Settings,
    ) -> None:
        self.settings = settings
        self.breakeven_calc = breakeven_calc
        self.fee_model = fee_model
        self.fee_filter = AdvancedFeeFilter(fee_model)

        self.maker_strategy = MakerSpreadCapture(
            breakeven_calc,
            fee_model,
            fee_filter=self.fee_filter,
            min_spread_cents=settings.maker_spread_min_spread_cents,
            max_position_age_seconds=settings.maker_spread_max_position_age_seconds,
        )
        self.news_strategy = NewsSpikeSniper(
            breakeven_calc,
            fee_model,
            settings,
            fee_filter=self.fee_filter,
        )
        self.whale_strategy = WhaleAbsorption(
            breakeven_calc,
            fee_model,
            fee_filter=self.fee_filter,
            min_whale_size_usd=settings.whale_min_size_usd,
            absorption_timeout_seconds=settings.whale_absorption_timeout_seconds,
            min_rebound_edge_cents=settings.whale_min_rebound_edge_cents,
        )

    async def evaluate_all(
        self,
        scanned_markets: list[ScannedMarket],
        portfolio: PortfolioManager,
    ) -> RoutedDecision | None:
        best: RoutedDecision | None = None

        news_decisions = await self._evaluate_news()
        for nd in news_decisions:
            routed = RoutedDecision(nd, PRIORITY_NEWS, "news_spike_sniper")
            if best is None or routed.priority < best.priority:
                best = routed

        if best is not None and best.priority == PRIORITY_NEWS:
            logger.info("router_priority_news", reason=best.decision.reason)
            return best

        for sm in scanned_markets:
            whale_dec = await self._evaluate_whale(sm, portfolio)
            if whale_dec is not None:
                routed = RoutedDecision(whale_dec, PRIORITY_WHALE, "whale_absorption")
                if best is None or routed.priority < best.priority:
                    best = routed

        if best is not None and best.priority <= PRIORITY_WHALE:
            logger.info("router_priority_whale", reason=best.decision.reason)
            return best

        for sm in scanned_markets:
            maker_dec = await self._evaluate_maker(sm, portfolio)
            if maker_dec is not None:
                routed = RoutedDecision(maker_dec, PRIORITY_MAKER, "maker_spread_capture")
                if best is None or routed.priority < best.priority:
                    best = routed

        if best is not None:
            logger.info(
                "router_decision",
                strategy=best.strategy_name,
                priority=best.priority,
                reason=best.decision.reason,
            )

        return best

    async def _evaluate_news(self) -> list[TradeDecision]:
        try:
            return await self.news_strategy.poll_news()
        except Exception as e:
            logger.error("news_evaluation_failed", error=str(e))
            return []

    async def _evaluate_whale(
        self,
        sm: ScannedMarket,
        portfolio: PortfolioManager,
    ) -> TradeDecision | None:
        if portfolio.get_open_position(sm.market.id, sm.market.condition_id):
            return None
        try:
            return await self.whale_strategy.evaluate_orderbook(
                sm.market, sm.orderbook, portfolio.cash,
            )
        except Exception as e:
            logger.debug("whale_evaluation_failed", market=sm.market.id, error=str(e))
            return None

    async def _evaluate_maker(
        self,
        sm: ScannedMarket,
        portfolio: PortfolioManager,
    ) -> TradeDecision | None:
        if portfolio.get_open_position(sm.market.id, sm.market.condition_id):
            return None
        if portfolio.cash <= self.maker_strategy.reserved_capital:
            return None
        try:
            return await self.maker_strategy.evaluate_spread(
                sm.market, sm.orderbook, portfolio,
            )
        except Exception as e:
            logger.debug("maker_evaluation_failed", market=sm.market.id, error=str(e))
            return None

    def tick(self, scanned_markets: list[ScannedMarket]) -> None:
        self.maker_strategy.cancel_stale_legs()

    @property
    def maker_reserved_capital(self) -> float:
        return self.maker_strategy.reserved_capital
