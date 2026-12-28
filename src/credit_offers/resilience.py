"""Retry and circuit breaker, small enough to read in one sitting."""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from enum import StrEnum


class TransientError(Exception):
    """A failure that may succeed if tried again (connection drop, 5xx, 429)."""


class CircuitOpenError(Exception):
    """The breaker is refusing calls because the lender has been failing."""


async def retry[T](
    call: Callable[[], Awaitable[T]],
    *,
    attempts: int,
    base_delay: float,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> T:
    """Retry transient errors with exponential backoff and full jitter."""
    for attempt in range(1, attempts + 1):
        try:
            return await call()
        except TransientError:
            if attempt == attempts:
                raise
            await sleep(random.uniform(0, base_delay * 2 ** (attempt - 1)))
    raise ValueError("attempts must be at least 1")


class CircuitState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """Opens after N consecutive failures, then lets a single probe through after a pause."""

    def __init__(
        self,
        failure_threshold: int,
        reset_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._threshold = failure_threshold
        self._reset_seconds = reset_seconds
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None
        self._probing = False

    @property
    def state(self) -> CircuitState:
        if self._opened_at is None:
            return CircuitState.CLOSED
        if self._clock() - self._opened_at >= self._reset_seconds:
            return CircuitState.HALF_OPEN
        return CircuitState.OPEN

    async def run[T](self, call: Callable[[], Awaitable[T]]) -> T:
        state = self.state
        if state is CircuitState.OPEN or (state is CircuitState.HALF_OPEN and self._probing):
            raise CircuitOpenError
        self._probing = state is CircuitState.HALF_OPEN
        try:
            result = await call()
        except (TransientError, TimeoutError):
            self._failures += 1
            if self._probing or self._failures >= self._threshold:
                self._opened_at = self._clock()
            raise
        else:
            self._failures = 0
            self._opened_at = None
            return result
        finally:
            self._probing = False
