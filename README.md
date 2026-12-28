# Credit Offers Hub

One request in, ranked loan offers from many lenders out.

Every lender has its own API: different authentication, different units, different ways of
failing. This service hides that behind a single endpoint. It asks all lenders at the same time,
returns the offers cheapest first, and tells you exactly which lenders did not answer and why.

**Stack:** Python 3.13 · FastAPI · httpx · SQLAlchemy 2 (async) · PostgreSQL · Docker

## Run it

```bash
docker compose up --build
```

This starts the API, PostgreSQL and four fictional lenders, one of them unreliable and one far
too slow. Ask for a simulation:

```bash
curl -s localhost:8000/simulations \
  -H 'content-type: application/json' \
  -d '{"amount": "10000.00", "installments": 48}'
```

```jsonc
{
  "offers": [
    { "lender": "Cedar Credit",  "installment_amount": "303.24", "total_amount": "14555.52" },
    { "lender": "Aurora Bank",   "installment_amount": "312.24", "total_amount": "14987.52" },
    { "lender": "Flaky Finance", "installment_amount": "320.73", "total_amount": "15395.04" }
  ],
  "failures": [
    { "lender": "Slow Savings", "reason": "timeout", "detail": "no answer within 4s" }
  ]
  // trimmed: id, created_at, rates
}
```

Repeat it six times and the slow lender's circuit opens. Responses drop from 4 seconds to
milliseconds, because the service stops waiting for a lender that never answers.

Interactive docs are at <http://localhost:8000/docs>.

| Endpoint | What it does |
| --- | --- |
| `POST /simulations` | Ask every lender and store the result |
| `GET /simulations` | Most recent simulations |
| `GET /simulations/{id}` | One stored simulation |
| `GET /lenders` | Circuit state of each lender |

## How it works

```mermaid
flowchart LR
  C[Client] --> A[API] --> G[Aggregator]
  G --> B1[Circuit breaker] --> R1[Deadline + retries] --> L1[OAuth lender adapter]
  G --> B2[Circuit breaker] --> R2[Deadline + retries] --> L2[API key lender adapter]
  G --> P[(PostgreSQL)]
```

- **Partial results over errors.** A lender that fails becomes an entry in `failures`. The
  request still succeeds with everyone else's offers.
- **The deadline wraps the retries.** Three attempts can never take three times the timeout, so
  the response time has a fixed upper bound.
- **Only transient errors are retried.** Dropped connections, 429 and 5xx are; a refusal is not.
  Waits use exponential backoff with jitter to avoid synchronised retry storms.
- **One token refresh at a time.** Concurrent requests share a cached OAuth token, and a token
  revoked early is replaced once, transparently.
- **`Decimal` for money.** Floats cannot represent cents exactly.

To support a new lender, write an adapter with a single `simulate` method
([example](src/credit_offers/lenders/api_key.py)) and register it in
[`registry.py`](src/credit_offers/lenders/registry.py). Retries, deadlines and the circuit
breaker come for free.

## Development

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest          # no network or database needed
uv run ruff check .
uv run mypy            # strict mode
```

Settings are environment variables with the `HUB_` prefix, listed in
[`config.py`](src/credit_offers/config.py).

## Limits

- Circuit state lives in memory, so each API process learns about a bad lender on its own.
- Tables are created at startup. A production deployment would use migrations.
- The lenders are fictional and there is no user authentication.

## Em português

API que consulta vários bancos ao mesmo tempo e devolve as ofertas de crédito da mais barata para
a mais cara. Se um banco falha ou demora, os outros respondem normalmente e a falha aparece
explicada na resposta. Para rodar: `docker compose up --build`.

## License

[MIT](LICENSE)
