import asyncio
import logging
from collections.abc import Sequence

from .lenders import Lender, LenderRejectedError, LenderResponseError
from .models import FailureReason, LenderFailure, LenderStatus, Offer, SimulationRequest
from .resilience import CircuitBreaker, CircuitOpenError, TransientError, retry

logger = logging.getLogger(__name__)


class Aggregator:
    """Asks every lender at once. One slow or broken lender never sinks the request."""

    def __init__(
        self,
        lenders: Sequence[Lender],
        *,
        timeout_seconds: float,
        max_attempts: int,
        backoff_base_seconds: float,
        breaker_failure_threshold: int,
        breaker_reset_seconds: float,
    ) -> None:
        self._timeout = timeout_seconds
        self._attempts = max_attempts
        self._backoff = backoff_base_seconds
        self._lenders = [
            (lender, CircuitBreaker(breaker_failure_threshold, breaker_reset_seconds))
            for lender in lenders
        ]

    async def collect(self, request: SimulationRequest) -> tuple[list[Offer], list[LenderFailure]]:
        results = await asyncio.gather(
            *(self._ask(lender, breaker, request) for lender, breaker in self._lenders)
        )
        offers = [r for r in results if isinstance(r, Offer)]
        failures = [r for r in results if isinstance(r, LenderFailure)]
        offers.sort(key=lambda offer: (offer.total_amount, offer.lender))
        return offers, failures

    def status(self) -> list[LenderStatus]:
        return [LenderStatus(lender=le.name, circuit=br.state) for le, br in self._lenders]

    async def _ask(
        self, lender: Lender, breaker: CircuitBreaker, request: SimulationRequest
    ) -> Offer | LenderFailure:
        async def attempt() -> Offer:
            # The deadline covers all attempts, so retries cannot stretch the response time.
            async with asyncio.timeout(self._timeout):
                return await retry(
                    lambda: lender.simulate(request),
                    attempts=self._attempts,
                    base_delay=self._backoff,
                )

        try:
            return await breaker.run(attempt)
        except TimeoutError:
            reason, detail = FailureReason.TIMEOUT, f"no answer within {self._timeout:g}s"
        except CircuitOpenError:
            reason, detail = FailureReason.CIRCUIT_OPEN, "skipped after repeated failures"
        except TransientError as exc:
            reason, detail = FailureReason.UNAVAILABLE, str(exc)
        except LenderRejectedError as exc:
            reason, detail = FailureReason.REJECTED, str(exc)
        except LenderResponseError as exc:
            reason, detail = FailureReason.INVALID_RESPONSE, str(exc)
        logger.warning("lender=%s reason=%s detail=%s", lender.name, reason, detail)
        return LenderFailure(lender=lender.name, reason=reason, detail=detail)
