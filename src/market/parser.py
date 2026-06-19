from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from src.utils.helpers import round_price


class MarketData(BaseModel):
    id: str = ""
    question: str = ""
    condition_id: str = ""
    outcomes: list[str] = []
    outcome_prices: list[float] = []
    token_ids: list[str] = []
    has_winner: bool = False
    volume: float = 0.0
    liquidity: float = 0.0
    end_date: datetime | None = None
    active: bool = True
    closed: bool = False
    accepting_orders: bool = False
    maker_base_fee: int = 0
    taker_base_fee: int = 0
    min_order_size: float = 0.0
    min_tick_size: float = 0.01
    neg_risk: bool = False


class OrderbookLevel(BaseModel):
    price: float = 0.0
    size: float = 0.0


class OrderbookData(BaseModel):
    market_id: str = ""
    bids: list[OrderbookLevel] = Field(default_factory=list)
    asks: list[OrderbookLevel] = Field(default_factory=list)
    spread: float = 0.0
    best_bid: float = 0.0
    best_ask: float = 0.0
    mid_price: float = 0.0


def parse_market(raw: dict[str, Any] | None) -> MarketData | None:
    if raw is None:
        return None
    try:
        tokens = raw.get("tokens", [])
        outcomes: list[str] = []
        outcome_prices: list[float] = []
        token_ids: list[str] = []
        has_winner = False

        for t in tokens:
            if isinstance(t, dict):
                outcome = t.get("outcome", "")
                price = t.get("price")
                tid = t.get("token_id", "")
                if outcome:
                    outcomes.append(str(outcome))
                if price is not None:
                    outcome_prices.append(float(price))
                if tid:
                    token_ids.append(str(tid))
                if t.get("winner"):
                    has_winner = True

        market_id = str(raw.get("condition_id", raw.get("id", "")))

        end_date_str = raw.get("end_date_iso", raw.get("endDate"))
        end_date = None
        if end_date_str:
            try:
                end_date = datetime.fromisoformat(str(end_date_str).replace("Z", "+00:00"))
            except (ValueError, TypeError):
                end_date = None

        return MarketData(
            id=market_id,
            question=str(raw.get("question", "")),
            condition_id=market_id,
            outcomes=outcomes,
            outcome_prices=[round_price(p) for p in outcome_prices],
            token_ids=token_ids,
            has_winner=has_winner,
            volume=0.0,
            liquidity=0.0,
            end_date=end_date,
            active=bool(raw.get("active", True)),
            closed=bool(raw.get("closed", False)),
            accepting_orders=bool(raw.get("accepting_orders", False)),
            maker_base_fee=int(raw.get("maker_base_fee", 0)),
            taker_base_fee=int(raw.get("taker_base_fee", 0)),
            min_order_size=float(raw.get("minimum_order_size", 0)),
            min_tick_size=float(raw.get("minimum_tick_size", 0.01)),
            neg_risk=bool(raw.get("neg_risk", False)),
        )
    except (ValueError, TypeError, KeyError):
        return None


def parse_orderbook(market_id: str, raw: dict[str, Any]) -> OrderbookData:
    bids_raw = raw.get("bids", [])
    asks_raw = raw.get("asks", [])

    bids = [_parse_level(lvl) for lvl in bids_raw if lvl]
    asks = [_parse_level(lvl) for lvl in asks_raw if lvl]

    bids.sort(key=lambda x: x.price, reverse=True)
    asks.sort(key=lambda x: x.price)

    best_bid = bids[0].price if bids else 0.0
    best_ask = asks[0].price if asks else 0.0
    spread = round_price(best_ask - best_bid) if best_bid > 0 and best_ask > 0 else 0.0
    mid_price = round_price((best_bid + best_ask) / 2.0) if best_bid > 0 and best_ask > 0 else 0.0

    return OrderbookData(
        market_id=market_id,
        bids=bids,
        asks=asks,
        spread=spread,
        best_bid=best_bid,
        best_ask=best_ask,
        mid_price=mid_price,
    )


def _parse_level(lvl: Any) -> OrderbookLevel | None:
    if isinstance(lvl, dict):
        price = float(lvl.get("price", 0))
        size = float(lvl.get("size", lvl.get("shares", 0)))
        return OrderbookLevel(price=round_price(price), size=round_price(size, 2))
    if isinstance(lvl, (list, tuple)) and len(lvl) >= 2:
        return OrderbookLevel(price=round_price(float(lvl[0])), size=round_price(float(lvl[1]), 2))
    return None
