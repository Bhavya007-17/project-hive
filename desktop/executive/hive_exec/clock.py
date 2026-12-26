"""The clock. Steps take it as an argument, so tests never sleep."""

import asyncio
import time
from typing import Protocol


class Clock(Protocol):
    def now(self) -> float:
        """Seconds since 1970, UTC."""

    def mono(self) -> float:
        """The desktop's steady clock."""

    async def sleep(self, seconds: float) -> None: ...


class RealClock:
    def now(self) -> float:
        return time.time()

    def mono(self) -> float:
        return time.monotonic()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)


class FakeClock:
    """now = zero + t and mono = mono_zero + t. Time moves only when a test says so."""

    def __init__(self, zero: float = 1798113600.0, mono_zero: float = 18000.0, t: float = 0.0) -> None:
        self.zero = zero
        self.mono_zero = mono_zero
        self.t = t

    def set(self, t: float) -> None:
        if t < self.t:
            raise ValueError(f"The clock cannot go back: {t} is before {self.t}.")
        self.t = t

    def now(self) -> float:
        return self.zero + self.t

    def mono(self) -> float:
        return self.mono_zero + self.t

    async def sleep(self, seconds: float) -> None:
        """Moves the clock and lets other tasks run; it never waits."""
        self.set(self.t + max(seconds, 0.0))
        await asyncio.sleep(0)
