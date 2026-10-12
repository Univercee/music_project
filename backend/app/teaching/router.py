"""Teaching API: invitations, students and teachers, access to private content."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.auth.deps import CurrentUser, SubjectDep, require_role
from app.content.address import (
    NO_COURSE,
    AuthorPart,
    SlugPart,
    course_address,
    standalone_address,
)
from app.content.catalog_store import COURSE, LESSON
from app.core.authz import ROLE_STUDENT, ROLE_TEACHER
from app.teaching.schemas import (
    GrantsIn,
    GrantsOut,
    InviteOut,
    InvitePreviewOut,
    StudentOut,
    TeacherOut,
)
from app.teaching.service import TeachingDep

# What a teacher does. Every endpoint here needs the teacher role.
teacher_router = APIRouter(
    prefix="/teaching", tags=["teaching"], dependencies=[Depends(require_role(ROLE_TEACHER))]
)
# What a student does: accept an invitation, see and leave their teachers. A teacher is
# nobody's student, and neither is an admin: the roles do not overlap.
router = APIRouter(tags=["teaching"], dependencies=[Depends(require_role(ROLE_STUDENT))])

Code = Annotated[str, Path(min_length=4, max_length=32, pattern=r"^[A-Za-z0-9]+$")]


@teacher_router.post("/invites", response_model=InviteOut, status_code=status.HTTP_201_CREATED)
async def create_invite(user: CurrentUser, service: TeachingDep) -> InviteOut:
    """Make an invitation for one student: the first to accept it becomes the
    teacher's student and the link stops working. It works for a week."""
    return await service.create_invite(user.id)


@teacher_router.get("/invites", response_model=list[InviteOut])
async def list_invites(user: CurrentUser, service: TeachingDep) -> list[InviteOut]:
    return await service.invites(user.id)


@teacher_router.delete("/invites/{code}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invite(code: Code, user: CurrentUser, service: TeachingDep) -> None:
    """Stop a code that nobody has used yet from working."""
    await service.revoke_invite(user.id, code)


@teacher_router.get("/students", response_model=list[StudentOut])
async def list_students(user: CurrentUser, service: TeachingDep) -> list[StudentOut]:
    return await service.students(user.id)


@teacher_router.delete("/students/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_student(student_id: uuid.UUID, user: CurrentUser, service: TeachingDep) -> None:
    """End the link. Access the student was given to this teacher's content ends with it."""
    await service.end_link(user.id, student_id)


# What is shared is a course, or a lesson that stands alone. A lesson of a course has
# no access of its own, so the only lesson address here is the one with no course.


@teacher_router.get(f"/grants/{{author}}/{NO_COURSE}/{{lesson}}", response_model=GrantsOut)
async def get_lesson_grants(
    author: AuthorPart, lesson: SlugPart, subject: SubjectDep, service: TeachingDep
) -> GrantsOut:
    """Which students may see a private standalone lesson of the asker."""
    return await service.grants(subject, LESSON, standalone_address(author, lesson))


@teacher_router.put(f"/grants/{{author}}/{NO_COURSE}/{{lesson}}", response_model=GrantsOut)
async def set_lesson_grants(
    author: AuthorPart,
    lesson: SlugPart,
    data: GrantsIn,
    subject: SubjectDep,
    service: TeachingDep,
) -> GrantsOut:
    """Replace the set of students with access. Only the author's own students qualify."""
    return await service.set_grants(
        subject, LESSON, standalone_address(author, lesson), data.student_ids
    )


@teacher_router.get("/grants/{author}/{course}", response_model=GrantsOut)
async def get_course_grants(
    author: AuthorPart, course: SlugPart, subject: SubjectDep, service: TeachingDep
) -> GrantsOut:
    """Which students may see a private course of the asker."""
    return await service.grants(subject, COURSE, course_address(author, course))


@teacher_router.put("/grants/{author}/{course}", response_model=GrantsOut)
async def set_course_grants(
    author: AuthorPart,
    course: SlugPart,
    data: GrantsIn,
    subject: SubjectDep,
    service: TeachingDep,
) -> GrantsOut:
    """Replace the set of students with access. Only the author's own students qualify."""
    return await service.set_grants(
        subject, COURSE, course_address(author, course), data.student_ids
    )


@router.get("/invites/{code}", response_model=InvitePreviewOut)
async def preview_invite(code: Code, user: CurrentUser, service: TeachingDep) -> InvitePreviewOut:
    """Whose invitation this is, before accepting it."""
    return await service.preview(user.id, code)


@router.post("/invites/{code}/accept", response_model=TeacherOut)
async def accept_invite(code: Code, user: CurrentUser, service: TeachingDep) -> TeacherOut:
    """Become the student of the teacher who made the invitation."""
    return await service.accept(user.id, code)


@router.get("/me/teachers", response_model=list[TeacherOut])
async def list_my_teachers(user: CurrentUser, service: TeachingDep) -> list[TeacherOut]:
    return await service.teachers(user.id)


@router.delete("/me/teachers/{teacher_id}", status_code=status.HTTP_204_NO_CONTENT)
async def leave_teacher(teacher_id: uuid.UUID, user: CurrentUser, service: TeachingDep) -> None:
    """Stop being a teacher's student. Private content they shared is no longer available."""
    await service.end_link(teacher_id, user.id)
