"""Who may do what: one place where every access decision is made.

A decision takes three things: the *subject* (who is asking: their roles and the
permissions granted to them), the *action*, and the attributes of the *resource*
it is about. Each module registers the rules for its own resources; nothing
outside a rule compares roles or owners by hand. Adding a kind of resource, an
action or a permission is therefore one more registration, not a hunt through
the routers.

An account has exactly one role, and each role is a job of its own with an
interface of its own: a student learns, a teacher writes courses and has
students, an admin moderates, a developer watches the installation run, root manages
the accounts. A role does not include
the ones "below" it: an admin is not a teacher. Permissions are
attributes granted one by one to the roles they are made for (auth/permissions.py:
moderation to admins, the database to developers, the accounts to either); the root
account holds every one of them without having to be given any.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.core.errors import ForbiddenError, NotFoundError

ROLE_STUDENT = "student"
ROLE_TEACHER = "teacher"
ROLE_ADMIN = "admin"
# Reads what the installation says about itself (metrics, logs, the documentation)
# and nothing of the product.
ROLE_DEVELOPER = "developer"
ROLE_ROOT = "root"
# Somebody trying public lessons without an account. The row exists only to own what
# they did (attempts, progress), so that it can move into an account at sign-in; it has
# no address, no password and no interface of its own (see auth/guests.py).
ROLE_GUEST = "guest"
ROLES: tuple[str, ...] = (
    ROLE_STUDENT,
    ROLE_TEACHER,
    ROLE_ADMIN,
    ROLE_DEVELOPER,
    ROLE_ROOT,
    ROLE_GUEST,
)
# Not a role anybody has: who a request is from when it carries no session at all.
ROLE_VISITOR = "visitor"


@dataclass(frozen=True)
class Subject:
    """The account a request acts as, reduced to what access decisions need."""

    id: uuid.UUID
    role: str = ROLE_STUDENT
    permissions: frozenset[str] = field(default_factory=frozenset)

    def has_role(self, role: str) -> bool:
        """Whether this is the account's role. No role stands in for another."""
        return self.role == role

    @property
    def is_root(self) -> bool:
        return self.role == ROLE_ROOT

    def can(self, permission: str) -> bool:
        """Whether the account holds the attribute. Root holds all of them; the others
        only those granted and made for their role (see `User.permission_set`)."""
        return self.is_root or permission in self.permissions


# A request without a session. Its id is nobody's, so no rule that compares owners
# ever matches it, and it holds no permission: it sees what everybody may see.
ANONYMOUS = Subject(id=uuid.UUID(int=0), role=ROLE_VISITOR)


Rule = Callable[[Subject, Any], bool]

_rules: dict[tuple[str, str], Rule] = {}


def rule(resource: str, action: str) -> Callable[[Rule], Rule]:
    """Register the rule that decides `action` on resources of kind `resource`."""

    def register(decide: Rule) -> Rule:
        key = (resource, action)
        if key in _rules:
            raise RuntimeError(f"a rule for {action!r} on {resource!r} is already registered")
        _rules[key] = decide
        return decide

    return register


def allowed(subject: Subject, action: str, resource: str, attributes: Any = None) -> bool:
    """Whether the subject may do this. An action nobody registered is never allowed."""
    decide = _rules.get((resource, action))
    return decide is not None and decide(subject, attributes)


def authorize(
    subject: Subject,
    action: str,
    resource: str,
    attributes: Any = None,
    *,
    hidden: bool = False,
    code: str = "forbidden",
    message: str = "you may not do this",
) -> None:
    """Raise unless allowed. With `hidden`, a refusal looks like the resource does
    not exist, so that probing cannot tell a private resource from a missing one."""
    if allowed(subject, action, resource, attributes):
        return
    if hidden:
        raise NotFoundError("not found", code=code if code != "forbidden" else "not_found")
    raise ForbiddenError(message, code=code)
