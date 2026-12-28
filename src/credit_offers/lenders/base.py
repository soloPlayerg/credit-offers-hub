from abc import ABC, abstractmethod
from typing import Any

import httpx

from ..config import LenderConfig
from ..models import Offer, SimulationRequest
from ..resilience import TransientError


class LenderRejectedError(Exception):
    """The lender understood the request and declined it. Retrying will not help."""


class LenderResponseError(Exception):
    """The lender answered with something we cannot interpret."""


class Lender(ABC):
    """One adapter per lender API. Adapters translate; they do not retry or time out."""

    def __init__(self, config: LenderConfig, http: httpx.AsyncClient) -> None:
        self.name = config.name
        self._config = config
        self._http = http

    @abstractmethod
    async def simulate(self, request: SimulationRequest) -> Offer: ...

    async def _send(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """Send a request and sort HTTP failures into transient and permanent ones."""
        try:
            response = await self._http.request(method, self._config.base_url + path, **kwargs)
        except httpx.TransportError as exc:
            raise TransientError(f"{type(exc).__name__} while calling lender") from exc
        if response.status_code == 429 or response.status_code >= 500:
            raise TransientError(f"lender returned HTTP {response.status_code}")
        return response
