from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from credit_offers.api import create_app
from credit_offers.config import LenderConfig, Settings

type ClientFactory = Callable[..., AbstractAsyncContextManager[httpx.AsyncClient]]


def lender(name: str, kind: str = "oauth_json") -> LenderConfig:
    return LenderConfig(name=name, kind=kind, base_url=f"http://lenders/{name}")


@pytest.fixture
def client_for(tmp_path: Path) -> ClientFactory:
    """Start the real app against an in-process lender app, with SQLite as the database."""

    @asynccontextmanager
    async def start(
        lenders_app: FastAPI | httpx.AsyncBaseTransport,
        lenders: list[LenderConfig],
        **overrides: object,
    ) -> AsyncIterator[httpx.AsyncClient]:
        values: dict[str, object] = {
            "database_url": f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
            "lenders": lenders,
            "lender_timeout_seconds": 2.0,
            "backoff_base_seconds": 0.0,
        }
        settings = Settings(**(values | overrides))  # type: ignore[arg-type]
        transport = (
            httpx.ASGITransport(lenders_app) if isinstance(lenders_app, FastAPI) else lenders_app
        )
        app = create_app(settings, transport)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://hub") as client,
        ):
            yield client

    return start
