from decimal import Decimal, InvalidOperation

from ..models import Offer, SimulationRequest
from .base import Lender, LenderRejectedError, LenderResponseError


class ApiKeyLender(Lender):
    """Lender with a static API key that works in cents and returns the installment itself."""

    async def simulate(self, request: SimulationRequest) -> Offer:
        response = await self._send(
            "GET",
            "/simulate",
            headers={"X-Api-Key": self._config.client_secret},
            params={
                "valueCents": int(request.amount * 100),
                "installments": request.installments,
            },
        )
        if response.status_code != 200:
            raise LenderRejectedError(f"lender returned HTTP {response.status_code}")
        try:
            body = response.json()
            installment = Decimal(int(body["installmentCents"])) / 100
            rate = Decimal(str(body["rate"]))
        except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
            raise LenderResponseError("unexpected simulation payload") from exc
        return Offer(
            lender=self.name,
            monthly_rate=rate,
            installments=request.installments,
            installment_amount=installment,
            total_amount=installment * request.installments,
        )
