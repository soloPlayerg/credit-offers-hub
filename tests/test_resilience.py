import asyncio

import pytest

from credit_offers.lenders.token import TokenCache
from credit_offers.resilience import (
    CircuitBreaker,
    CircuitOpenError,
    CircuitState,
    TransientError,
    retry,
)


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


async def fail() -> str:
    raise TransientError("boom")


async def succeed() -> str:
    return "ok"


async def test_retry_recovers_after_transient_errors() -> None:
    calls = 0

    async def flaky() -> str:
        nonlocal calls
        calls += 1
        return await (fail() if calls < 3 else succeed())

    assert await retry(flaky, attempts=3, base_delay=0) == "ok"
    assert calls == 3


async def test_retry_backoff_grows_and_does_not_sleep_after_last_attempt() -> None:
    delays: list[float] = []

    async def sleep(seconds: float) -> None:
        delays.append(seconds)

    with pytest.raises(TransientError):
        await retry(fail, attempts=3, base_delay=1, sleep=sleep)
    assert len(delays) == 2
    assert delays[0] <= 1
    assert delays[1] <= 2


async def test_breaker_opens_then_recovers_through_a_probe() -> None:
    clock = Clock()
    breaker = CircuitBreaker(failure_threshold=2, reset_seconds=10, clock=clock)
    for _ in range(2):
        with pytest.raises(TransientError):
            await breaker.run(fail)
    with pytest.raises(CircuitOpenError):
        await breaker.run(succeed)

    clock.now = 10
    assert breaker.state is CircuitState.HALF_OPEN
    assert await breaker.run(succeed) == "ok"
    assert breaker.state is CircuitState.CLOSED


async def test_failed_probe_reopens_the_breaker() -> None:
    clock = Clock()
    breaker = CircuitBreaker(failure_threshold=1, reset_seconds=10, clock=clock)
    with pytest.raises(TransientError):
        await breaker.run(fail)
    clock.now = 10
    with pytest.raises(TransientError):
        await breaker.run(fail)
    assert breaker.state is CircuitState.OPEN


async def test_half_open_breaker_lets_only_one_probe_through() -> None:
    clock = Clock()
    breaker = CircuitBreaker(failure_threshold=1, reset_seconds=10, clock=clock)
    with pytest.raises(TransientError):
        await breaker.run(fail)
    clock.now = 10
    release = asyncio.Event()

    async def slow_probe() -> str:
        await release.wait()
        return "ok"

    probe = asyncio.create_task(breaker.run(slow_probe))
    await asyncio.sleep(0)
    with pytest.raises(CircuitOpenError):
        await breaker.run(succeed)
    release.set()
    assert await probe == "ok"


async def test_token_cache_refreshes_once_for_concurrent_callers_and_on_expiry() -> None:
    clock = Clock()
    fetched = 0

    async def fetch() -> tuple[str, float]:
        nonlocal fetched
        fetched += 1
        await asyncio.sleep(0)
        return f"token-{fetched}", 100

    cache = TokenCache(fetch, leeway_seconds=10, clock=clock)
    assert set(await asyncio.gather(*(cache.get() for _ in range(5)))) == {"token-1"}
    clock.now = 90
    assert await cache.get() == "token-2"
