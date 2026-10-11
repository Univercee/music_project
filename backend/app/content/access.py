"""Who may see and who may change a course or a lesson.

Access is decided for the *root*: the course, or the lesson when it stands alone.
A lesson inside a course has no access of its own: it is as visible as its course.

- Its author sees it always and is the only one who may edit it. Not an admin,
  not root: their tool is moderation, not the editor.
- Everyone else sees it if it is public, or private and shared with them, and
  in either case neither archived by the author nor blocked by a moderator.
- An admin who may decide content cases can read it while a case about it is
  open, private or not; that is the only way anyone else gets to see private work.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from app.auth.permissions import MODERATE_CONTENT
from app.content.catalog_store import BLOCKED, PUBLIC, UNDER_REVIEW
from app.core.authz import ROLE_TEACHER, Subject, allowed, authorize, rule

CONTENT = "content"


@dataclass(frozen=True, slots=True)
class Root:
    """A course or a standalone lesson, reduced to what access decisions need."""

    kind: str  # catalog_store.COURSE or catalog_store.LESSON
    id: str
    owner_id: uuid.UUID
    visibility: str
    archived: bool
    moderation_state: str
    version: int
    # Whether the author gave the asking account access to it.
    granted: bool = False


@rule(CONTENT, "view")
def _view(subject: Subject, root: Root) -> bool:
    if subject.id == root.owner_id:
        return True
    if root.moderation_state == UNDER_REVIEW and subject.can(MODERATE_CONTENT):
        return True
    if root.archived or root.moderation_state == BLOCKED:
        return False
    return root.visibility == PUBLIC or root.granted


@rule(CONTENT, "edit")
def _edit(subject: Subject, root: Root) -> bool:
    return subject.id == root.owner_id and subject.has_role(ROLE_TEACHER)


@rule(CONTENT, "walk-freely")
def _walk_freely(subject: Subject, root: Root) -> bool:
    """The author is not held to the order in which a course opens to learners,
    and sees what is hidden from them."""
    return subject.id == root.owner_id


def can_view(subject: Subject, root: Root) -> bool:
    return allowed(subject, "view", CONTENT, root)


def can_edit(subject: Subject, root: Root) -> bool:
    return allowed(subject, "edit", CONTENT, root)


def walks_freely(subject: Subject, root: Root) -> bool:
    return allowed(subject, "walk-freely", CONTENT, root)


def require_view(subject: Subject, root: Root) -> None:
    """Raise unless the subject may see it. What they may not see does not exist
    for them: the answer is the same as for an id that names nothing."""
    authorize(subject, "view", CONTENT, root, hidden=True, code=f"{root.kind}_not_found")


def require_edit(subject: Subject, root: Root) -> None:
    require_view(subject, root)
    authorize(
        subject,
        "edit",
        CONTENT,
        root,
        code="author_required",
        message="only the author may edit this",
    )
