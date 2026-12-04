import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import get_principal
from app.core.permissions import Principal, require_permission
from app.modules.progress import service
from app.modules.progress.schemas import StudentProgress

progress_router = APIRouter(tags=["progress"])


@progress_router.get("/students/{student_id}/progress", response_model=StudentProgress)
async def student_progress(
    student_id: uuid.UUID,
    months: int = Query(6, ge=1, le=24),
    principal: Principal = Depends(require_permission("student.view")),
    session: AsyncSession = Depends(get_session),
) -> StudentProgress:
    """Attendance, homework and quiz results of one student, in the groups the caller sees."""
    return await service.staff_view(session, principal, student_id, months)


@progress_router.get("/me/progress", response_model=StudentProgress)
async def my_progress(
    months: int = Query(6, ge=1, le=24),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> StudentProgress:
    return await service.my_progress(session, principal, months)
