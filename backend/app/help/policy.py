"""Who reads and who edits the documentation.

Articles are written for an audience. A student reads those for students; a
teacher reads both, since a teacher also learns. Editing is an attribute of
admins, `help.edit`, which root holds without being given; an editor reads
everything, whatever their other roles.
"""

from __future__ import annotations

from typing import Any

from app.auth.permissions import EDIT_HELP
from app.core.authz import ROLE_TEACHER, Subject, rule
from app.help.models import AUDIENCES, STUDENT

HELP = "help"


def audiences_of(subject: Subject) -> tuple[str, ...]:
    """The audiences whose articles this account is shown."""
    if subject.has_role(ROLE_TEACHER) or subject.can(EDIT_HELP):
        return AUDIENCES
    return (STUDENT,)


@rule(HELP, "view")
def _view(subject: Subject, audience: Any) -> bool:
    return audience in audiences_of(subject)


@rule(HELP, "edit")
def _edit(subject: Subject, _: Any) -> bool:
    return subject.can(EDIT_HELP)
