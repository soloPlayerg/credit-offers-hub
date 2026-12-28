from decimal import Decimal

import httpx
from conftest import ClientFactory, lender

from credit_offers.fake_lenders import create_fake_lenders

REQUEST = {"amount": "10000.00", "installments": 48}


async def test_ranks_offers_cheapest_first_and_persists_them(client_for: ClientFactory) -> None:
    lenders = [lender("aurora"), lender("cedar", "api_key")]
    async with client_for(create_fake_lenders(), lenders) as client:
        response = await client.post("/simulations", json=REQUEST)
        assert response.status_code == 201
        body = response.json()
        assert [offer["lender"] for offer in body["offers"]] == ["cedar", "aurora"]
        assert body["failures"] == []
        best = body["offers"][0]
        assert Decimal(best["total_amount"]) == Decimal(best["installment_amount"]) * 48

        stored = (await client.get(f"/simulations/{body['id']}")).json()
        assert (await client.get("/simulations")).json() == [stored]
        # SQLite, used only in tests, drops the UTC offset that PostgreSQL keeps.
        assert stored.pop("created_at") in body.pop("created_at")
        assert stored == body


async def test_slow_lender_is_reported_without_blocking_the_others(
    client_for: ClientFactory,
) -> None:
    lenders = [lender("slow"), lender("cedar", "api_key")]
    async with client_for(create_fake_lenders(), lenders, lender_timeout_seconds=0.2) as client:
        body = (await client.post("/simulations", json=REQUEST)).json()
    assert [offer["lender"] for offer in body["offers"]] == ["cedar"]
    assert body["failures"][0]["reason"] == "timeout"


async def test_circuit_opens_for_a_lender_that_keeps_failing(client_for: ClientFactory) -> None:
    calls = 0

    def always_down(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503)

    async with client_for(
        httpx.MockTransport(always_down),
        [lender("aurora")],
        max_attempts=2,
        breaker_failure_threshold=1,
    ) as client:
        first = (await client.post("/simulations", json=REQUEST)).json()
        second = (await client.post("/simulations", json=REQUEST)).json()
        status = (await client.get("/lenders")).json()
    assert first["failures"][0]["reason"] == "unavailable"
    assert second["failures"][0]["reason"] == "circuit_open"
    assert calls == 2, "the open circuit must not reach the lender"
    assert status == [{"lender": "aurora", "circuit": "open"}]


async def test_token_is_reused_and_refreshed_when_revoked(client_for: ClientFactory) -> None:
    fake = create_fake_lenders()
    async with client_for(fake, [lender("aurora")]) as client:
        await client.post("/simulations", json=REQUEST)
        await client.post("/simulations", json=REQUEST)
        assert fake.state.tokens_issued == 1

        fake.state.tokens.clear()
        body = (await client.post("/simulations", json=REQUEST)).json()
        assert len(body["offers"]) == 1
        assert fake.state.tokens_issued == 2


async def test_lender_rejection_is_not_retried(client_for: ClientFactory) -> None:
    async with client_for(create_fake_lenders(), [lender("aurora")]) as client:
        body = (await client.post("/simulations", json=REQUEST | {"installments": 120})).json()
    assert body["failures"][0]["reason"] == "rejected"


async def test_garbage_from_a_lender_is_contained(client_for: ClientFactory) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(200, text="<html>maintenance</html>"))
    async with client_for(transport, [lender("cedar", "api_key")]) as client:
        body = (await client.post("/simulations", json=REQUEST)).json()
    assert body["failures"][0]["reason"] == "invalid_response"


async def test_validation_and_not_found(client_for: ClientFactory) -> None:
    async with client_for(create_fake_lenders(), []) as client:
        for bad in ({"amount": "-1"}, {"installments": 0}, {"amount": "9999999"}):
            assert (await client.post("/simulations", json=REQUEST | bad)).status_code == 422
        missing = "/simulations/00000000-0000-0000-0000-000000000000"
        assert (await client.get(missing)).status_code == 404
