"""Application settings, read from environment variables with the APP_ prefix."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Self
from urllib.parse import urlsplit, urlunsplit

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET = "dev-only-change-me"
_DEV_SECOND_FACTOR_KEY = "dev-only-second-factor-key"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APP_", env_file=".env", extra="ignore")

    environment: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://easymusic:easymusic@localhost:5432/easymusic"
    # Per worker process. Total connections = replicas * workers * (pool_size + max_overflow).
    db_pool_size: int = 5
    db_max_overflow: int = 5

    secret_key: str = _DEV_SECRET
    # Seals the secrets of second factors (auth/second_factor.py). A key of its own, not
    # secret_key: that one may be replaced at any time, this one only by everybody
    # setting their factor up again.
    second_factor_key: str = _DEV_SECOND_FACTOR_KEY
    # Whether root, admins and developers must have a second factor before they may do
    # anything but set one up. Off on a developer's machine (docker-compose.yml).
    require_second_factor: bool = True
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 30
    cookie_secure: bool = False
    # Extra origins allowed to call cookie-authenticated endpoints. Same-origin always is.
    allowed_origins: list[str] = []

    # The root account, created when the installation has none (see app/bootstrap.py).
    # Changing these later does not touch an existing root.
    # The name of the product: in mails, in the API's title, and the name of the account
    # that authors the official course. The interface gets the same value at build time.
    # APP_NAME, not APP_APP_NAME.
    app_name: str = Field("EasyMusic", validation_alias=AliasChoices("APP_NAME", "app_name"))

    # Where failures of the application are reported (a DSN of GlitchTip or Sentry).
    # Empty: nowhere. See core/error_reporting.py for what a report carries.
    error_reporting_dsn: str = ""

    # Where what people report through the application is sent (core/notify.py): a bot
    # of @BotFather and the numeric id of a chat. Empty: the reports are only stored.
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    # Where Telegram cannot be reached from the server: an HTTP proxy that can,
    # http://user:password@host:port, or the tunnel to it (telegram-api-proxy;
    # docker-compose.telegram-tunnel.yml). Empty: straight to Telegram.
    telegram_proxy_url: str = ""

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
    # The domain of the installation when its parts have hosts of their own: with
    # "example.com", learning and the studio are at app.example.com, moderation and
    # the accounts at admin.example.com, what developers read at dev.example.com, and
    # example.com itself (which `public_url` must then be) has the front page and the
    # way in. Empty: everything at one address, which is how a developer's machine runs.
    base_domain: str = ""
    # Whether search engines may index this installation at all (app/seo/). Only the
    # production server says yes: a test stand, e2e and a developer's machine never.
    # The page "SEO" can close an installation that is open, not open a closed one.
    seo_indexing: bool = False
    # How long a process keeps the settings of the page "SEO" before reading them again.
    seo_settings_ttl_seconds: float = 30.0
    # How long a developer's way into the tools at dev. lasts before they ask again.
    dev_session_hours: int = 8
    email_verification_ttl_hours: int = 48
    # Least time between two confirmation mails to the same account.
    email_resend_seconds: int = 60
    # How often a process removes registrations whose link expired unopened. 0: never.
    registration_cleanup_minutes: int = 60
    # A guest (public lessons tried without an account) nobody has used for this long is
    # removed with what it did. Removed by the same task as expired registrations.
    guest_ttl_days: int = 30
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
            raise ValueError("APP_SECRET_KEY must be set in production")
        if self.environment == "production" and self.second_factor_key == _DEV_SECOND_FACTOR_KEY:
            raise ValueError("APP_SECOND_FACTOR_KEY must be set in production")
        return self

    @model_validator(mode="after")
    def _mail_goes_somewhere_in_production(self) -> Self:
        # Without a server the mail is only logged, and nobody can confirm an address.
        if self.environment == "production" and not self.smtp_host:
            raise ValueError(
                "APP_SMTP_HOST must be set in production: add docker-compose.mail.yml to "
                "COMPOSE_FILE, or name a server (for Google it is smtp.gmail.com)"
            )
        return self

    @model_validator(mode="after")
    def _the_public_url_is_at_the_base_domain(self) -> Self:
        if self.base_domain and urlsplit(self.public_url).hostname != self.base_domain:
            raise ValueError(
                "APP_PUBLIC_URL must be at APP_BASE_DOMAIN: the front page and the way in "
                "are at the domain itself"
            )
        return self

    @property
    def cookie_domain(self) -> str | None:
        """The domain the session cookie is for: every host of the installation, so one
        sign-in serves them all. None: only the host that set it."""
        return self.base_domain or None

    def host_url(self, part: str) -> str:
        """Where a part of the installation is: `app`, `admin` or `dev`. With no hosts
        of their own, they are all where everything is."""
        if not self.base_domain:
            return self.public_url.rstrip("/")
        url = urlsplit(self.public_url)
        port = f":{url.port}" if url.port else ""
        return urlunsplit((url.scheme, f"{part}.{self.base_domain}{port}", "", "", ""))


@lru_cache
def get_settings() -> Settings:
    return Settings()
