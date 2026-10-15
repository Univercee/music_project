"""Which routes a guest's session gets through, decided for each one.

A guest (public lessons tried without an account, app/auth/guests.py) is a row of
`users` with a session like anybody's, so a route that only asks for `CurrentUser`
lets it through. That is right for a few routes and wrong for the rest; this test
makes the choice explicit. A new route that takes a session fails here until it is
either kept from guests (`AccountUser`, a role, a permission) or listed below.
See docs/access-control.md, "Новый эндпоинт".
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from fastapi import routing

from app.auth.access_router import _require_manager
from app.auth.deps import get_account, get_current_user
from app.core.config import Settings
from app.main import create_app

# What a guest is for: doing something in a public lesson, and its own settings.
FOR_GUESTS = {
    ("POST", "/api/v1/attempts"),
    ("GET", "/api/v1/attempts/{attempt_id}"),
    ("POST", "/api/v1/attempts/{attempt_id}/answers"),
    ("POST", "/api/v1/attempts/{attempt_id}/finish"),
    ("PUT", "/api/v1/progress/{author}/{course}/{lesson}/position"),
    ("GET", "/api/v1/users/me"),
    ("PATCH", "/api/v1/users/me"),
}

# Routes that check a role or a permission themselves, in the service: no guest holds one.
CHECKED_INSIDE = {
    ("POST", "/api/v1/auth/dev-session"),
    ("PUT", "/api/v1/help/order"),
    ("DELETE", "/api/v1/help/{slug}"),
    ("PUT", "/api/v1/help/{slug}/{locale}"),
    ("DELETE", "/api/v1/help/{slug}/{locale}"),
    ("POST", "/api/v1/moderation/cases"),
    ("GET", "/api/v1/moderation/cases"),
    ("GET", "/api/v1/moderation/cases/{case_id}"),
    ("POST", "/api/v1/moderation/cases/{case_id}/decision"),
    ("POST", "/api/v1/moderation/blocks/{kind}/{target_id:path}/lift"),
    ("GET", "/api/v1/moderation/users"),
}


def _refuses_guests(call: Any) -> bool:
    """A dependency that no guest gets through."""
    name = getattr(call, "__qualname__", "")
    return call in (get_account, _require_manager) or name.startswith(
        ("require_role.", "require_permission.")
    )


def _calls(dependant: Any) -> Iterator[Any]:
    for dependency in dependant.dependencies:
        yield dependency.call
        yield from _calls(dependency)


def guest_routes() -> set[tuple[str, str]]:
    app = create_app(
        Settings(secret_key="x" * 40, root_email="root@example.com", root_password="x" * 12)
    )
    found: set[tuple[str, str]] = set()
    for route in routing.iter_route_contexts(app.routes):
        dependant = getattr(route, "dependant", None)
        if dependant is None:
            continue
        calls = list(_calls(dependant))
        if get_current_user in calls and not any(_refuses_guests(call) for call in calls):
            found |= {(method, str(route.path)) for method in route.methods or ()}
    return found


def test_every_route_a_guest_gets_through_is_meant_for_it() -> None:
    found = guest_routes()
    expected = FOR_GUESTS | CHECKED_INSIDE
    assert found - expected == set(), (
        "a guest's session gets through these: keep it out (AccountUser, a role, a "
        "permission) or list them in tests/test_guest_routes.py"
    )
    assert expected - found == set(), "listed here, but no longer open to a guest"


def test_the_lists_do_not_overlap() -> None:
    assert not FOR_GUESTS & CHECKED_INSIDE
