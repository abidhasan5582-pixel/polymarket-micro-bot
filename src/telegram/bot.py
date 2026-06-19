from __future__ import annotations

import asyncio
from typing import Any

from telegram import Update
from telegram.ext import Application, ApplicationBuilder, CommandHandler, ContextTypes

from src.portfolio.manager import PortfolioManager
from src.risk.circuit_breaker import CircuitBreaker
from src.telegram.commands import (
    cmd_fees,
    cmd_history,
    cmd_pause,
    cmd_positions,
    cmd_resume,
    cmd_start,
    cmd_status,
)
from src.telegram.formatters import format_alert
from src.utils.logging import get_logger

logger = get_logger(__name__)


class TelegramBot:
    def __init__(
        self,
        token: str,
        allowed_ids: list[int],
        portfolio: PortfolioManager,
        circuit_breaker: CircuitBreaker,
        pause_event: asyncio.Event,
    ) -> None:
        self.token = token
        self.allowed_ids = set(allowed_ids)
        self.portfolio = portfolio
        self.circuit_breaker = circuit_breaker
        self.pause_event = pause_event
        self._app: Application | None = None
        self._chat_ids: set[int] = set()

    async def start(self) -> None:
        if not self.token:
            logger.warning("telegram_token_not_set")
            return
        builder = ApplicationBuilder().token(self.token)
        self._app = builder.build()

        self._app.add_handler(CommandHandler("start", self._auth_wrapper(cmd_start)))
        self._app.add_handler(CommandHandler("status", self._auth_wrapper(cmd_status)))
        self._app.add_handler(CommandHandler("positions", self._auth_wrapper(cmd_positions)))
        self._app.add_handler(CommandHandler("fees", self._auth_wrapper(cmd_fees)))
        self._app.add_handler(CommandHandler("pause", self._auth_wrapper(cmd_pause)))
        self._app.add_handler(CommandHandler("resume", self._auth_wrapper(cmd_resume)))
        self._app.add_handler(CommandHandler("history", self._auth_wrapper(cmd_history)))

        await self._app.initialize()
        await self._app.start()
        await self._app.updater.start_polling()

        logger.info("telegram_bot_started")
        await self.send_alert("bot_started", {"message": "Bot Online — $30 Shadow Trader active"})

    async def stop(self) -> None:
        if self._app:
            await self._app.updater.stop()
            await self._app.stop()
            await self._app.shutdown()
            logger.info("telegram_bot_stopped")

    async def send_alert(self, alert_type: str, data: dict[str, Any]) -> None:
        if not self._app:
            return
        text = format_alert(alert_type, data)
        for chat_id in self.allowed_ids:
            try:
                await self._app.bot.send_message(
                    chat_id=chat_id,
                    text=text,
                    parse_mode="Markdown",
                )
                self._chat_ids.add(chat_id)
            except Exception as e:
                logger.error("telegram_send_error", chat_id=chat_id, error=str(e))

    def _auth_wrapper(self, handler_func):
        async def wrapped(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            if update.effective_user is None:
                return
            user_id = update.effective_user.id
            if user_id not in self.allowed_ids:
                logger.warning("telegram_unauthorized_access", user_id=user_id)
                await update.message.reply_text("Unauthorized.")
                return
            context.user_data["portfolio"] = self.portfolio
            context.user_data["circuit_breaker"] = self.circuit_breaker
            context.user_data["pause_event"] = self.pause_event
            context.user_data["telegram_bot"] = self
            await handler_func(update, context)

        return wrapped
