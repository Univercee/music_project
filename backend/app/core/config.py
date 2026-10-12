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

    # The root account, created when the installation has none (see app/bootstrap.py).
    # Changing these later does not touch an existing root.
    # The name of the product: in mails, in the API's title, and the name of the account
    # that authors the official course. The interface gets the same value at build time.
    app_name: str = "ProjectMusic"

    # Where failures of the application are reported (a DSN of GlitchTip or Sentry).
    # Empty: nowhere. See core/error_reporting.py for what a report carries.
    error_reporting_dsn: str = ""

    root_email: str = ""
    root_password: str = ""
    # The account that authors the official course. Optional: without it the course
    # stays as seeded and nobody can edit it.
    official_email: str = ""
    official_password: str = ""

    # Outgoing mail. Without a host, messages are written to the log instead of sent.
    # Google: smtp.gmail.com, port 587, the account as username, an app password.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = True
    smtp_timeout_seconds: float = 15.0
    # Sender address; defaults to the SMTP username.
    mail_from: str = ""
    # Where people reach the application: the base of the links sent by mail.
    public_url: str = "http://localhost:8080"
    email_verification_ttl_hours: int = 48
    # Least time between two confirmation mails to the same account.
    email_resend_seconds: int = 60
    # How often a process removes registrations whose link expired unopened. 0: never.
    registration_cleanup_minutes: int = 60
    # How long a teacher's invitation works, if nobody uses it before.
    invite_ttl_days: int = 7

    # The seed: imported into the database when it holds no content yet.
    content_dir: Path = Path(__file__).resolve().parents[3] / "content"
    # How long a process may use its loaded glossaries before checking the database
    # for a newer revision. Courses and lessons are checked on every request.
    content_refresh_seconds: float = 2.0
    # How many loaded courses and standalone lessons a process keeps.
    content_cache_size: int = 64
    # What one author may own. Lessons are counted across courses and standalone ones.
    authoring_max_courses: int = 50
    authoring_max_lessons: int = 1000
    # Saves are checked by running every generator and grader of the draft, which is
    # CPU work. This many checks run at once per process; the rest wait their turn.
    authoring_validation_concurrency: int = 2

    @model_validator(mode="after")
    def _no_dev_secret_in_production(self) -> Self:
        if self.environment == "production" and self.secret_key == _DEV_SECRET:
            raise ValueError("FML_SECRET_KEY must be set in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
