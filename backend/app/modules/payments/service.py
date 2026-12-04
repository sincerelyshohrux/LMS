"""Monthly invoices and payments.

- Invoices are issued per (student, group, month) for active members of active groups with
  a fee, by the monthly job or on demand; staff may also issue one by hand (late joiners).
- An invoice copies the group's fee; a discount lowers what is due. Nothing is deleted:
  invoices are cancelled (only while nothing is paid) and payments voided, with a reason.
- A payment never exceeds what is left on its invoice; the invoice row is locked meanwhile.
- Staff see invoices of the groups in their data scope.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import diff, record_audit
from app.core.errors import BadRequest, Conflict, NotFound
from app.core.pagination import PageParams, paginate
from app.core.permissions import Principal
from app.core.scope import group_scope_condition
from app.modules.academics.groups import assert_student
from app.modules.academics.models import Group, GroupStatus, GroupStudent, MembershipStatus
from app.modules.academics.schedule import TASHKENT
from app.modules.academics.schemas import PersonBrief
from app.modules.access.models import DataScope
from app.modules.payments.models import Invoice, Payment
from app.modules.payments.schemas import (
    GenerateIn,
    GenerateOut,
    GroupRef,
    InvoiceCreate,
    InvoiceDetail,
    InvoiceOut,
    InvoiceStatusLiteral,
    InvoiceSummary,
    InvoiceUpdate,
    MyBilling,
    PaymentCreate,
    PaymentOut,
    ReasonIn,
)
from app.modules.users.models import User

# ---------------------------------------------------------------------------
# Money expressions
# ---------------------------------------------------------------------------


def _paid_expr() -> Any:
    return (
        select(func.coalesce(func.sum(Payment.amount), 0))
        .where(Payment.invoice_id == Invoice.id, Payment.voided_at.is_(None))
        .correlate(Invoice)
        .scalar_subquery()
    )


def paid_totals() -> Any:
    """Subquery (invoice_id, paid): money received per invoice, voided payments left out.

    For aggregates over many invoices: one pass over payments joined by hash, instead of a
    correlated lookup per invoice (_paid_expr), which is ~5x slower at a few thousand invoices.
    """
    return (
        select(Payment.invoice_id, func.sum(Payment.amount).label("paid"))
        .where(Payment.voided_at.is_(None))
        .group_by(Payment.invoice_id)
        .subquery()
    )


def _due_expr() -> Any:
    return Invoice.amount - Invoice.discount


def _status_condition(status: InvoiceStatusLiteral) -> ColumnElement[bool]:
    paid, due = _paid_expr(), _due_expr()
    open_ = Invoice.cancelled_at.is_(None)
    match status:
        case "cancelled":
            return Invoice.cancelled_at.is_not(None)
        case "paid":
            return and_(open_, paid >= due)
        case "partial":
            return and_(open_, paid > 0, paid < due)
        case "unpaid":
            return and_(open_, paid == 0, due > 0)


def invoice_status(inv: Invoice, paid: int) -> InvoiceStatusLiteral:
    if inv.cancelled_at is not None:
        return "cancelled"
    due = inv.amount - inv.discount
    if paid >= due:
        return "paid"
    return "partial" if paid > 0 else "unpaid"


def month_bounds(period: date) -> tuple[date, date]:
    first = period.replace(day=1)
    following = (first + timedelta(days=32)).replace(day=1)
    return first, following - timedelta(days=1)


def current_period() -> date:
    return datetime.now(TASHKENT).date().replace(day=1)


# ---------------------------------------------------------------------------
# Scope and output
# ---------------------------------------------------------------------------


def _scope(principal: Principal, branch_id: uuid.UUID | None = None) -> ColumnElement[bool]:
    cond = group_scope_condition(principal)
    if branch_id is not None and principal.data_scope == DataScope.ALL:
        cond = and_(cond, Group.branch_id == branch_id)
    return cond


async def _scoped_invoice(
    session: AsyncSession, principal: Principal, invoice_id: uuid.UUID, *, lock: bool = False
) -> tuple[Invoice, Group]:
    stmt = (
        select(Invoice, Group)
        .join(Group, Group.id == Invoice.group_id)
        .where(Invoice.id == invoice_id, _scope(principal))
    )
    if lock:
        stmt = stmt.with_for_update(of=Invoice)
    row = (await session.execute(stmt)).first()
    if row is None:
        raise NotFound("INVOICE_NOT_FOUND", "Invoice not found")
    return row[0], row[1]


async def _paid_by_invoice(session: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not ids:
        return {}
    rows = await session.execute(
        select(Payment.invoice_id, func.sum(Payment.amount))
        .where(Payment.invoice_id.in_(list(ids)), Payment.voided_at.is_(None))
        .group_by(Payment.invoice_id)
    )
    return {iid: int(total) for iid, total in rows.all()}


async def _people(session: AsyncSession, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, User]:
    real = {i for i in ids if i is not None}
    if not real:
        return {}
    return {u.id: u for u in await session.scalars(select(User).where(User.id.in_(real)))}


def _brief(people: dict[uuid.UUID, User], uid: uuid.UUID | None) -> PersonBrief | None:
    user = people.get(uid) if uid else None
    return PersonBrief.model_validate(user) if user else None


async def _invoice_outs(session: AsyncSession, invoices: Sequence[Invoice]) -> list[InvoiceOut]:
    if not invoices:
        return []
    paid = await _paid_by_invoice(session, [i.id for i in invoices])
    people = await _people(session, {i.student_id for i in invoices})
    groups = {
        g.id: g
        for g in await session.scalars(
            select(Group).where(Group.id.in_({i.group_id for i in invoices}))
        )
    }
    outs = []
    for inv in invoices:
        p = paid.get(inv.id, 0)
        due = 0 if inv.cancelled_at else inv.amount - inv.discount
        student = PersonBrief.model_validate(people[inv.student_id])
        outs.append(
            InvoiceOut(
                id=inv.id,
                student=student,
                group=GroupRef(id=inv.group_id, name=groups[inv.group_id].name),
                period=inv.period,
                amount=inv.amount,
                discount=inv.discount,
                due=due,
                paid=p,
                remaining=max(0, due - p),
                status=invoice_status(inv, p),
                note=inv.note,
                created_at=inv.created_at,
                cancelled_at=inv.cancelled_at,
                cancel_reason=inv.cancel_reason,
            )
        )
    return outs


async def _details(session: AsyncSession, invoices: Sequence[Invoice]) -> list[InvoiceDetail]:
    outs = await _invoice_outs(session, invoices)
    payments = (
        list(
            (
                await session.scalars(
                    select(Payment)
                    .where(Payment.invoice_id.in_([i.id for i in invoices]))
                    .order_by(Payment.paid_at.desc(), Payment.id)
                )
            ).all()
        )
        if invoices
        else []
    )
    people = await _people(
        session, {p.received_by for p in payments} | {p.voided_by for p in payments}
    )
    by_invoice: dict[uuid.UUID, list[PaymentOut]] = {}
    for p in payments:
        by_invoice.setdefault(p.invoice_id, []).append(
            PaymentOut(
                id=p.id,
                invoice_id=p.invoice_id,
                amount=p.amount,
                method=p.method,
                paid_at=p.paid_at,
                received_by=_brief(people, p.received_by),
                note=p.note,
                voided_at=p.voided_at,
                voided_by=_brief(people, p.voided_by),
                void_reason=p.void_reason,
            )
        )
    return [InvoiceDetail(**o.model_dump(), payments=by_invoice.get(o.id, [])) for o in outs]


def _audit(
    session: AsyncSession,
    actor_id: uuid.UUID | None,
    action: str,
    group: Group,
    entity_type: str,
    entity_id: uuid.UUID,
    changes: dict[str, Any],
) -> None:
    record_audit(
        session,
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        branch_id=group.branch_id,
        changes=changes,
    )


# ---------------------------------------------------------------------------
# Listing
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class InvoiceFilters:
    period: date | None = None
    group_id: uuid.UUID | None = None
    student_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    status: InvoiceStatusLiteral | None = None


def _filtered(principal: Principal, f: InvoiceFilters) -> Select[Any]:
    stmt = select(Invoice).join(Group, Group.id == Invoice.group_id)
    stmt = stmt.where(_scope(principal, f.branch_id))
    if f.period is not None:
        stmt = stmt.where(Invoice.period == f.period.replace(day=1))
    if f.group_id is not None:
        stmt = stmt.where(Invoice.group_id == f.group_id)
    if f.student_id is not None:
        stmt = stmt.where(Invoice.student_id == f.student_id)
    return stmt


async def list_invoices(
    session: AsyncSession, principal: Principal, f: InvoiceFilters, params: PageParams
) -> tuple[list[InvoiceOut], int]:
    stmt = _filtered(principal, f)
    if f.status is not None:
        stmt = stmt.where(_status_condition(f.status))
    stmt = stmt.join(User, User.id == Invoice.student_id).order_by(
        Invoice.period.desc(), Group.name, User.full_name, Invoice.id
    )
    items, total = await paginate(session, stmt, params)
    return await _invoice_outs(session, items), total


async def summary(session: AsyncSession, principal: Principal, f: InvoiceFilters) -> InvoiceSummary:
    totals = paid_totals()
    paid, due = func.coalesce(totals.c.paid, 0), _due_expr()
    rows = (
        _filtered(principal, f)
        .outerjoin(totals, totals.c.invoice_id == Invoice.id)
        .with_only_columns(
            due.label("due"),
            func.least(paid, due).label("paid"),
        )
        .where(Invoice.cancelled_at.is_(None))
        .subquery()
    )
    r = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(rows.c.due), 0),
                func.coalesce(func.sum(rows.c.paid), 0),
                func.count().filter(and_(rows.c.paid == 0, rows.c.due > 0)),
                func.count().filter(and_(rows.c.paid > 0, rows.c.paid < rows.c.due)),
                func.count().filter(rows.c.paid >= rows.c.due),
            )
        )
    ).one()
    return InvoiceSummary(
        period=f.period.replace(day=1) if f.period else None,
        invoices=int(r[0]),
        due=int(r[1]),
        paid=int(r[2]),
        outstanding=int(r[1]) - int(r[2]),
        unpaid=int(r[3]),
        partial=int(r[4]),
        fully_paid=int(r[5]),
    )


async def get_invoice(
    session: AsyncSession, principal: Principal, invoice_id: uuid.UUID
) -> InvoiceDetail:
    inv, _ = await _scoped_invoice(session, principal, invoice_id)
    return (await _details(session, [inv]))[0]


# ---------------------------------------------------------------------------
# Issuing invoices
# ---------------------------------------------------------------------------


async def issue_month(
    session: AsyncSession,
    period: date,
    actor_id: uuid.UUID | None,
    group_condition: ColumnElement[bool],
) -> tuple[int, int]:
    """Invoice every active member of active, fee-charging groups for `period`.

    Students who joined after the month ended, and frozen members, are not charged.
    Returns (created, already invoiced). Safe to run repeatedly.
    """
    first, last = month_bounds(period)
    groups = list(
        (
            await session.scalars(
                select(Group).where(
                    group_condition,
                    Group.status == GroupStatus.ACTIVE,
                    Group.monthly_fee > 0,
                    Group.start_date <= last,
                    or_(Group.end_date.is_(None), Group.end_date >= first),
                )
            )
        ).all()
    )
    if not groups:
        return 0, 0
    by_id = {g.id: g for g in groups}
    members = (
        await session.scalars(
            select(GroupStudent).where(
                GroupStudent.group_id.in_(list(by_id)),
                GroupStudent.status == MembershipStatus.ACTIVE,
            )
        )
    ).all()
    existing = set(
        (
            await session.execute(
                select(Invoice.student_id, Invoice.group_id).where(
                    Invoice.period == first, Invoice.group_id.in_(list(by_id))
                )
            )
        ).all()
    )
    created_per_group: dict[uuid.UUID, int] = {}
    created = skipped = 0
    for m in members:
        if m.joined_at.astimezone(TASHKENT).date() > last:
            continue
        if (m.student_id, m.group_id) in existing:
            skipped += 1
            continue
        result = await session.execute(
            insert(Invoice)
            .values(
                id=uuid.uuid4(),
                student_id=m.student_id,
                group_id=m.group_id,
                period=first,
                amount=by_id[m.group_id].monthly_fee,
                created_by=actor_id,
            )
            .on_conflict_do_nothing(
                index_elements=["student_id", "group_id", "period"],
                index_where=Invoice.cancelled_at.is_(None),
            )
        )
        if getattr(result, "rowcount", 0):
            created += 1
            created_per_group[m.group_id] = created_per_group.get(m.group_id, 0) + 1
        else:
            skipped += 1
    for gid, n in created_per_group.items():
        _audit(
            session,
            actor_id,
            "invoice.generate",
            by_id[gid],
            "group",
            gid,
            {"period": first.isoformat(), "created": n},
        )
    await session.commit()
    return created, skipped


async def generate(session: AsyncSession, principal: Principal, data: GenerateIn) -> GenerateOut:
    period = data.period.replace(day=1)
    latest = month_bounds(current_period())[1] + timedelta(days=1)  # next month
    if period > latest:
        raise BadRequest("PERIOD_TOO_FAR", "Invoices can be issued up to next month")
    cond = _scope(principal)
    if data.group_id is not None:
        cond = and_(cond, Group.id == data.group_id)
    created, skipped = await issue_month(session, period, principal.id, cond)
    return GenerateOut(period=period, created=created, skipped=skipped)


async def generate_current_month(session: AsyncSession) -> int:
    """Monthly job: issue this month's invoices across the whole centre."""
    created, _ = await issue_month(session, current_period(), None, Group.id.is_not(None))
    return created


async def create_invoice(
    session: AsyncSession, principal: Principal, data: InvoiceCreate
) -> InvoiceDetail:
    group = await session.scalar(select(Group).where(Group.id == data.group_id, _scope(principal)))
    if group is None:
        raise NotFound("GROUP_NOT_FOUND", "Group not found")
    member = await session.scalar(
        select(GroupStudent.id).where(
            GroupStudent.group_id == group.id, GroupStudent.student_id == data.student_id
        )
    )
    if member is None:
        raise BadRequest("STUDENT_NOT_IN_GROUP", "The student has never been in this group")
    amount = group.monthly_fee if data.amount is None else data.amount
    if data.discount > amount:
        raise BadRequest("DISCOUNT_TOO_LARGE", "The discount cannot exceed the amount")
    inv = Invoice(
        student_id=data.student_id,
        group_id=group.id,
        period=data.period,
        amount=amount,
        discount=data.discount,
        note=data.note,
        created_by=principal.id,
    )
    session.add(inv)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise Conflict("INVOICE_EXISTS", "This month is already invoiced") from exc
    _audit(
        session,
        principal.id,
        "invoice.create",
        group,
        "invoice",
        inv.id,
        {
            "student_id": str(data.student_id),
            "period": data.period.isoformat(),
            "amount": amount,
            "discount": data.discount,
        },
    )
    await session.commit()
    return (await _details(session, [inv]))[0]


async def update_invoice(
    session: AsyncSession, principal: Principal, invoice_id: uuid.UUID, data: InvoiceUpdate
) -> InvoiceDetail:
    inv, group = await _scoped_invoice(session, principal, invoice_id, lock=True)
    if inv.cancelled_at is not None:
        raise Conflict("INVOICE_CANCELLED", "The invoice is cancelled")
    before = {"discount": inv.discount, "note": inv.note}
    if data.discount is not None:
        if data.discount > inv.amount:
            raise BadRequest("DISCOUNT_TOO_LARGE", "The discount cannot exceed the amount")
        paid = (await _paid_by_invoice(session, [inv.id])).get(inv.id, 0)
        if inv.amount - data.discount < paid:
            raise Conflict(
                "DISCOUNT_BELOW_PAID", "More than the new amount due has already been paid"
            )
        inv.discount = data.discount
    if "note" in data.model_fields_set:
        inv.note = data.note.strip() if data.note and data.note.strip() else None
    changes = diff(before, {"discount": inv.discount, "note": inv.note})
    if changes["after"]:
        _audit(session, principal.id, "invoice.update", group, "invoice", inv.id, changes)
    await session.commit()
    return (await _details(session, [inv]))[0]


async def cancel_invoice(
    session: AsyncSession, principal: Principal, invoice_id: uuid.UUID, data: ReasonIn
) -> InvoiceDetail:
    inv, group = await _scoped_invoice(session, principal, invoice_id, lock=True)
    if inv.cancelled_at is not None:
        raise Conflict("INVOICE_CANCELLED", "The invoice is already cancelled")
    if (await _paid_by_invoice(session, [inv.id])).get(inv.id, 0) > 0:
        raise Conflict("INVOICE_HAS_PAYMENTS", "Void its payments before cancelling")
    inv.cancelled_at = datetime.now(UTC)
    inv.cancelled_by = principal.id
    inv.cancel_reason = data.reason
    _audit(
        session, principal.id, "invoice.cancel", group, "invoice", inv.id, {"reason": data.reason}
    )
    await session.commit()
    return (await _details(session, [inv]))[0]


# ---------------------------------------------------------------------------
# Payments
# ---------------------------------------------------------------------------


async def add_payment(
    session: AsyncSession, principal: Principal, invoice_id: uuid.UUID, data: PaymentCreate
) -> InvoiceDetail:
    inv, group = await _scoped_invoice(session, principal, invoice_id, lock=True)
    if inv.cancelled_at is not None:
        raise Conflict("INVOICE_CANCELLED", "The invoice is cancelled")
    paid = (await _paid_by_invoice(session, [inv.id])).get(inv.id, 0)
    remaining = inv.amount - inv.discount - paid
    if data.amount > remaining:
        raise BadRequest(
            "AMOUNT_EXCEEDS_REMAINING",
            "The payment is larger than what is left to pay",
            details={"remaining": max(0, remaining)},
        )
    payment = Payment(
        invoice_id=inv.id,
        amount=data.amount,
        method=data.method,
        paid_at=datetime.now(UTC),
        received_by=principal.id,
        note=data.note.strip() if data.note and data.note.strip() else None,
    )
    session.add(payment)
    await session.flush()
    _audit(
        session,
        principal.id,
        "payment.create",
        group,
        "payment",
        payment.id,
        {
            "invoice_id": str(inv.id),
            "student_id": str(inv.student_id),
            "period": inv.period.isoformat(),
            "amount": data.amount,
            "method": data.method,
        },
    )
    await session.commit()
    return (await _details(session, [inv]))[0]


async def void_payment(
    session: AsyncSession, principal: Principal, payment_id: uuid.UUID, data: ReasonIn
) -> InvoiceDetail:
    payment = await session.get(Payment, payment_id, with_for_update=True)
    if payment is None:
        raise NotFound("PAYMENT_NOT_FOUND", "Payment not found")
    try:
        inv, group = await _scoped_invoice(session, principal, payment.invoice_id)
    except NotFound as exc:
        raise NotFound("PAYMENT_NOT_FOUND", "Payment not found") from exc
    if payment.voided_at is not None:
        raise Conflict("PAYMENT_VOIDED", "The payment is already voided")
    payment.voided_at = datetime.now(UTC)
    payment.voided_by = principal.id
    payment.void_reason = data.reason
    _audit(
        session,
        principal.id,
        "payment.void",
        group,
        "payment",
        payment.id,
        {"invoice_id": str(inv.id), "amount": payment.amount, "reason": data.reason},
    )
    await session.commit()
    return (await _details(session, [inv]))[0]


# ---------------------------------------------------------------------------
# Student cabinet
# ---------------------------------------------------------------------------


async def my_billing(session: AsyncSession, principal: Principal) -> MyBilling:
    student = assert_student(principal)
    invoices = list(
        (
            await session.scalars(
                select(Invoice)
                .where(Invoice.student_id == student.id, Invoice.cancelled_at.is_(None))
                .order_by(Invoice.period.desc(), Invoice.id)
            )
        ).all()
    )
    details = await _details(session, invoices)
    # Students do not need to know which staff member took or voided a payment.
    for d in details:
        d.payments = [
            p.model_copy(update={"received_by": None, "voided_by": None})
            for p in d.payments
            if p.voided_at is None
        ]
    return MyBilling(outstanding=sum(d.remaining for d in details), invoices=details)
