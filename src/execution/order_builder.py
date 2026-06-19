from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from src.fees.breakeven import FeeBreakevenCalculator
from src.fees.models import FeeModel
from src.strategies.base import Side
from src.utils.helpers import clamp, round_price


class OrderType(Enum):
    LIMIT = "LIMIT"
    MARKET = "MARKET"


@dataclass
class Order:
    id: str = ""
    market_id: str = ""
    condition_id: str = ""
    token_id: str = ""
    side: Side = Side.YES
    order_type: OrderType = OrderType.LIMIT
    price: float = 0.0
    shares: float = 0.0
    take_profit: float = 0.0
    stop_loss: float = 0.0
    breakeven_price: float = 0.0
    is_maker: bool = True


class OrderBuilder:
    def __init__(self, fee_model: FeeModel) -> None:
        self.fee_model = fee_model
        self._breakeven_calc = FeeBreakevenCalculator(fee_model)

    def build_order(
        self,
        market_id: str,
        condition_id: str,
        token_id: str,
        side: Side,
        entry_price: float,
        shares: float,
        prefer_limit: bool = True,
    ) -> Order:
        is_maker = prefer_limit
        breakeven = self._breakeven_calc.calculate(entry_price, shares, is_maker=is_maker)
        fee_gap = breakeven.fee_gap

        take_profit = round_price(entry_price + (2.0 * fee_gap))
        stop_loss = round_price(clamp(entry_price - fee_gap, 0.01, entry_price))
        order_id = f"{market_id}_{entry_price}_{shares}"

        return Order(
            id=order_id,
            market_id=market_id,
            condition_id=condition_id,
            token_id=token_id,
            side=side,
            order_type=OrderType.LIMIT if prefer_limit else OrderType.MARKET,
            price=entry_price,
            shares=shares,
            take_profit=take_profit,
            stop_loss=stop_loss,
            breakeven_price=breakeven.min_profitable_exit_price,
            is_maker=is_maker,
        )
