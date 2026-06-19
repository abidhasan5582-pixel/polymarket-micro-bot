from __future__ import annotations

from src.config.loader import Settings
from src.fees.breakeven import FeeBreakevenCalculator
from src.fees.models import FeeModel
from src.market.client import PolymarketClient
from src.market.parser import MarketData, OrderbookData, parse_market, parse_orderbook
from src.utils.helpers import round_price
from src.utils.logging import get_logger

logger = get_logger(__name__)


class ScannedMarket:
    def __init__(
        self,
        market: MarketData,
        orderbook: OrderbookData,
        fee_breakeven: float,
        spread_edge: float,
        passes_fee_filter: bool,
    ) -> None:
        self.market = market
        self.orderbook = orderbook
        self.fee_breakeven = fee_breakeven
        self.spread_edge = spread_edge
        self.passes_fee_filter = passes_fee_filter


class MicroMarketScanner:
    def __init__(
        self,
        client: PolymarketClient,
        settings: Settings,
        fee_model: FeeModel,
    ) -> None:
        self.client = client
        self.settings = settings
        self.fee_breakeven_calc = FeeBreakevenCalculator(fee_model)
        self.price_lower = settings.price_lower_bound
        self.price_upper = settings.price_upper_bound
        self.min_liquidity = settings.min_liquidity
        self.last_pages_fetched: int = 0

    async def get_markets(self, max_pages: int | None = None) -> list[ScannedMarket]:
        scanned: list[ScannedMarket] = []
        cursor: str | None = None
        pages_fetched = 0
        max_pages = max_pages or self.settings.scanner_max_pages

        while pages_fetched < max_pages:
            resp = await self.client.fetch_markets(
                limit=100, next_cursor=cursor
            )
            raw_markets = resp.get("data", [])
            if not raw_markets:
                break

            for raw in raw_markets:
                market = parse_market(raw)
                if market is None:
                    continue
                if not self._passes_basic_filters(market):
                    continue
                if not market.token_ids:
                    continue

                ob_data = await self._fetch_orderbook_for_market(market)
                if ob_data is None:
                    continue

                scanned.append(
                    ScannedMarket(
                        market=market,
                        orderbook=ob_data,
                        fee_breakeven=0.0,
                        spread_edge=round_price(ob_data.spread, 4),
                        passes_fee_filter=True,
                    )
                )

            cursor = resp.get("next_cursor")
            pages_fetched += 1
            if not cursor:
                break

        self.last_pages_fetched = pages_fetched

        logger.info(
            "market_scan_complete",
            total=len(scanned),
            pages_fetched=pages_fetched,
        )
        return scanned

    def _passes_basic_filters(self, market: MarketData) -> bool:
        if not market.accepting_orders:
            return False
        if market.has_winner:
            return False
        if not market.outcome_prices:
            return False
        price = market.outcome_prices[0] if market.outcome_prices else 0.0
        if price < self.price_lower or price > self.price_upper:
            return False
        return True

    async def _fetch_orderbook_for_market(
        self, market: MarketData
    ) -> OrderbookData | None:
        token_id = market.token_ids[0]
        raw_ob = await self.client.fetch_orderbook(token_id)
        ob_data = parse_orderbook(market.condition_id, raw_ob)

        if ob_data.best_bid > 0 and ob_data.best_ask > 0:
            return ob_data

        prices = market.outcome_prices
        if len(prices) >= 2 and prices[0] > 0 and prices[1] > 0:
            yes_p = prices[0]
            no_p = prices[1]
            synthetic_bid = min(yes_p, no_p)
            synthetic_ask = max(yes_p, no_p)
            ob_data.best_bid = synthetic_bid
            ob_data.best_ask = synthetic_ask
            ob_data.spread = round_price(synthetic_ask - synthetic_bid)
            ob_data.mid_price = round_price((synthetic_bid + synthetic_ask) / 2.0)
            return ob_data

        return None
