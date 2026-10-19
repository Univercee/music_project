"""Settings that production cannot start without."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

SECRET = "a-secret-key-of-production-that-is-long-enough"


def test_production_will_not_start_without_a_mail_server() -> None:
    with pytest.raises(ValidationError, match="FML_SMTP_HOST must be set in production"):
        Settings(environment="production", secret_key=SECRET, smtp_host="")


def test_production_starts_with_one() -> None:
    settings = Settings(environment="production", secret_key=SECRET, smtp_host="mail")
    assert settings.smtp_host == "mail"


def test_development_may_only_log_the_mail() -> None:
    assert Settings(environment="development", smtp_host="").smtp_host == ""
