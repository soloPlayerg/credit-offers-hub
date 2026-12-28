"""Fictional lenders for local runs and tests. They misbehave on purpose.

Each lender lives under its own path so a single process can play all of them.
"""

import asyncio
import random
import secrets
from decimal import Decimal
from typing import Annotated

from fastapi import FastAPI, Form, Header, HTTPException
from pydantic import BaseModel

from .finance import installment_amount


class QuoteBody(BaseModel):
    amount: Decimal
    term_months: int


def create_fake_lenders(
    *, flaky_error_rate: float = 0.4, slow_seconds: float = 10.0, token_ttl: int = 300
) -> FastAPI:
    app = FastAPI(title="Fake lenders")
    tokens: set[str] = set()
    app.state.tokens = tokens
    app.state.tokens_issued = 0

    @app.post("/{lender}/oauth/token")
    async def token(lender: str, grant_type: Annotated[str, Form()]) -> dict[str, object]:
        value = secrets.token_hex(8)
        tokens.add(value)
        app.state.tokens_issued += 1
        return {"access_token": value, "expires_in": token_ttl}

    @app.post("/{lender}/v1/quotes")
    async def quote(
        lender: str, body: QuoteBody, authorization: Annotated[str, Header()]
    ) -> dict[str, object]:
        if authorization.removeprefix("Bearer ") not in tokens:
            raise HTTPException(401)
        if lender == "flaky" and random.random() < flaky_error_rate:
            raise HTTPException(503)
        if lender == "slow":
            await asyncio.sleep(slow_seconds)
        if body.term_months > 96:
            raise HTTPException(422)
        return {"monthly_rate_percent": 1.79 if lender == "aurora" else 1.92}

    @app.get("/{lender}/simulate")
    async def simulate(
        lender: str, valueCents: int, installments: int, x_api_key: Annotated[str, Header()]
    ) -> dict[str, object]:
        rate = Decimal("0.0165")
        value = installment_amount(Decimal(valueCents) / 100, rate, installments)
        return {"installmentCents": int(value * 100), "rate": str(rate)}

    return app
