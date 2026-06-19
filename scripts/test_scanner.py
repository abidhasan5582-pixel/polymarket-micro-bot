"""Quick integration test for the scanner against the real API."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config.loader import Settings
from src.fees.models import FeeModel
from src.market.client import PolymarketClient
from src.market.scanner import MicroMarketScanner
from src.utils.logging import setup_logging

setup_logging()


async def main():
    BASE_DIR = Path(__file__).resolve().parent.parent
    settings = Settings.from_yaml_and_env(BASE_DIR / "config" / "settings.yaml")

    fee_model = FeeModel(
        fee_per_share_buy=settings.fee_per_share_buy,
        fee_per_share_sell=settings.fee_per_share_sell,
        fee_per_share_resolve=settings.fee_per_share_resolve,
        maker_discount=settings.maker_discount,
        min_fee_per_order=settings.min_fee_per_order,
        max_fee_per_order=settings.max_fee_per_order,
    )

    client = PolymarketClient(settings)
    await client.start()

    scanner = MicroMarketScanner(client, settings, fee_model)
    markets = await scanner.get_markets(max_pages=3)

    print(f"\nFound {len(markets)} markets passing all filters\n")
    for i, sm in enumerate(markets[:5]):
        m = sm.market
        ob = sm.orderbook
        print(f"#{i+1}: {m.question[:60]}")
        print(f"   prices: {m.outcome_prices}")
        print(f"   ob: bid={ob.best_bid:.4f} ask={ob.best_ask:.4f} spread={ob.spread:.4f}")
        print(f"   fees: maker={m.maker_base_fee} taker={m.taker_base_fee}")
        print(f"   min_order={m.min_order_size}")
        print(f"   passes_fee_filter={sm.passes_fee_filter}")
        print()

    await client.stop()


asyncio.run(main())
