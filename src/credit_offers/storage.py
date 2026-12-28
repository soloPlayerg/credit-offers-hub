from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, Numeric, select
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .models import LenderFailure, Offer, Simulation, SimulationRequest


class Base(DeclarativeBase):
    pass


class SimulationRow(Base):
    __tablename__ = "simulations"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    installments: Mapped[int]
    # Offers are a snapshot that is only ever read back whole, so JSON fits better than a join.
    offers: Mapped[list[dict[str, object]]] = mapped_column(JSON)
    failures: Mapped[list[dict[str, object]]] = mapped_column(JSON)


class SimulationStore:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._session = async_sessionmaker(engine, expire_on_commit=False)

    async def create_schema(self) -> None:
        async with self._engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    async def save(
        self, request: SimulationRequest, offers: list[Offer], failures: list[LenderFailure]
    ) -> Simulation:
        row = SimulationRow(
            id=uuid4(),
            created_at=datetime.now(UTC),
            amount=request.amount,
            installments=request.installments,
            offers=[offer.model_dump(mode="json") for offer in offers],
            failures=[failure.model_dump(mode="json") for failure in failures],
        )
        async with self._session.begin() as session:
            session.add(row)
        return _to_model(row)

    async def get(self, simulation_id: UUID) -> Simulation | None:
        async with self._session() as session:
            row = await session.get(SimulationRow, simulation_id)
        return _to_model(row) if row else None

    async def recent(self, limit: int) -> list[Simulation]:
        query = select(SimulationRow).order_by(SimulationRow.created_at.desc()).limit(limit)
        async with self._session() as session:
            rows = (await session.scalars(query)).all()
        return [_to_model(row) for row in rows]


def _to_model(row: SimulationRow) -> Simulation:
    return Simulation.model_validate(row, from_attributes=True)
