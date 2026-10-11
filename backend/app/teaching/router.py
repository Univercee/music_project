"""Teaching API: invitations, students and teachers, access to private content."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.auth.deps import CurrentUser, SubjectDep, require_role
from app.core.authz import ROLE_TEACHER
from app.teaching.schemas import (
    GrantsIn,
    GrantsOut,
    InviteIn,
    InviteOut,
    InvitePreviewOut,
    ResourceKind,
    StudentOut,
    TeacherOut,
)
from app.teaching.service import TeachingDep

# What a teacher does. Every endpoint here needs the teacher role.
teacher_router = APIRouter(
    prefix="/teaching", tags=["teaching"], dependencies=[Depends(require_role(ROLE_TEACHER))]
)
# What anyone signed in does: accept an invitation, see and leave their teachers.
router = APIRouter(tags=["teaching"])

Code = Annotated[str, Path(min_length=4, max_length=32, pattern=r"^[A-Za-z0-9]+$")]


@teacher_router.post("/invites", response_model=InviteOut, status_code=status.HTTP_201_CREATED)
async def create_invite(data: InviteIn, user: CurrentUser, service: TeachingDep) -> InviteOut:
    """Make an invitation. Anyone who opens its link while signed in becomes a student."""
    return await service.create_invite(user.id, data.expires_in_days)


@teacher_router.get("/invites", response_model=list[InviteOut])
async def list_invites(user: CurrentUser, service: TeachingDep) -> list[InviteOut]:
    return await service.invites(user.id)


@teacher_router.delete("/invites/{code}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invite(code: Code, user: CurrentUser, service: TeachingDep) -> None:
    """Stop a code from working. Students who already joined through it stay."""
    await service.revoke_invite(user.id, code)


@teacher_router.get("/students", response_model=list[StudentOut])
async def list_students(user: CurrentUser, service: TeachingDep) -> list[StudentOut]:
    return await service.students(user.id)


@teacher_router.delete("/students/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_student(student_id: uuid.UUID, user: CurrentUser, service: TeachingDep) -> None:
    """End the link. Access the student was given to this teacher's content ends with it."""
    await service.end_link(user.id, student_id)


@teacher_router.get("/grants/{kind}/{resource_id}", response_model=GrantsOut)
async def get_grants(
    kind: ResourceKind, resource_id: str, subject: SubjectDep, service: TeachingDep
) -> GrantsOut:
    """Which students may see a private course or standalone lesson of the asker."""
    return await service.grants(subject, kind, resource_id)


@teacher_router.put("/grants/{kind}/{resource_id}", response_model=GrantsOut)
async def set_grants(
    kind: ResourceKind,
    resource_id: str,
    data: GrantsIn,
    subject: SubjectDep,
    service: TeachingDep,
) -> GrantsOut:
    """Replace the set of students with access. Only the author's own students qualify."""
    return await service.set_grants(subject, kind, resource_id, data.student_ids)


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
