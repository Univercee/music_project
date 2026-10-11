"""Access rules for accounts themselves."""

from __future__ import annotations

from typing import Any

from app.core.authz import Subject, rule

ACCOUNT = "account"


@rule(ACCOUNT, "manage")
def _manage_accounts(subject: Subject, _: Any) -> bool:
    """Roles and admin permissions of other accounts are for root alone to change."""
    return subject.is_root
