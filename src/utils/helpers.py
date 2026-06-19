from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_UP
from typing import Union


def round_price(value: float, decimals: int = 4) -> float:
    return float(Decimal(str(value)).quantize(Decimal(f"1.{'0'*decimals}"), rounding=ROUND_HALF_UP))


def round_shares(value: float, decimals: int = 2) -> float:
    return float(Decimal(str(value)).quantize(Decimal(f"1.{'0'*decimals}"), rounding=ROUND_HALF_UP))


def round_usd(value: float, decimals: int = 2) -> float:
    return float(Decimal(str(value)).quantize(Decimal(f"1.{'0'*decimals}"), rounding=ROUND_HALF_UP))


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def safe_div(numerator: float, denominator: float, default: float = 0.0) -> float:
    if denominator == 0 or abs(denominator) < 1e-15:
        return default
    return numerator / denominator
