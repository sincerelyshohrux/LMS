"""Payment reminders and the debtors overview.

- When switched on, a daily job sends every student with an unpaid balance one in-app
  notification listing what they owe: this month's invoices only from `day` of the month,
  older ones at once. It repeats every `repeat_days` days while the debt stays (0 = once).
- Staff may also remind everyone in their scope now; a student reminded in the last day is
  skipped so a double click does not spam.
- Invoices remember when they were last reminded about (invoices.reminded_at).
"""

import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import diff, record_audit
from app.core.permissions import Principal
from app.modules.academics.models import Group
from app.modules.academics.schedule import TASHKENT
from app.modules.academics.schemas import PersonBrief
from app.modules.notifications.models import NotificationKind
from app.modules.notifications.service import notify
from app.modules.payments.models import Invoice
from app.modules.payments.schemas import Debtor, DebtorsSummary, ReminderSettings, RemindOut
from app.modules.payments.service import (
    _due_expr,
    _paid_expr,
    _scope,
    current_period,
    paid_totals,
)
from app.modules.rewards.models import CenterSetting
from app.modules.users.models import User

SETTINGS_KEY = "payment_reminders"


async def get_settings(session: AsyncSession) -> ReminderSettings:
    setting = await session.get(CenterSetting, SETTINGS_KEY)
    if setting is None or not isinstance(setting.value, dict):
        return ReminderSettings()
    return ReminderSettings.model_validate(setting.value)


async def set_settings(
    session: AsyncSession, principal: Principal, data: ReminderSettings
) -> ReminderSettings:
    before = await get_settings(session)
    value = data.model_dump()
    await session.execute(
        insert(CenterSetting)
        .values(key=SETTINGS_KEY, value=value, updated_by=principal.id)
        .on_conflict_do_update(
            index_elements=[CenterSetting.key],
            set_={"value": value, "updated_by": principal.id, "updated_at": func.now()},
        )
    )
    changes = diff(before.model_dump(), value)
    if changes["after"]:
        record_audit(
            session,
            actor_id=principal.id,
            action="invoice.reminder_settings",
            entity_type="center_setting",
            entity_id=SETTINGS_KEY,
            changes=changes,
        )
    await session.commit()
    return data


def _open_debt() -> ColumnElement[bool]:
    return and_(Invoice.cancelled_at.is_(None), _paid_expr() < _due_expr())


async def _send(
    session: AsyncSession,
    condition: ColumnElement[bool],
    reminded_before: datetime | None,
) -> int:
    """Remind each student owing on invoices that match; returns how many were reminded.

    `reminded_before`: skip invoices reminded about after this moment (None: never again).
    """
    fresh = (
        Invoice.reminded_at.is_(None)
        if reminded_before is None
        else or_(Invoice.reminded_at.is_(None), Invoice.reminded_at < reminded_before)
    )
    rows = (
        await session.execute(
            select(Invoice.id, Invoice.student_id, (_due_expr() - _paid_expr()).label("left"))
            .join(Group, Group.id == Invoice.group_id)
            .join(User, User.id == Invoice.student_id)
            .where(_open_debt(), condition, fresh, User.is_active.is_(True))
        )
    ).all()
    if not rows:
        return 0
    owed: dict[uuid.UUID, int] = defaultdict(int)
    months: dict[uuid.UUID, int] = defaultdict(int)
    for _, student_id, left in rows:
        owed[student_id] += int(left)
        months[student_id] += 1
    for student_id, total in owed.items():
        notify(
            session,
            [student_id],
            NotificationKind.INVOICE_DUE,
            {"total": total, "months": months[student_id]},
            "/cabinet",
        )
    await session.execute(
        update(Invoice)
        .where(Invoice.id.in_([r[0] for r in rows]))
        .values(reminded_at=datetime.now(UTC))
    )
    return len(owed)


async def run_daily(session: AsyncSession) -> int:
    """Worker job: the scheduled reminders, if switched on."""
    settings = await get_settings(session)
    if not settings.enabled:
        return 0
    today = datetime.now(TASHKENT).date()
    period = current_period()
    due_now = Invoice.period < period
    if today.day >= settings.day:
        due_now = Invoice.period <= period
    repeat = (
        datetime.now(UTC) - timedelta(days=settings.repeat_days) + timedelta(hours=1)
        if settings.repeat_days
        else None
    )
    sent = await _send(session, due_now, repeat)
    await session.commit()
    return sent


async def remind_now(
    session: AsyncSession, principal: Principal, branch_id: uuid.UUID | None
) -> RemindOut:
    """Staff: remind every debtor in scope at once (owing on months up to this one)."""
    condition = and_(_scope(principal, branch_id), Invoice.period <= current_period())
    sent = await _send(session, condition, datetime.now(UTC) - timedelta(days=1))
    if sent:
        record_audit(
            session,
            actor_id=principal.id,
            action="invoice.remind",
            entity_type="invoice",
            changes={"students": sent, "branch_id": str(branch_id) if branch_id else None},
        )
    await session.commit()
    return RemindOut(students=sent)


async def debtors_summary(
    session: AsyncSession, principal: Principal, branch_id: uuid.UUID | None, limit: int
) -> DebtorsSummary:
    """Total unpaid money in scope and the students who owe the most."""
    totals = paid_totals()
    left = (_due_expr() - func.coalesce(totals.c.paid, 0)).label("left")
    per_invoice = (
        select(Invoice.student_id, left)
        .join(Group, Group.id == Invoice.group_id)
        .outerjoin(totals, totals.c.invoice_id == Invoice.id)
        .where(Invoice.cancelled_at.is_(None), left > 0, _scope(principal, branch_id))
        .subquery()
    )
    per_student = (
        select(
            per_invoice.c.student_id,
            func.sum(per_invoice.c.left).label("debt"),
            func.count().label("months"),
        )
        .group_by(per_invoice.c.student_id)
        .subquery()
    )
    # One pass: the window totals ride along with the top rows (the debt is computed once).
    rows = (
        await session.execute(
            select(
                User,
                per_student.c.debt,
                per_student.c.months,
                func.sum(per_student.c.debt).over().label("total"),
                func.count().over().label("debtors"),
            )
            .join(per_student, per_student.c.student_id == User.id)
            .order_by(per_student.c.debt.desc(), User.full_name)
            .limit(limit)
        )
    ).all()
    return DebtorsSummary(
        total_debt=int(rows[0].total) if rows else 0,
        debtors=int(rows[0].debtors) if rows else 0,
        top=[
            Debtor(student=PersonBrief.model_validate(r[0]), debt=int(r.debt), months=int(r.months))
            for r in rows
        ],
    )
