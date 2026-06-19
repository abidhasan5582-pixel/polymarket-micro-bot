from __future__ import annotations

from src.execution.base import BaseExecutor
from src.execution.order_builder import Order
from src.fees.calculator import PerShareCalculator
from src.fees.models import FeeModel
from src.market.client import PolymarketClient
from src.portfolio.manager import PortfolioManager
from src.utils.logging import get_logger

logger = get_logger(__name__)


class LiveExecutor(BaseExecutor):
    def __init__(
        self,
        client: PolymarketClient,
        portfolio: PortfolioManager,
        fee_model: FeeModel,
    ) -> None:
        self.client = client
        self.portfolio = portfolio
        self.fee_calculator = PerShareCalculator(fee_model)

    async def execute(self, order: Order) -> bool:
        logger.info(
            "live_executor_submit",
            market=order.market_id,
            side=order.side.value,
            price=order.price,
            shares=order.shares,
        )
        try:
            if hasattr(self.client, "session") and self.client.session:
                payload = {
                    "market": order.market_id,
                    "side": order.side.value.upper(),
                    "price": str(order.price),
                    "size": str(order.shares),
                    "order_type": order.order_type.value,
                }
                async with self.client.session.post("/order", json=payload) as resp:
                    if resp.status not in (200, 201):
                        logger.error("live_order_failed", status=resp.status, market=order.market_id)
                        return False
                    result = await resp.json()
                    logger.info("live_order_success", market=order.market_id, result=result)
                    return True
            else:
                logger.error("live_executor_no_session")
                return False
        except Exception as e:
            logger.error("live_executor_error", error=str(e))
            return False

    async def check_fills(self) -> None:
        pass

    async def monitor_positions(self) -> None:
        pass
