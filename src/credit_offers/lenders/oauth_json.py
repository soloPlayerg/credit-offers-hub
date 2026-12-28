from decimal import Decimal, InvalidOperation

import httpx

from ..config import LenderConfig
from ..finance import installment_amount
from ..models import Offer, SimulationRequest
from .base import Lender, LenderRejectedError, LenderResponseError
from .token import TokenCache


class OAuthJsonLender(Lender):
    """Lender with OAuth2 client credentials that returns a monthly rate in percent."""

    def __init__(self, config: LenderConfig, http: httpx.AsyncClient) -> None:
        super().__init__(config, http)
        self._tokens = TokenCache(self._fetch_token)

    async def _fetch_token(self) -> tuple[str, float]:
        response = await self._send(
            "POST",
            "/oauth/token",
            data={"grant_type": "client_credentials"},
            auth=(self._config.client_id, self._config.client_secret),
        )
        if response.status_code != 200:
            raise LenderRejectedError(f"authentication failed (HTTP {response.status_code})")
        try:
            body = response.json()
            return str(body["access_token"]), float(body["expires_in"])
        except (ValueError, KeyError, TypeError) as exc:
            raise LenderResponseError("unexpected token payload") from exc

    async def simulate(self, request: SimulationRequest) -> Offer:
        response = await self._quote(request)
        if response.status_code == 401:
            # The lender may revoke a token before its stated expiry: refresh it once.
            response = await self._quote(request, refresh=True)
        if response.status_code != 200:
            raise LenderRejectedError(f"lender returned HTTP {response.status_code}")
        try:
            rate = Decimal(str(response.json()["monthly_rate_percent"])) / 100
            installment = installment_amount(request.amount, rate, request.installments)
        except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
            raise LenderResponseError("unexpected quote payload") from exc
        return Offer(
            lender=self.name,
            monthly_rate=rate,
            installments=request.installments,
            installment_amount=installment,
            total_amount=installment * request.installments,
        )

    async def _quote(self, request: SimulationRequest, refresh: bool = False) -> httpx.Response:
        token = await self._tokens.get()
        if refresh:
            self._tokens.invalidate(token)
            token = await self._tokens.get()
        return await self._send(
            "POST",
            "/v1/quotes",
            headers={"Authorization": f"Bearer {token}"},
            json={"amount": str(request.amount), "term_months": request.installments},
        )
