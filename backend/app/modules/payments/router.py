import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import get_principal
from app.core.pagination import Page, PageParams, page_params
from app.core.permissions import Principal, require_permission
from app.modules.payments import service
from app.modules.payments.schemas import (
    GenerateIn,
    GenerateOut,
    InvoiceCreate,
    InvoiceDetail,
    InvoiceOut,
    InvoiceStatusLiteral,
    InvoiceSummary,
    InvoiceUpdate,
    MyBilling,
    PaymentCreate,
    ReasonIn,
)

payments_router = APIRouter(tags=["payments"])


def _filters(
    period: date | None = None,
    group_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    status: InvoiceStatusLiteral | None = Query(None),
) -> service.InvoiceFilters:
    return service.InvoiceFilters(
        period=period, group_id=group_id, student_id=student_id, branch_id=branch_id, status=status
    )


@payments_router.get("/invoices", response_model=Page[InvoiceOut])
async def list_invoices(
    filters: service.InvoiceFilters = Depends(_filters),
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(require_permission("payment.view")),
    session: AsyncSession = Depends(get_session),
) -> Page[InvoiceOut]:
    items, total = await service.list_invoices(session, principal, filters, params)
    return Page(items=items, total=total)


@payments_router.get("/invoices/summary", response_model=InvoiceSummary)
async def invoices_summary(
    filters: service.InvoiceFilters = Depends(_filters),
    principal: Principal = Depends(require_permission("payment.view")),
    session: AsyncSession = Depends(get_session),
) -> InvoiceSummary:
    """Totals for the filtered invoices (cancelled ones excluded; status filter ignored)."""
    return await service.summary(session, principal, filters)


@payments_router.post("/invoices/generate", response_model=GenerateOut)
async def generate_invoices(
    data: GenerateIn,
    principal: Principal = Depends(require_permission("invoice.manage")),
    session: AsyncSession = Depends(get_session),
) -> GenerateOut:
    return await service.generate(session, principal, data)


@payments_router.post(
    "/invoices", response_model=InvoiceDetail, status_code=status.HTTP_201_CREATED
)
async def create_invoice(
    data: InvoiceCreate,
    principal: Principal = Depends(require_permission("invoice.manage")),
    session: AsyncSession = Depends(get_session),
) -> InvoiceDetail:
    return await service.create_invoice(session, principal, data)


@payments_router.get("/invoices/{invoice_id}", response_model=InvoiceDetail)
async def get_invoice(
    invoice_id: uuid.UUID,
    principal: Principal = Depends(require_permission("payment.view")),
    session: AsyncSession = Depends(get_session),
) -> InvoiceDetail:
    return await service.get_invoice(session, principal, invoice_id)


@payments_router.patch("/invoices/{invoice_id}", response_model=InvoiceDetail)
async def update_invoice(
    invoice_id: uuid.UUID,
    data: InvoiceUpdate,
    principal: Principal = Depends(require_permission("invoice.manage")),
    session: AsyncSession = Depends(get_session),
) -> InvoiceDetail:
    return await service.update_invoice(session, principal, invoice_id, data)


@payments_router.post("/invoices/{invoice_id}/cancel", response_model=InvoiceDetail)
async def cancel_invoice(
    invoice_id: uuid.UUID,
    data: ReasonIn,
    principal: Principal = Depends(require_permission("invoice.manage")),
    session: AsyncSession = Depends(get_session),
) -> InvoiceDetail:
    return await service.cancel_invoice(session, principal, invoice_id, data)


@payments_router.post(
    "/invoices/{invoice_id}/payments",
    response_model=InvoiceDetail,
    status_code=status.HTTP_201_CREATED,
)
async def add_payment(
    invoice_id: uuid.UUID,
    data: PaymentCreate,
    principal: Principal = Depends(require_permission("payment.create")),
    session: AsyncSession = Depends(get_session),
) -> InvoiceDetail:
    return await service.add_payment(session, principal, invoice_id, data)


@payments_router.post("/payments/{payment_id}/void", response_model=InvoiceDetail)
async def void_payment(
    payment_id: uuid.UUID,
    data: ReasonIn,
    principal: Principal = Depends(require_permission("payment.void")),
    session: AsyncSession = Depends(get_session),
) -> InvoiceDetail:
    return await service.void_payment(session, principal, payment_id, data)


@payments_router.get("/me/billing", response_model=MyBilling)
async def my_billing(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> MyBilling:
    return await service.my_billing(session, principal)
