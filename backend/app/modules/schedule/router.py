import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.permissions import Principal, require_permission
from app.modules.schedule import service
from app.modules.schedule.schemas import Clash, ClashCheck, Timetable

schedule_router = APIRouter(prefix="/schedule", tags=["schedule"])


@schedule_router.get("", response_model=Timetable)
async def get_timetable(
    branch_id: uuid.UUID | None = Query(None),
    teacher_id: uuid.UUID | None = Query(None),
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> Timetable:
    """Weekly timetable of planned and active groups in scope, with clashes among them."""
    return await service.timetable(session, principal, branch_id, teacher_id)


@schedule_router.post("/check", response_model=list[Clash])
async def check_clashes(
    data: ClashCheck,
    principal: Principal = Depends(require_permission("group.manage")),
    session: AsyncSession = Depends(get_session),
) -> list[Clash]:
    """Warn before saving a group: teacher or room clashes with other open groups."""
    return await service.check(session, principal, data)
