"""Who may do what in moderation.

Handing something over is open to every admin. Deciding is an attribute: an admin
decides cases about users only with `moderation.users.decide`, and cases about
content only with `moderation.content.decide`. Root holds both without being given.
"""

from __future__ import annotations

from typing import Any

from app.auth.permissions import MODERATE_CONTENT, MODERATE_USERS
from app.core.authz import ROLE_ADMIN, Subject, rule
from app.moderation.models import USER

MODERATION = "moderation"


def permission_for(target_kind: str) -> str:
    """The attribute that deciding a case about this kind of target takes."""
    return MODERATE_USERS if target_kind == USER else MODERATE_CONTENT


@rule(MODERATION, "submit")
def _submit(subject: Subject, _: Any) -> bool:
    return subject.has_role(ROLE_ADMIN) or subject.is_root


@rule(MODERATION, "read")
def _read(subject: Subject, _: Any) -> bool:
    return subject.has_role(ROLE_ADMIN) or subject.is_root


@rule(MODERATION, "decide")
def _decide(subject: Subject, target_kind: str) -> bool:
    return subject.can(permission_for(target_kind))
