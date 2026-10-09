"""Application settings, read from environment variables with the FML_ prefix."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Self

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET = "dev-only-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FML_", env_file=".env", extra="ignore")

    environment: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://fml:fml@localhost:5432/fml"
    # Per worker process. Total connections = replicas * workers * (pool_size + max_overflow).
    db_pool_size: int = 5
    db_max_overflow: int = 5

    secret_key: str = _DEV_SECRET
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 30
    cookie_secure: bool = False
    # Extra origins allowed to call cookie-authenticated endpoints. Same-origin always is.
    allowed_origins: list[str] = []

    # The seed: imported into the database when it holds no content yet.
    content_dir: Path = Path(__file__).resolve().parents[3] / "content"
    # How long a process may serve its loaded content before checking the database
    # for a newer revision. An edit reaches every replica within this time.
    content_refresh_seconds: float = 2.0

    @model_validator(mode="after")
    def _no_dev_secret_in_production(self) -> Self:
        if self.environment == "production" and self.secret_key == _DEV_SECRET:
            raise ValueError("FML_SECRET_KEY must be set in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
