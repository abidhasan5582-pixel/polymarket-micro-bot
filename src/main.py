from __future__ import annotations

import asyncio
import signal
from pathlib import Path
from typing import Any

import uvicorn

from src.config.loader import Settings
from src.config.validator import validate_settings
from src.dashboard.app import create_app
from src.dashboard.broadcaster import DashboardBroadcaster
from src.execution.base import BaseExecutor
from src.execution.order_builder import OrderBuilder
from src.execution.shadow_executor import ShadowExecutor
from src.fees.advanced_filter import AdvancedFeeFilter
from src.fees.breakeven import FeeBreakevenCalculator
from src.fees.calculator import PerShareCalculator
from src.fees.models import FeeModel
from src.market.client import PolymarketClient
from src.market.scanner import MicroMarketScanner
from src.portfolio.manager import PortfolioManager
from src.portfolio.tracker import EquityTracker
from src.risk.circuit_breaker import CircuitBreaker
from src.risk.manager import RiskManager
from src.risk.micro_limits import MicroLimits
from src.strategies.mean_reversion import MeanReversionStrategy
from src.strategies.momentum import MomentumStrategy
from src.strategies.router import StrategyRouter
from src.strategies.value import ValueStrategy
from src.telegram.bot import TelegramBot
from src.utils.logging import get_logger, setup_logging

logger = get_logger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent


class BotOrchestrator:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.pause_event = asyncio.Event()

        self.fee_model = FeeModel(
            fee_per_share_buy=settings.fee_per_share_buy,
            fee_per_share_sell=settings.fee_per_share_sell,
            fee_per_share_resolve=settings.fee_per_share_resolve,
            maker_discount=settings.maker_discount,
            min_fee_per_order=settings.min_fee_per_order,
            max_fee_per_order=settings.max_fee_per_order,
        )

        self.fee_calculator = PerShareCalculator(self.fee_model)
        self.breakeven_calc = FeeBreakevenCalculator(self.fee_model)
        self.fee_filter = AdvancedFeeFilter(self.fee_model)
        self.portfolio = PortfolioManager(starting_capital=settings.starting_capital)
        self.equity_tracker = EquityTracker(starting_equity=settings.starting_capital)
        self.circuit_breaker = CircuitBreaker(settings)
        self.micro_limits = MicroLimits(settings)
        self.risk_manager = RiskManager(settings, self.circuit_breaker, self.micro_limits)
        self.polymarket_client = PolymarketClient(settings)
        self.market_scanner = MicroMarketScanner(
            self.polymarket_client,
            settings,
            self.fee_model,
        )
        self.order_builder = OrderBuilder(self.fee_model)

        self.executor: BaseExecutor = ShadowExecutor(
            self.polymarket_client,
            self.portfolio,
            self.fee_model,
            on_trade_closed=self._on_trade_closed,
        )

        self.telegram_bot = TelegramBot(
            token=settings.telegram_bot_token,
            allowed_ids=settings.telegram_allowed_ids,
            portfolio=self.portfolio,
            circuit_breaker=self.circuit_breaker,
            pause_event=self.pause_event,
        )

        self.broadcaster = DashboardBroadcaster(
            self.portfolio,
            self.equity_tracker,
            self.circuit_breaker,
        )

        self.strategy_router = StrategyRouter(
            self.breakeven_calc,
            self.fee_model,
            settings,
        )

        self.strategies: list[Any] = []
        self._build_legacy_strategies()

    def _build_legacy_strategies(self) -> None:
        enabled = self.settings.enabled_strategies
        if "value" in enabled:
            self.strategies.append(ValueStrategy(
                self.breakeven_calc,
                fee_filter=self.fee_filter,
                min_edge_multiplier=self.settings.value_min_edge_multiplier,
            ))
        if "mean_reversion" in enabled:
            self.strategies.append(MeanReversionStrategy(
                self.breakeven_calc,
                fee_filter=self.fee_filter,
                window=self.settings.mean_reversion_window,
                deviation_threshold=self.settings.mean_reversion_deviation_threshold,
            ))
        if "momentum" in enabled:
            self.strategies.append(MomentumStrategy(
                self.breakeven_calc,
                fee_filter=self.fee_filter,
                fast_window=self.settings.momentum_fast_window,
                slow_window=self.settings.momentum_slow_window,
            ))

    async def start(self) -> None:
        errors = validate_settings(self.settings)
        if errors:
            for e in errors:
                logger.error("config_validation_error", error=e)
            raise ValueError(f"Configuration errors: {errors}")

        await self.polymarket_client.start()
        logger.info("polymarket_client_started")

        if isinstance(self.executor, ShadowExecutor):
            await self.executor.start_background_save()

        await self.telegram_bot.start()

        self.equity_tracker.record(self.portfolio.total_equity)

        dashboard_app = create_app(self.broadcaster)

        async def run_dashboard() -> None:
            config = uvicorn.Config(
                app=dashboard_app,
                host=self.settings.dashboard_host,
                port=self.settings.dashboard_port,
                log_level="info",
            )
            server = uvicorn.Server(config)
            await server.serve()

        async def run_trading_loop() -> None:
            await self._trading_loop()

        async def run_telegram_polling() -> None:
            while True:
                await asyncio.sleep(60)

        loop = asyncio.get_running_loop()
        stop_signal = asyncio.Event()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, stop_signal.set)
            except NotImplementedError:
                pass

        tasks = [
            asyncio.create_task(run_dashboard()),
            asyncio.create_task(run_trading_loop()),
            asyncio.create_task(run_telegram_polling()),
        ]

        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            pass
        finally:
            await self.stop()

    async def stop(self) -> None:
        logger.info("shutting_down")
        if isinstance(self.executor, ShadowExecutor):
            await self.executor.stop_background_save()
        await self.telegram_bot.stop()
        await self.polymarket_client.stop()
        logger.info("shutdown_complete")

    async def _trading_loop(self) -> None:
        tick_count = 0
        while True:
            try:
                if self.pause_event.is_set():
                    await asyncio.sleep(10)
                    continue

                if self.circuit_breaker.is_tripped:
                    await asyncio.sleep(30)
                    continue

                markets = await self.market_scanner.get_markets()

                scan_markets_list = [
                    {
                        "question": sm.market.question[:60],
                        "prices": sm.market.outcome_prices,
                        "spread": sm.orderbook.spread,
                        "passes_fee": True,
                    }
                    for sm in markets[:20]
                ]
                self.broadcaster.update_scan(
                    total=len(markets),
                    passing=len(markets),
                    pages=self.market_scanner.last_pages_fetched,
                    markets=scan_markets_list,
                )
                await self.broadcaster.broadcast_scan()

                self.strategy_router.tick(markets)

                for sm in markets:
                    market = sm.market
                    ob = sm.orderbook

                    if self.portfolio.has_position_in_market(market.id, market.condition_id):
                        continue

                    for legacy in self.strategies:
                        if isinstance(legacy, (MeanReversionStrategy, MomentumStrategy)):
                            legacy.record_price(market.condition_id, ob.mid_price)

                        price = ob.best_ask
                        if price <= 0:
                            continue

                        position_size = self.micro_limits.calculate_size(
                            self.settings.max_position_size,
                            price,
                        )
                        if position_size <= 0:
                            continue

                        decision = await legacy.evaluate(
                            market.condition_id,
                            price,
                            position_size,
                            estimated_true_prob=ob.mid_price,
                        )

                        if decision.signal:
                            await self._execute_decision(
                                decision, market, price, position_size,
                            )
                            break

                routed = await self.strategy_router.evaluate_all(markets, self.portfolio)
                if routed is not None and routed.decision.signal:
                    routed_market = self._find_market_by_condition(
                        markets, routed.decision.reason,
                    )
                    if routed_market is not None:
                        price = routed.decision.entry_price
                        if price <= 0:
                            price = routed_market.orderbook.best_ask
                            if price <= 0:
                                price = routed_market.orderbook.mid_price
                        if price > 0:
                            position_size = self.micro_limits.calculate_size(
                                self.settings.max_position_size,
                                price,
                            )
                            if position_size > 0:
                                reserved = self.strategy_router.maker_reserved_capital
                                available_cash = self.portfolio.cash - reserved
                                if available_cash > position_size * price:
                                    await self._execute_decision(
                                        routed.decision,
                                        routed_market.market,
                                        price,
                                        position_size,
                                    )

                await self.executor.check_fills()
                await self.executor.monitor_positions()
                await self.broadcaster.broadcast_unrealized()

                self.equity_tracker.record(self.portfolio.total_equity)
                self.circuit_breaker.record_unrealized_drawdown(
                    self.portfolio.starting_capital - self.portfolio.total_equity,
                )

                if self.circuit_breaker.is_tripped:
                    await self.broadcaster.broadcast_circuit_breaker(self.circuit_breaker.trip_reason)
                    await self.telegram_bot.send_alert("circuit_breaker", {
                        "reason": self.circuit_breaker.trip_reason,
                    })

                await self.broadcaster.broadcast_bankroll()

                if tick_count % 60 == 0:
                    logger.info("trading_loop_heartbeat", equity=self.portfolio.total_equity)

                tick_count += 1
                await asyncio.sleep(10)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("trading_loop_error", error=str(e))
                await asyncio.sleep(30)

    async def _execute_decision(
        self,
        decision: Any,
        market: Any,
        price: float,
        position_size: float,
    ) -> None:
        valid, reason = self.micro_limits.validate_position(
            position_size,
            price,
            self.portfolio.cash,
        )
        if not valid:
            logger.debug("trade_rejected_by_limits", reason=reason)
            return

        token_id = market.token_ids[0] if market.token_ids else ""

        order = self.order_builder.build_order(
            market_id=market.id,
            condition_id=market.condition_id,
            token_id=token_id,
            side=decision.side,
            entry_price=price,
            shares=position_size,
            prefer_limit=True,
        )

        success = await self.executor.execute(order)
        if success:
            await self.broadcaster.broadcast_trade({
                "type": "new_trade",
                "position": order.__dict__,
            })
            await self.telegram_bot.send_alert("trade_opened", {
                "position": {
                    "market_id": market.id,
                    "market_question": market.question,
                    "side": decision.side.value,
                    "entry_price": price,
                    "shares": position_size,
                    "cost_basis": order.shares * order.price,
                    "breakeven_price": order.breakeven_price,
                    "take_profit": order.take_profit,
                }
            })

    def _find_market_by_condition(self, markets: list[Any], reason: str) -> Any | None:
        for sm in markets:
            if sm.market.condition_id in reason:
                return sm
        if markets:
            return markets[0]
        return None

    def _on_trade_closed(self, data: dict[str, Any]) -> None:
        reason = data.get("reason", "unknown")
        pos = data.get("position", {})
        exit_price = data.get("exit_price", 0)
        sell_fee = data.get("sell_fee", 0)
        entry = pos.get("entry_price", 0)
        shares = pos.get("shares", 1)
        gross = (exit_price - entry) * shares
        entry_fee = pos.get("entry_fee", 0)
        net = gross - sell_fee - entry_fee

        self.circuit_breaker.record_trade_result(net, sell_fee + entry_fee)

        asyncio.ensure_future(self.broadcaster.broadcast_trade_closed(data))
        asyncio.ensure_future(self.telegram_bot.send_alert("trade_closed", data))
        asyncio.ensure_future(self.broadcaster.broadcast_bankroll())


async def main() -> None:
    setup_logging()
    settings = Settings.from_yaml_and_env(BASE_DIR / "config" / "settings.yaml")
    orchestrator = BotOrchestrator(settings)
    await orchestrator.start()


if __name__ == "__main__":
    asyncio.run(main())
