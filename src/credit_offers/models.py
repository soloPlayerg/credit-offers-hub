from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class SimulationRequest(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2, examples=["10000.00"])
    installments: int = Field(ge=1, le=120, examples=[48])


class Offer(BaseModel):
    lender: str
    monthly_rate: Decimal = Field(description="Monthly rate as a fraction (0.0179 = 1.79%)")
    installments: int
    installment_amount: Decimal
    total_amount: Decimal


class FailureReason(StrEnum):
    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"
    CIRCUIT_OPEN = "circuit_open"
    REJECTED = "rejected"
    INVALID_RESPONSE = "invalid_response"


class LenderFailure(BaseModel):
    lender: str
    reason: FailureReason
    detail: str


class Simulation(BaseModel):
    id: UUID
    created_at: datetime
    amount: Decimal
    installments: int
    offers: list[Offer] = Field(description="Cheapest total first")
    failures: list[LenderFailure]


class LenderStatus(BaseModel):
    lender: str
    circuit: str
