from __future__ import annotations

from abc import ABC, abstractmethod

from src.execution.order_builder import Order


class BaseExecutor(ABC):
    @abstractmethod
    async def execute(self, order: Order) -> bool:
        ...

    @abstractmethod
    async def check_fills(self) -> None:
        ...

    @abstractmethod
    async def monitor_positions(self) -> None:
        ...
