from __future__ import annotations

from src.market.parser import parse_market, parse_orderbook


def test_parse_market_with_tokens() -> None:
    raw = {
        "condition_id": "0xabc123",
        "question": "Will X happen?",
        "active": True,
        "closed": False,
        "accepting_orders": True,
        "minimum_order_size": 5,
        "minimum_tick_size": 0.01,
        "maker_base_fee": 1000,
        "taker_base_fee": 1000,
        "tokens": [
            {"token_id": "tok1", "outcome": "Yes", "price": 0.45, "winner": False},
            {"token_id": "tok2", "outcome": "No", "price": 0.55, "winner": False},
        ],
    }
    market = parse_market(raw)
    assert market is not None
    assert market.id == "0xabc123"
    assert market.question == "Will X happen?"
    assert market.outcomes == ["Yes", "No"]
    assert market.outcome_prices == [0.45, 0.55]
    assert market.token_ids == ["tok1", "tok2"]
    assert market.has_winner is False
    assert market.active is True
    assert market.closed is False
    assert market.accepting_orders is True
    assert market.maker_base_fee == 1000


def test_parse_market_with_winner() -> None:
    raw = {
        "condition_id": "0xdef456",
        "question": "Resolved?",
        "active": True,
        "closed": True,
        "accepting_orders": True,
        "tokens": [
            {"token_id": "tok1", "outcome": "Yes", "price": 1.0, "winner": True},
            {"token_id": "tok2", "outcome": "No", "price": 0.0, "winner": False},
        ],
    }
    market = parse_market(raw)
    assert market is not None
    assert market.has_winner is True
    assert market.closed is True


def test_parse_market_empty() -> None:
    assert parse_market({}) is not None
    assert parse_market(None) is None


def test_parse_orderbook() -> None:
    raw = {
        "bids": [{"price": "0.48", "size": "100"}, {"price": "0.47", "size": "200"}],
        "asks": [{"price": "0.52", "size": "150"}, {"price": "0.53", "size": "250"}],
    }
    ob = parse_orderbook("m1", raw)
    assert ob.market_id == "m1"
    assert ob.best_bid == 0.48
    assert ob.best_ask == 0.52
    assert ob.spread == 0.04
    assert ob.mid_price == 0.50


def test_parse_orderbook_empty() -> None:
    ob = parse_orderbook("m1", {})
    assert ob.best_bid == 0.0
    assert ob.best_ask == 0.0
    assert ob.spread == 0.0
