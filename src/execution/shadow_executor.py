from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Callable

from src.execution.base import BaseExecutor
from src.execution.order_builder import Order, OrderType
from src.execution.virtual import (
    VirtualOrder,
    VirtualStatus,
    load_virtual_orders,
    save_virtual_orders,
)
from src.fees.calculator import PerShareCalculator
from src.fees.models import FeeModel
from src.market.client import PolymarketClient
from src.market.parser import OrderbookData, parse_orderbook
from src.portfolio.manager import PortfolioManager
from src.portfolio.position import Position
from src.strategies.base import Side
from src.utils.helpers import round_price, round_shares
from src.utils.logging import get_logger

logger = get_logger(__name__)

SAVE_INTERVAL_SECONDS = 300


class ShadowExecutor(BaseExecutor):
    def __init__(
        self,
        client: PolymarketClient,
        portfolio: PortfolioManager,
        fee_model: FeeModel,
        on_trade_closed: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.client = client
        self.portfolio = portfolio
        self.fee_calculator = PerShareCalculator(fee_model)
        self.fee_model = fee_model
        self.on_trade_closed = on_trade_closed
        self.virtual_orders: dict[str, VirtualOrder] = {}
        self._load_persisted()
        self._save_task: asyncio.Task | None = None

    def _load_persisted(self) -> None:
        loaded = load_virtual_orders()
        for vo in loaded:
            if vo.status in (VirtualStatus.PENDING_FILL, VirtualStatus.FILLED, VirtualStatus.PENDING_CLOSE):
                self.virtual_orders[vo.id] = vo
        if loaded:
            logger.info("shadow_state_loaded", count=len(loaded), active=len(self.virtual_orders))

    async def start_background_save(self) -> None:
        async def _periodic_save() -> None:
            while True:
                await asyncio.sleep(SAVE_INTERVAL_SECONDS)
                self._persist()
        self._save_task = asyncio.create_task(_periodic_save())

    async def stop_background_save(self) -> None:
        if self._save_task:
            self._save_task.cancel()
            try:
                await self._save_task
            except asyncio.CancelledError:
                pass
        self._persist()

    def _persist(self) -> None:
        orders = list(self.virtual_orders.values())
        save_virtual_orders(orders)

    async def execute(self, order: Order) -> bool:
        buy_fee = self.fee_calculator.calculate_order_fee(
            order.shares,
            is_maker=order.is_maker,
            is_buy=True,
        )
        cost_basis = round_price(order.shares * order.price)

        position = Position(
            id=order.id,
            market_id=order.market_id,
            market_question=order.market_id,
            side=order.side,
            entry_price=order.price,
            shares=order.shares,
            cost_basis=cost_basis,
            breakeven_price=order.breakeven_price,
            stop_loss=order.stop_loss,
            take_profit=order.take_profit,
            entry_fee=buy_fee,
            entry_time=datetime.now(timezone.utc),
            is_open=False,
        )

        if not self.portfolio.add_position(position):
            logger.warning("shadow_execute_failed", market=order.market_id, reason="portfolio_add_failed")
            return False

        vo = VirtualOrder(
            id=order.id,
            market_id=order.market_id,
            token_id=order.token_id,
            condition_id=order.condition_id,
            side=order.side.value,
            limit_price=order.price,
            shares=order.shares,
            intent_price=order.price,
            status=VirtualStatus.PENDING_FILL,
            entry_fee=buy_fee,
        )
        self.virtual_orders[vo.id] = vo

        logger.info(
            "shadow_order_placed",
            market=order.market_id,
            side=order.side.value,
            intent_price=order.price,
            shares=order.shares,
            cost=cost_basis,
            fee=buy_fee,
            status="PENDING_VIRTUAL_FILL",
        )
        return True

    async def check_fills(self) -> None:
        for vo in list(self.virtual_orders.values()):
            if vo.status != VirtualStatus.PENDING_FILL:
                continue

            raw_ob = await self._fetch_orderbook(vo.token_id, vo.condition_id)
            if raw_ob is None:
                continue

            fill_price = self._match_fill(vo, raw_ob)
            if fill_price is None:
                continue

            actual_fill = round_price(fill_price)
            slippage = round_price(actual_fill - vo.limit_price)

            vo.fill_price = actual_fill
            vo.slippage = slippage
            vo.fill_time = datetime.now(timezone.utc).isoformat()
            vo.status = VirtualStatus.FILLED

            cost_basis = round_price(actual_fill * vo.shares)
            pos = self.portfolio.positions.get(vo.id)
            if pos:
                pos.entry_price = actual_fill
                pos.cost_basis = cost_basis
                pos.is_open = True

            logger.info(
                "[SHADOW FILL] Market %s | Intent: %s @ $%.4f | Actual Live Fill: $%.4f | Slippage: $%+.4f",
                vo.market_id,
                "Buy" if vo.side == "YES" else "Sell",
                vo.limit_price,
                actual_fill,
                slippage,
            )

    async def monitor_positions(self) -> None:
        for vo in list(self.virtual_orders.values()):
            if vo.status != VirtualStatus.FILLED:
                continue

            raw_ob = await self._fetch_orderbook(vo.token_id, vo.condition_id)
            if raw_ob is None:
                continue

            current_bid = raw_ob.best_bid
            if current_bid <= 0:
                prices = raw_ob.mid_price
                if prices <= 0:
                    continue
                current_bid = prices

            pos = self.portfolio.positions.get(vo.id)
            if pos:
                pos.unrealized_pnl = round_price(
                    (current_bid - vo.fill_price) * vo.shares
                )

            exit_price = await self._check_exit_triggers(vo, current_bid)
            if exit_price is None:
                continue

            await self._close_virtual(vo, exit_price, "auto_exit")

    async def _close_virtual(self, vo: VirtualOrder, exit_price: float, reason: str) -> None:
        sell_fee = self.fee_calculator.calculate_order_fee(
            vo.shares, is_maker=False, is_buy=False,
        )
        exit_price = round_price(exit_price)
        gross_pnl = round_price((exit_price - vo.fill_price) * vo.shares) if vo.fill_price else 0.0
        net_pnl = round_price(gross_pnl - sell_fee - vo.entry_fee)

        vo.exit_price = exit_price
        vo.exit_fee = sell_fee
        vo.gross_pnl = gross_pnl
        vo.net_pnl = net_pnl
        vo.close_reason = reason
        vo.status = VirtualStatus.CLOSED

        closed = self.portfolio.close_position(vo.id, exit_price, sell_fee)
        if closed and self.on_trade_closed:
            self.on_trade_closed({
                "type": "trade_closed",
                "reason": reason,
                "position": closed.to_dict(),
                "exit_price": exit_price,
                "sell_fee": sell_fee,
            })

        logger.info(
            "[SHADOW CLOSE] Market %s | Exit @ $%.4f | Gross: $%+.4f | Fees: $%.4f | Net: $%+.4f | Reason: %s",
            vo.market_id,
            exit_price,
            gross_pnl,
            sell_fee + vo.entry_fee,
            net_pnl,
            reason,
        )

    async def _check_exit_triggers(self, vo: VirtualOrder, current_bid: float) -> float | None:
        pos = self.portfolio.positions.get(vo.id)
        if pos is None:
            return None

        tp = pos.take_profit
        sl = pos.stop_loss

        if tp > 0 and current_bid >= tp:
            return current_bid
        if sl > 0 and current_bid <= sl:
            return current_bid

        return None

    def _match_fill(self, vo: VirtualOrder, ob: OrderbookData) -> float | None:
        if vo.side == "YES":
            if ob.best_ask > 0 and ob.best_ask <= vo.limit_price:
                return ob.best_ask
        else:
            if ob.best_bid > 0 and ob.best_bid >= vo.limit_price:
                return ob.best_bid
        return None

    async def _fetch_orderbook(self, token_id: str, condition_id: str) -> OrderbookData | None:
        try:
            raw_ob = await self.client.fetch_orderbook(token_id)
            ob = parse_orderbook(condition_id, raw_ob)
            return ob
        except Exception as e:
            logger.debug("orderbook_fetch_failed", token_id=token_id, error=str(e))
            return None
