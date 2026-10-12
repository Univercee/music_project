"""Moderation API.

Reading and opening cases needs the admin role. Deciding one, and lifting a
block, needs the permission for that kind of target; the service checks it
against the account as it is at that moment.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.auth.deps import SubjectDep
from app.moderation.schemas import (
    CaseIn,
    CaseOut,
    CasePageOut,
    CaseStatus,
    DecisionIn,
    LiftIn,
    ModeratedUserPageOut,
    TargetKind,
)
from app.moderation.service import ModerationDep

router = APIRouter(prefix="/moderation", tags=["moderation"])


@router.post("/cases", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
async def open_case(data: CaseIn, subject: SubjectDep, service: ModerationDep) -> CaseOut:
    """Hand a user, a course or a lesson over for a decision. Any admin may.

    If a case about it is open already, that case is returned instead of a second one.
    """
    return await service.submit(subject, data)


@router.get("/cases", response_model=CasePageOut)
async def list_cases(
    subject: SubjectDep,
    service: ModerationDep,
    status: Annotated[CaseStatus | None, Query()] = None,
    kind: Annotated[TargetKind | None, Query()] = None,
    cursor: Annotated[int, Query(ge=0, le=100_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> CasePageOut:
    """Cases, newest first. `canDecide` says whether the asker may decide each one."""
    return await service.cases(subject, status=status, kind=kind, offset=cursor, limit=limit)


@router.get("/cases/{case_id}", response_model=CaseOut)
async def get_case(case_id: uuid.UUID, subject: SubjectDep, service: ModerationDep) -> CaseOut:
    return await service.case(subject, case_id)


@router.post("/cases/{case_id}/decision", response_model=CaseOut)
async def decide_case(
    case_id: uuid.UUID, data: DecisionIn, subject: SubjectDep, service: ModerationDep
) -> CaseOut:
    """Block what the case is about, or dismiss the case. Needs the permission for
    its kind: `moderation.users.decide` or `moderation.content.decide`."""
    return await service.decide(subject, case_id, data)


@router.post("/blocks/{kind}/{target_id:path}/lift", response_model=CaseOut)
async def lift_block(
    kind: TargetKind, target_id: str, data: LiftIn, subject: SubjectDep, service: ModerationDep
) -> CaseOut:
    """Take a block back. Needs the same permission as deciding to block."""
    return await service.lift(subject, kind, target_id, data.note)


@router.get("/users", response_model=ModeratedUserPageOut)
async def list_reportable_users(
    subject: SubjectDep,
    service: ModerationDep,
    q: Annotated[str | None, Query(max_length=100, description="Part of a name or e-mail")] = None,
    cursor: Annotated[str | None, Query(max_length=320)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> ModeratedUserPageOut:
    """Accounts an admin can report, with whether each is blocked or under review."""
    return await service.users(subject, query=q, cursor=cursor, limit=limit)
