import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import get_principal
from app.core.permissions import Principal, require_permission
from app.modules.attendance import service
from app.modules.attendance.schemas import (
    DayAttendanceOut,
    DayMarksIn,
    GroupAttendanceOut,
    MyGroupAttendance,
)

attendance_router = APIRouter(tags=["attendance"])


@attendance_router.get("/groups/{group_id}/attendance", response_model=GroupAttendanceOut)
async def group_attendance(
    group_id: uuid.UUID,
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> GroupAttendanceOut:
    return await service.group_matrix(session, principal, group_id, date_from, date_to)


@attendance_router.get("/groups/{group_id}/attendance/{day}", response_model=DayAttendanceOut)
async def day_attendance(
    group_id: uuid.UUID,
    day: date,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> DayAttendanceOut:
    return await service.get_day(session, principal, group_id, day)


@attendance_router.put("/groups/{group_id}/attendance/{day}", response_model=DayAttendanceOut)
async def save_day_attendance(
    group_id: uuid.UUID,
    day: date,
    data: DayMarksIn,
    principal: Principal = Depends(require_permission("attendance.mark")),
    session: AsyncSession = Depends(get_session),
) -> DayAttendanceOut:
    return await service.save_day(session, principal, group_id, day, data)


@attendance_router.get("/me/attendance", response_model=list[MyGroupAttendance])
async def my_attendance(
    group_id: uuid.UUID | None = Query(default=None),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> list[MyGroupAttendance]:
    return await service.my_attendance(session, principal, group_id)
