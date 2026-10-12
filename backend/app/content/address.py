"""Addresses of content: `{author}/{course}/{lesson}`.

A course is `anna/solfeggio`, a lesson of it `anna/solfeggio/intervals`, a topic of
it `anna/solfeggio/reading-music`. A lesson that stands alone has `-` where the
course would be: `anna/-/intervals`. The first part is the handle of the author,
the others are slugs made from titles when the thing is created; none of them
changes afterwards.

The address is also the id: of the row, in attempts and progress, in the API and
in the pages of the application. Inside a course its documents name topics and
lessons by the last part alone, exactly as the files of the `content/` directory
do; `local` and `within` convert between the two.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Path

from app.core.schema import SLUG_PATTERN

# Where a course would be, in the address of a lesson that has none.
NO_COURSE = "-"
# Longest id: a handle (32), a course (64), a lesson or topic (64), two separators.
ID_LENGTH = 200

# Parts of an address as they arrive in the path of a request.
AuthorPart = Annotated[
    str, Path(pattern=SLUG_PATTERN, max_length=32, description="The author's handle")
]
SlugPart = Annotated[str, Path(pattern=SLUG_PATTERN, max_length=64)]
CourseOrNone = Annotated[
    str,
    Path(
        pattern=rf"{SLUG_PATTERN}|^-$",
        max_length=64,
        description="The course, or `-` for a lesson that stands alone",
    ),
]


def course_address(handle: str, course: str) -> str:
    return f"{handle}/{course}"


def within(course_id: str, slug: str) -> str:
    """The address of a topic or a lesson of a course."""
    return f"{course_id}/{slug}"


def standalone_address(handle: str, lesson: str) -> str:
    return f"{handle}/{NO_COURSE}/{lesson}"


def lesson_address(handle: str, course: str, lesson: str) -> str:
    """A lesson as a request names it: `course` is `-` for one that stands alone."""
    return f"{handle}/{course}/{lesson}"


def local(address: str) -> str:
    """What a course's own documents call a topic or a lesson: the last part."""
    return address.rpartition("/")[2]


def handle_of(address: str) -> str:
    return address.partition("/")[0]
