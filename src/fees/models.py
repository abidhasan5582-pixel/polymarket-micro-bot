from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from pydantic import BaseModel, Field


class FeeModel(BaseModel):
    fee_per_share_buy: float = Field(default=0.02, ge=0.0, description="Fee charged per share on buy")
    fee_per_share_sell: float = Field(default=0.02, ge=0.0, description="Fee charged per share on sell")
    fee_per_share_resolve: float = Field(default=0.0, ge=0.0, description="Fee charged per share on resolution")
    maker_discount: float = Field(default=1.0, ge=0.0, le=1.0, description="Fractional maker fee discount")
    min_fee_per_order: float = Field(default=0.05, ge=0.0, description="Minimum fee per order")
    max_fee_per_order: float = Field(default=5.0, ge=0.0, description="Maximum fee per order")


@dataclass
class TradeResult:
    gross_pnl: float = 0.0
    net_pnl: float = 0.0
    total_fees: float = 0.0
    fee_per_share: float = 0.0
    fee_drag_pct: float = 0.0
    entry_price: float = 0.0
    exit_price: float = 0.0
    shares: float = 0.0
    is_winner: bool = False


@dataclass
class BreakevenResult:
    min_profitable_exit_price: float = 0.0
    min_edge_required: float = 0.0
    breakeven_exit_without_fees: float = 0.0
    fee_gap: float = 0.0
