# Polymarket $30 Micro-Trading Bot

> **⚠️ WARNING:** This is a **demo/shadow-trading tool**. The $30 bankroll is **virtual**. Demo results do not guarantee live results. Trading binary options on Polymarket carries significant financial risk.

## Features

- **$30 Real-Data Shadow Trading** — connects to live Polymarket API, uses real orderbooks, calculates real P&L
- **Per-Share Fee Engine** — every trade accounts for $0.02/share fees, min fee floor, maker discounts
- **Web Dashboard** — FastAPI + WebSocket + Chart.js real-time UI
- **Telegram Bot** — commands for status, positions, fees; alerts for trade opens/closes/circuit breaker
- **3 Strategies** — Value/Edge, Mean Reversion, Momentum — all fee-aware
- **Circuit Breaker** — halts trading on daily drawdown (-$3), fee limit ($0.50), or consecutive losses (3)
- **Docker Single-Process** — lightweight, low-cost hosting

## Quick Start

### 1. Prerequisites

- Python 3.11+
- Docker (optional)

### 2. Configuration

Copy the environment template and fill in your keys:

```bash
cp .env.example .env
```

Edit `.env`:
```
POLYMARKET_API_KEY=your_key
POLYMARKET_PRIVATE_KEY=your_private_key
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_ALLOWED_IDS=123456789,987654321
```

Edit `config/settings.yaml` to adjust risk limits and strategy parameters.

### 3. Run with Python

```bash
pip install -r requirements.txt
python scripts/run_demo.py
```

### 4. Run with Docker

```bash
docker compose up --build
```

Dashboard: http://localhost:8080

## Telegram Setup

1. Create a bot via [@BotFather](https://t.me/botfather) and get the token
2. Get your Chat ID (message @userinfobot)
3. Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_ALLOWED_IDS` in `.env`

### Telegram Commands

| Command | Description |
|---------|-------------|
| `/start` | Welcome + quick status |
| `/status` | Full status (bankroll, P&L, positions, fees) |
| `/positions` | List open shadow positions with breakeven prices |
| `/fees` | Fee breakdown and drag analysis |
| `/pause` | Pause the trading loop |
| `/resume` | Resume trading (also clears circuit breaker) |
| `/history [n]` | Last n closed trades |

## Web Dashboard

Access at `http://localhost:8080`:

- Real-time bankroll, P&L, fees paid
- Open positions table with breakeven prices
- Equity curve chart with zero-fee overlay
- Trade history log with fee impact highlighting
- Circuit breaker status

## Switching to Live Mode

> **⚠️ Only do this when you understand the risks.**

1. Set `demo: false` in `config/settings.yaml`
2. Ensure `POLYMARKET_API_KEY` and `POLYMARKET_PRIVATE_KEY` are set
3. Start the bot

The same strategies, fee models, and risk limits apply — but orders are submitted to the real Polymarket CLOB API.

## Architecture

```
polymarket-bot/
├── config/          # YAML settings + fee profiles
├── src/
│   ├── config/      # Pydantic settings loader + validator
│   ├── fees/        # Per-share fee engine (CRITICAL)
│   ├── market/      # Polymarket API client + scanner
│   ├── strategies/  # Value, Mean Reversion, Momentum
│   ├── portfolio/   # Position tracking + equity curve
│   ├── execution/   # Shadow + Live executors
│   ├── risk/        # Circuit breaker + micro limits
│   ├── dashboard/   # FastAPI + WebSocket + HTML/JS
│   ├── telegram/    # Async Telegram bot
│   └── main.py      # Async orchestrator
├── tests/           # pytest test suite
├── docker/          # Dockerfile
└── docker-compose.yaml
```

## The Fee Trap

With a $30 bankroll, a $0.02/share fee is **existential**. The bot rejects any trade where the expected edge is less than the fee breakeven. This means many small-edge opportunities are skipped — that's by design. The bot acts more like a **fee-avoidance system that occasionally trades** than a system that occasionally checks fees.

## Testing

```bash
pytest tests/ -v
```

## License

MIT
