from __future__ import annotations

from typing import Any

from telegram import Update
from telegram.ext import ContextTypes

from src.portfolio.manager import PortfolioManager
from src.risk.circuit_breaker import CircuitBreaker
from src.telegram.formatters import format_alert
from src.utils.helpers import round_price


def _get_portfolio(context: ContextTypes.DEFAULT_TYPE) -> PortfolioManager | None:
    return context.user_data.get("portfolio")


def _get_circuit_breaker(context: ContextTypes.DEFAULT_TYPE) -> CircuitBreaker | None:
    return context.user_data.get("circuit_breaker")


def _get_pause_event(context: ContextTypes.DEFAULT_TYPE) -> Any | None:
    return context.user_data.get("pause_event")


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    portfolio = _get_portfolio(context)
    if not portfolio:
        await update.message.reply_text("Bot initializing...")
        return
    state = portfolio.state_dict()
    msg = (
        f"🤖 *Polymarket $30 Bot*\n"
        f"Bankroll: `${state['total_equity']:.2f}`\n"
        f"Open Positions: {state['open_position_count']}\n"
        f"Net P&L: `{state['total_net_pnl']:+.2f}`\n"
        f"Trades: {state['win_count']}W / {state['loss_count']}L\n"
        f"_Use /status, /positions, /fees, /pause, /resume_"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    portfolio = _get_portfolio(context)
    cb = _get_circuit_breaker(context)
    if not portfolio:
        await update.message.reply_text("Initializing...")
        return
    p = portfolio.state_dict()
    cb_state = cb.state_dict() if cb else {}
    cb_status = "🛑 TRIPPED" if cb_state.get("is_tripped") else "✅ Armed"
    msg = (
        f"📊 *Current Status*\n"
        f"Starting: `${p['starting_capital']:.2f}`\n"
        f"Equity: `${p['total_equity']:.2f}`\n"
        f"Cash: `${p['cash']:.2f}`\n"
        f"Exposure: `${p['current_exposure']:.2f}`\n"
        f"Net P&L: `{p['total_net_pnl']:+.2f}`\n"
        f"Open Pos: {p['open_position_count']}\n"
        f"Win Rate: `{p['win_rate']:.1f}%`\n"
        f"Fees Paid: `${p['total_fees_paid']:.2f}`\n"
        f"Circuit Breaker: {cb_status}"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


async def cmd_positions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    portfolio = _get_portfolio(context)
    if not portfolio:
        await update.message.reply_text("Initializing...")
        return
    positions = list(portfolio.positions.values())
    if not positions:
        await update.message.reply_text("No open positions.")
        return
    lines: list[str] = ["📋 *Open Positions*"]
    for p in positions:
        if not p.is_open:
            continue
        lines.append(
            f"\n• *{p.market_question or p.market_id[:40]}...*\n"
            f"  Side: `{p.side.value}` | Entry: `${p.entry_price:.4f}`\n"
            f"  Shares: `{p.shares:.2f}` | Cost: `${p.cost_basis:.2f}`\n"
            f"  Breakeven: `${p.breakeven_price:.4f}` | TP: `${p.take_profit:.4f}` | SL: `${p.stop_loss:.4f}`"
        )
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def cmd_fees(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    portfolio = _get_portfolio(context)
    cb = _get_circuit_breaker(context)
    if not portfolio:
        await update.message.reply_text("Initializing...")
        return
    p = portfolio.state_dict()
    daily_fees = p["total_fees_paid"]
    daily_fee_limit = cb.max_daily_fee_spend if cb else 0.50
    pnl = p["total_net_pnl"]
    total_cost_plus_fees = abs(pnl) + daily_fees
    fee_drag = (daily_fees / total_cost_plus_fees * 100) if total_cost_plus_fees > 0 else 0
    msg = (
        f"💰 *Fee Report*\n"
        f"Total Fees Paid: `${daily_fees:.4f}`\n"
        f"Daily Limit: `${daily_fee_limit:.2f}`\n"
        f"Fee Drag: `{fee_drag:.1f}%`\n"
        f"Net P&L: `{pnl:+.2f}`\n\n"
        f"_Per Share: Buy `$0.02` | Sell `$0.02` | Min Order `$0.05`_"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


async def cmd_pause(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    pause_event = _get_pause_event(context)
    if pause_event:
        pause_event.set()
        await update.message.reply_text("⏸️ *Trading Paused*", parse_mode="Markdown")


async def cmd_resume(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    pause_event = _get_pause_event(context)
    cb = _get_circuit_breaker(context)
    if pause_event:
        pause_event.clear()
    if cb:
        cb.manual_resume()
    await update.message.reply_text("▶️ *Trading Resumed*", parse_mode="Markdown")


async def cmd_history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    portfolio = _get_portfolio(context)
    if not portfolio:
        await update.message.reply_text("Initializing...")
        return
    n = 5
    if context.args:
        try:
            n = max(1, min(20, int(context.args[0])))
        except ValueError:
            pass
    closed = portfolio.closed_positions[-n:]
    if not closed:
        await update.message.reply_text("No closed trades.")
        return
    lines: list[str] = [f"📜 *Last {len(closed)} Trades*"]
    for p in reversed(closed):
        gross = (p.shares * (getattr(p, "exit_price", p.entry_price) or p.entry_price)) - p.cost_basis
        fee = p.entry_fee or 0
        net = gross - fee
        emoji = "🟢" if net > 0 else "🔴"
        lines.append(
            f"\n{emoji} *{p.market_question or p.market_id[:30]}...*\n"
            f"  Entry: `${p.entry_price:.4f}` | Gross: `{gross:+.4f}`\n"
            f"  Fees: `-${fee:.4f}` | Net: `{net:+.4f}`"
        )
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")
