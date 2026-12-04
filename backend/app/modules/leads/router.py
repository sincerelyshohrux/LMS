import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.pagination import Page, PageParams, page_params
from app.core.permissions import Principal, require_permission
from app.modules.leads import service
from app.modules.leads.schemas import (
    LeadBoard,
    LeadConverted,
    LeadConvertIn,
    LeadCreate,
    LeadDetail,
    LeadNoteIn,
    LeadOut,
    LeadStatusIn,
    LeadStatusLiteral,
    LeadUpdate,
)

leads_router = APIRouter(prefix="/leads", tags=["leads"])


def _filters(
    status: LeadStatusLiteral | None = Query(None),
    search: str | None = Query(None, max_length=100),
    branch_id: uuid.UUID | None = None,
    course_id: uuid.UUID | None = None,
    mine: bool = False,
) -> service.LeadFilters:
    return service.LeadFilters(
        status=status, search=search, branch_id=branch_id, course_id=course_id, mine=mine
    )


@leads_router.get("", response_model=Page[LeadOut])
async def list_leads(
    filters: service.LeadFilters = Depends(_filters),
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(require_permission("lead.view")),
    session: AsyncSession = Depends(get_session),
) -> Page[LeadOut]:
    items, total = await service.list_leads(session, principal, filters, params)
    return Page(items=items, total=total)


@leads_router.get("/board", response_model=LeadBoard)
async def lead_board(
    filters: service.LeadFilters = Depends(_filters),
    principal: Principal = Depends(require_permission("lead.view")),
    session: AsyncSession = Depends(get_session),
) -> LeadBoard:
    """Leads per status for the same filters (status filter ignored) and 90-day conversion."""
    return await service.board(session, principal, filters)


@leads_router.post("", response_model=LeadDetail, status_code=status.HTTP_201_CREATED)
async def create_lead(
    data: LeadCreate,
    principal: Principal = Depends(require_permission("lead.manage")),
    session: AsyncSession = Depends(get_session),
) -> LeadDetail:
    return await service.create_lead(session, principal, data)


@leads_router.get("/{lead_id}", response_model=LeadDetail)
async def get_lead(
    lead_id: uuid.UUID,
    principal: Principal = Depends(require_permission("lead.view")),
    session: AsyncSession = Depends(get_session),
) -> LeadDetail:
    return await service.get_lead(session, principal, lead_id)


@leads_router.patch("/{lead_id}", response_model=LeadDetail)
async def update_lead(
    lead_id: uuid.UUID,
    data: LeadUpdate,
    principal: Principal = Depends(require_permission("lead.manage")),
    session: AsyncSession = Depends(get_session),
) -> LeadDetail:
    return await service.update_lead(session, principal, lead_id, data)


@leads_router.post("/{lead_id}/status", response_model=LeadDetail)
async def set_status(
    lead_id: uuid.UUID,
    data: LeadStatusIn,
    principal: Principal = Depends(require_permission("lead.manage")),
    session: AsyncSession = Depends(get_session),
) -> LeadDetail:
    return await service.set_status(session, principal, lead_id, data)


@leads_router.post("/{lead_id}/notes", response_model=LeadDetail)
async def add_note(
    lead_id: uuid.UUID,
    data: LeadNoteIn,
    principal: Principal = Depends(require_permission("lead.manage")),
    session: AsyncSession = Depends(get_session),
) -> LeadDetail:
    return await service.add_note(session, principal, lead_id, data)


@leads_router.post("/{lead_id}/convert", response_model=LeadConverted)
async def convert_lead(
    lead_id: uuid.UUID,
    data: LeadConvertIn,
    principal: Principal = Depends(require_permission("lead.manage")),
    session: AsyncSession = Depends(get_session),
) -> LeadConverted:
    """Create the student account (password shown once) and optionally add to a group."""
    return await service.convert(session, principal, lead_id, data)
