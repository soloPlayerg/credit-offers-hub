import asyncio
import time
from collections.abc import Awaitable, Callable


class TokenCache:
    """Caches an access token and makes sure concurrent callers trigger one refresh only."""

    def __init__(
        self,
        fetch: Callable[[], Awaitable[tuple[str, float]]],
        *,
        leeway_seconds: float = 30,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._leeway = leeway_seconds
        self._clock = clock
        self._lock = asyncio.Lock()
        self._token: str | None = None
        self._expires_at = 0.0

    async def get(self) -> str:
        async with self._lock:
            if self._token is None or self._clock() >= self._expires_at - self._leeway:
                token, ttl = await self._fetch()
                self._token = token
                self._expires_at = self._clock() + ttl
            return self._token

    def invalidate(self, token: str) -> None:
        """Drop `token`, unless another caller has already replaced it."""
        if self._token == token:
            self._token = None
