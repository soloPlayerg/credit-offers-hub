from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import create_async_engine

from .aggregator import Aggregator
from .config import Settings
from .lenders import build_lender
from .models import LenderStatus, Simulation, SimulationRequest
from .storage import SimulationStore


def _aggregator(request: Request) -> Aggregator:
    aggregator: Aggregator = request.app.state.aggregator
    return aggregator


def _store(request: Request) -> SimulationStore:
    store: SimulationStore = request.app.state.store
    return store


AggregatorDep = Annotated[Aggregator, Depends(_aggregator)]
StoreDep = Annotated[SimulationStore, Depends(_store)]


def create_app(
    settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None
) -> FastAPI:
    """Build the app. Tests pass a `transport` to reach fake lenders without a network."""
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_async_engine(config.database_url)
        async with httpx.AsyncClient(
            transport=transport, timeout=config.lender_timeout_seconds
        ) as http:
            app.state.store = SimulationStore(engine)
            app.state.aggregator = Aggregator(
                [build_lender(lender, http) for lender in config.lenders],
                timeout_seconds=config.lender_timeout_seconds,
                max_attempts=config.max_attempts,
                backoff_base_seconds=config.backoff_base_seconds,
                breaker_failure_threshold=config.breaker_failure_threshold,
                breaker_reset_seconds=config.breaker_reset_seconds,
            )
            await app.state.store.create_schema()
            yield
        await engine.dispose()

    app = FastAPI(title="Credit Offers Hub", version="0.1.0", lifespan=lifespan)

    @app.post("/simulations", status_code=201)
    async def create_simulation(
        body: SimulationRequest, aggregator: AggregatorDep, store: StoreDep
    ) -> Simulation:
        """Ask every lender for an offer and return them cheapest first."""
        if body.amount > config.max_amount:
            raise HTTPException(422, f"amount cannot exceed {config.max_amount}")
        offers, failures = await aggregator.collect(body)
        return await store.save(body, offers, failures)

    @app.get("/simulations")
    async def list_simulations(
        store: StoreDep, limit: Annotated[int, Query(ge=1, le=100)] = 20
    ) -> list[Simulation]:
        return await store.recent(limit)

    @app.get("/simulations/{simulation_id}")
    async def get_simulation(simulation_id: UUID, store: StoreDep) -> Simulation:
        simulation = await store.get(simulation_id)
        if simulation is None:
            raise HTTPException(404, "simulation not found")
        return simulation

    @app.get("/lenders")
    async def lender_status(aggregator: AggregatorDep) -> list[LenderStatus]:
        """Circuit state of each lender, useful for dashboards and alerts."""
        return aggregator.status()

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
