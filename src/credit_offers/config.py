from decimal import Decimal

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class LenderConfig(BaseModel):
    """Connection details for one lender. `kind` picks the adapter that speaks its API."""

    name: str
    kind: str
    base_url: str
    client_id: str = "demo"
    client_secret: str = "demo"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HUB_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://hub:hub@localhost:5432/hub"
    lenders: list[LenderConfig] = []

    # A lender that misses this deadline is reported as failed; the others still count.
    lender_timeout_seconds: float = 4.0
    max_attempts: int = 3
    backoff_base_seconds: float = 0.1

    breaker_failure_threshold: int = 5
    breaker_reset_seconds: float = 30.0

    max_amount: Decimal = Decimal("500000")
