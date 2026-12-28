import httpx

from ..config import LenderConfig
from .api_key import ApiKeyLender
from .base import Lender
from .oauth_json import OAuthJsonLender

ADAPTERS: dict[str, type[Lender]] = {
    "oauth_json": OAuthJsonLender,
    "api_key": ApiKeyLender,
}


def build_lender(config: LenderConfig, http: httpx.AsyncClient) -> Lender:
    try:
        adapter = ADAPTERS[config.kind]
    except KeyError:
        known = ", ".join(sorted(ADAPTERS))
        raise ValueError(f"unknown lender kind {config.kind!r} (known: {known})") from None
    return adapter(config, http)
