import re
import uuid
from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.permissions import Principal, require_permission
from app.modules.payments.service import current_period
from app.modules.reports import service
from app.modules.reports.service import Lang

reports_router = APIRouter(prefix="/reports", tags=["reports"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _file(name: str, content: bytes) -> Response:
    ascii_name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or "report"
    return Response(
        content,
        media_type=XLSX,
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{ascii_name}.xlsx\"; filename*=UTF-8''{quote(name)}.xlsx"
            ),
            "Cache-Control": "no-store",
        },
    )


def _period(month: str | None) -> date:
    return date.fromisoformat(f"{month}-01") if month else current_period()


MONTH = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="YYYY-MM")


@reports_router.get("/payments.xlsx")
async def payments(
    month: str | None = MONTH,
    branch_id: uuid.UUID | None = Query(None),
    lang: Lang = Query("uz"),
    principal: Principal = Depends(require_permission("payment.view")),
    session: AsyncSession = Depends(get_session),
) -> Response:
    return _file(
        *await service.payments_report(session, principal, _period(month), branch_id, lang)
    )


@reports_router.get("/debtors.xlsx")
async def debtors(
    branch_id: uuid.UUID | None = Query(None),
    lang: Lang = Query("uz"),
    principal: Principal = Depends(require_permission("payment.view")),
    session: AsyncSession = Depends(get_session),
) -> Response:
    return _file(*await service.debtors_report(session, principal, branch_id, lang))


@reports_router.get("/attendance.xlsx")
async def attendance(
    group_id: uuid.UUID,
    month: str | None = MONTH,
    lang: Lang = Query("uz"),
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> Response:
    return _file(
        *await service.attendance_report(session, principal, group_id, _period(month), lang)
    )


@reports_router.get("/grades.xlsx")
async def grades(
    group_id: uuid.UUID,
    lang: Lang = Query("uz"),
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> Response:
    return _file(*await service.grades_report(session, principal, group_id, lang))
