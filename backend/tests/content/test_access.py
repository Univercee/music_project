"""Who may see and who may edit a course or a standalone lesson: every combination."""

from __future__ import annotations

import itertools
import uuid

import pytest

from app.auth.permissions import EDIT_HELP, MODERATE_CONTENT, MODERATE_USERS
from app.content.access import Root, can_edit, can_view, require_edit, require_view, walks_freely
from app.content.catalog_store import (
    BLOCKED,
    COURSE,
    LESSON,
    MODERATION_STATES,
    OK,
    PRIVATE,
    PUBLIC,
    UNDER_REVIEW,
    VISIBILITIES,
)
from app.core.authz import ROLE_ADMIN, ROLE_ROOT, ROLE_STUDENT, ROLE_TEACHER, Subject, highest_role
from app.core.errors import ForbiddenError, NotFoundError

OWNER = uuid.uuid4()


def subject(
    *roles: str, permissions: tuple[str, ...] = (), key: uuid.UUID | None = None
) -> Subject:
    # Written as the sets accounts used to hold: what is left of each is its highest role.
    return Subject(
        id=key or uuid.uuid4(), role=highest_role(roles), permissions=frozenset(permissions)
    )


def root(
    *,
    kind: str = COURSE,
    visibility: str = PUBLIC,
    archived: bool = False,
    moderation_state: str = OK,
    granted: bool = False,
) -> Root:
    return Root(kind, "thing", OWNER, visibility, archived, moderation_state, 1, granted)


AUTHOR = subject(ROLE_STUDENT, ROLE_TEACHER, key=OWNER)
STUDENT = subject(ROLE_STUDENT)
OTHER_TEACHER = subject(ROLE_STUDENT, ROLE_TEACHER)
ADMIN = subject(ROLE_STUDENT, ROLE_ADMIN)
USER_MODERATOR = subject(ROLE_ADMIN, permissions=(MODERATE_USERS, EDIT_HELP))
CONTENT_MODERATOR = subject(ROLE_ADMIN, permissions=(MODERATE_CONTENT,))
ROOT = subject(ROLE_ADMIN, ROLE_ROOT)

OUTSIDERS = {
    "student": STUDENT,
    "another teacher": OTHER_TEACHER,
    "admin without permissions": ADMIN,
    "admin deciding user cases": USER_MODERATOR,
    "admin deciding content cases": CONTENT_MODERATOR,
    "root": ROOT,
}
EVERY_STATE = list(
    itertools.product(
        [COURSE, LESSON], VISIBILITIES, [False, True], MODERATION_STATES, [False, True]
    )
)


@pytest.mark.parametrize(("kind", "visibility", "archived", "state", "granted"), EVERY_STATE)
def test_the_author_always_sees_and_edits_their_own(
    kind: str, visibility: str, archived: bool, state: str, granted: bool
) -> None:
    thing = root(
        kind=kind, visibility=visibility, archived=archived, moderation_state=state, granted=granted
    )
    assert can_view(AUTHOR, thing) and can_edit(AUTHOR, thing) and walks_freely(AUTHOR, thing)


@pytest.mark.parametrize(("kind", "visibility", "archived", "state", "granted"), EVERY_STATE)
@pytest.mark.parametrize("who", OUTSIDERS)
def test_nobody_else_ever_edits(
    who: str, kind: str, visibility: str, archived: bool, state: str, granted: bool
) -> None:
    thing = root(
        kind=kind, visibility=visibility, archived=archived, moderation_state=state, granted=granted
    )
    # Not an admin, not a moderator, not root: only the author changes their work.
    assert not can_edit(OUTSIDERS[who], thing)
    assert not walks_freely(OUTSIDERS[who], thing)


@pytest.mark.parametrize(("kind", "visibility", "archived", "state", "granted"), EVERY_STATE)
@pytest.mark.parametrize("who", OUTSIDERS)
def test_who_else_sees_what(
    who: str, kind: str, visibility: str, archived: bool, state: str, granted: bool
) -> None:
    viewer = OUTSIDERS[who]
    thing = root(
        kind=kind, visibility=visibility, archived=archived, moderation_state=state, granted=granted
    )
    # Open for a case: whoever may decide content cases can read it, whatever else is true.
    # That includes root, who holds every permission.
    reviewing = state == UNDER_REVIEW and viewer in (CONTENT_MODERATOR, ROOT)
    published = not archived and state != BLOCKED and (visibility == PUBLIC or granted)
    assert can_view(viewer, thing) is (reviewing or published)


def test_private_work_is_read_by_a_moderator_only_while_a_case_is_open() -> None:
    private = root(visibility=PRIVATE)
    assert not can_view(CONTENT_MODERATOR, private)
    assert can_view(CONTENT_MODERATOR, root(visibility=PRIVATE, moderation_state=UNDER_REVIEW))
    # Once decided, the case is closed and so is the view.
    assert not can_view(CONTENT_MODERATOR, root(visibility=PRIVATE, moderation_state=BLOCKED))
    # Deciding cases about users is another permission.
    assert not can_view(USER_MODERATOR, root(visibility=PRIVATE, moderation_state=UNDER_REVIEW))
    assert not can_view(ADMIN, root(visibility=PRIVATE, moderation_state=UNDER_REVIEW))


def test_blocked_or_archived_content_is_gone_for_those_it_was_shared_with() -> None:
    assert can_view(STUDENT, root(visibility=PRIVATE, granted=True))
    assert not can_view(STUDENT, root(visibility=PRIVATE, granted=True, moderation_state=BLOCKED))
    assert not can_view(STUDENT, root(visibility=PRIVATE, granted=True, archived=True))
    # Under review it stays available: nothing has been decided yet.
    assert can_view(STUDENT, root(moderation_state=UNDER_REVIEW))


def test_an_author_who_is_no_longer_a_teacher_keeps_the_view_but_not_the_editor() -> None:
    former = subject(ROLE_STUDENT, key=OWNER)
    assert can_view(former, root(visibility=PRIVATE))
    assert not can_edit(former, root())


@pytest.mark.parametrize("kind", [COURSE, LESSON])
def test_what_one_may_not_see_does_not_exist(kind: str) -> None:
    with pytest.raises(NotFoundError) as refused:
        require_view(STUDENT, root(kind=kind, visibility=PRIVATE))
    # The same answer an unknown id gets: probing tells nothing.
    assert refused.value.code == f"{kind}_not_found"
    with pytest.raises(NotFoundError):
        require_edit(STUDENT, root(kind=kind, visibility=PRIVATE))


def test_what_one_may_see_but_not_edit_is_refused_as_such() -> None:
    require_view(STUDENT, root())
    with pytest.raises(ForbiddenError) as refused:
        require_edit(ROOT, root())
    assert refused.value.code == "author_required"
    require_edit(AUTHOR, root(visibility=PRIVATE, moderation_state=BLOCKED))
