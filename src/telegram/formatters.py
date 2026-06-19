from __future__ import annotations

from typing import Any


def format_alert(alert_type: str, data: dict[str, Any]) -> str:
    formatter = _FORMATTERS.get(alert_type, _default_format)
    return formatter(data)


def _default_format(data: dict[str, Any]) -> str:
    return f"ℹ️ {data.get('message', 'No details')}"


def _format_trade_opened(data: dict[str, Any]) -> str:
    pos = data.get("position", {})
    return (
        f"🟢 *TRADE OPENED (DEMO)*\n"
        f"Market: `{pos.get('market_question', pos.get('market_id', 'Unknown'))}`\n"
        f"Side: `{pos.get('side', '?')}` | Entry: `${pos.get('entry_price', 0):.4f}`\n"
        f"Shares: `{pos.get('shares', 0):.2f}` | Cost: `${pos.get('cost_basis', 0):.2f}`\n"
        f"Fee Breakeven: `${pos.get('breakeven_price', 0):.4f}`\n"
        f"Target Exit: `${pos.get('take_profit', 0):.4f}`"
    )


def _format_trade_closed(data: dict[str, Any]) -> str:
    pos = data.get("position", {})
    entry = pos.get("entry_price", 0)
    exit_price = data.get("exit_price", entry)
    shares = pos.get("shares", 0)
    gross_pnl = (exit_price - entry) * shares
    sell_fee = data.get("sell_fee", 0)
    entry_fee = pos.get("entry_fee", 0)
    total_fees = sell_fee + entry_fee
    net_pnl = gross_pnl - total_fees
    fee_per_share = total_fees / shares if shares > 0 else 0
    emoji = "🎉" if net_pnl > 0 else "😞"
    return (
        f"🔴 *TRADE CLOSED (DEMO)*\n"
        f"Market: `{pos.get('market_question', pos.get('market_id', 'Unknown'))}`\n"
        f"Entry: `${entry:.4f}` → Exit: `${exit_price:.4f}`\n"
        f"Gross P&L: `{gross_pnl:+.4f}`\n"
        f"Fees: `-${total_fees:.4f}` (`${fee_per_share:.4f}/share`)\n"
        f"*Net P&L: `{net_pnl:+.4f}`* {emoji}"
    )


def _format_fee_trap(data: dict[str, Any]) -> str:
    return (
        f"⚠️ *FEE TRAP REJECTED*\n"
        f"Market: `{data.get('market', 'Unknown')}`\n"
        f"Expected Edge: `{data.get('expected_edge', 0):.2f}¢`\n"
        f"Fee Breakeven: `{data.get('fee_breakeven', 0):.2f}¢`\n"
        f"*Trade skipped to protect capital.*"
    )


def _format_circuit_breaker(data: dict[str, Any]) -> str:
    return (
        f"🛑 *CIRCUIT BREAKER TRIGGERED*\n"
        f"Reason: `{data.get('reason', 'Unknown')}`\n"
        f"Trading halted. Use `/resume` to override."
    )


def _format_daily_report(data: dict[str, Any]) -> str:
    return (
        f"📊 *DAILY REPORT*\n"
        f"Starting: `${data.get('starting_capital', 0):.2f}` | "
        f"Ending: `${data.get('ending_capital', 0):.2f}`\n"
        f"P&L: `{data.get('pnl', 0):+.2f}` (`{data.get('pnl_pct', 0):+.2f}%`)\n"
        f"Trades: {data.get('wins', 0)}W / {data.get('losses', 0)}L\n"
        f"Total Fees: `${data.get('total_fees', 0):.2f}` "
        f"(Fee Drag: `{data.get('fee_drag_pct', 0):.1f}%`)\n"
        f"Status: Ready for tomorrow."
    )


def _format_bot_started(data: dict[str, Any]) -> str:
    return f"🤖 *Bot Online*\n{data.get('message', '')}"


_FORMATTERS: dict[str, Any] = {
    "trade_opened": _format_trade_opened,
    "trade_closed": _format_trade_closed,
    "fee_trap": _format_fee_trap,
    "circuit_breaker": _format_circuit_breaker,
    "daily_report": _format_daily_report,
    "bot_started": _format_bot_started,
}
