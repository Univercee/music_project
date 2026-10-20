"""Access rules for accounts themselves."""

from __future__ import annotations

from typing import Any

from app.auth.permissions import MANAGE_ACCOUNTS
from app.core.authz import Subject, rule

ACCOUNT = "account"


@rule(ACCOUNT, "manage")
def _manage_accounts(subject: Subject, _: Any) -> bool:
    """Root, and the admins and developers it gave `accounts.manage`. What each of them
    may then do to which account is decided in auth/management.py."""
    return subject.can(MANAGE_ACCOUNTS)
