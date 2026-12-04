"""Leads (see models.py). Staff see the leads of the branches in their data scope."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Select, false, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import diff, record_audit
from app.core.errors import AppError, BadRequest, Conflict, Forbidden, NotFound
from app.core.pagination import PageParams, paginate
from app.core.permissions import Principal
from app.core.scope import can_access_branch, can_access_group, resolve_branch_for_create
from app.modules.academics import groups as groups_service
from app.modules.academics.models import Course, Group
from app.modules.academics.schemas import PersonBrief
from app.modules.access.models import DataScope
from app.modules.leads.models import Lead, LeadEvent, LeadStatus
from app.modules.leads.schemas import (
    LeadBoard,
    LeadConverted,
    LeadConvertIn,
    LeadCreate,
    LeadDetail,
    LeadEventOut,
    LeadNoteIn,
    LeadOut,
    LeadStatusIn,
    LeadUpdate,
    Ref,
)
from app.modules.users import service as users_service
from app.modules.users.models import User
from app.modules.users.schemas import StudentCreate, UserCreatedOut, UserOut

OPEN = (LeadStatus.NEW, LeadStatus.CONTACTED, LeadStatus.TRIAL)


def _scope(principal: Principal) -> ColumnElement[bool]:
    match principal.data_scope:
        case DataScope.ALL:
            return true()
        case DataScope.BRANCH:
            return Lead.branch_id == principal.user.branch_id
        case _:
            return false()


@dataclass
class LeadFilters:
    status: str | None = None
    search: str | None = None
    branch_id: uuid.UUID | None = None
    course_id: uuid.UUID | None = None
    mine: bool = False


def _filtered(principal: Principal, f: LeadFilters, *, with_status: bool = True) -> Select[Any]:
    stmt = select(Lead).where(_scope(principal))
    if f.branch_id is not None:
        stmt = stmt.where(Lead.branch_id == f.branch_id)
    if f.course_id is not None:
        stmt = stmt.where(Lead.course_id == f.course_id)
    if f.mine:
        stmt = stmt.where(Lead.assigned_to == principal.id)
    if f.search:
        term = f"%{f.search.strip()}%"
        digits = "".join(ch for ch in f.search if ch.isdigit())
        cond: ColumnElement[bool] = Lead.full_name.ilike(term)
        if digits:
            cond = or_(cond, Lead.phone.contains(digits))
        stmt = stmt.where(cond)
    if with_status and f.status:
        stmt = stmt.where(Lead.status == f.status)
    return stmt


async def _people(session: AsyncSession, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, User]:
    wanted = [i for i in ids if i is not None]
    if not wanted:
        return {}
    return {u.id: u for u in await session.scalars(select(User).where(User.id.in_(wanted)))}


def _brief(people: dict[uuid.UUID, User], uid: uuid.UUID | None) -> PersonBrief | None:
    user = people.get(uid) if uid else None
    return PersonBrief.model_validate(user) if user else None


async def _outs(session: AsyncSession, leads: Sequence[Lead]) -> list[LeadOut]:
    people = await _people(
        session, {x for lead in leads for x in (lead.assigned_to, lead.created_by)}
    )
    course_ids = {lead.course_id for lead in leads if lead.course_id}
    group_ids = {lead.trial_group_id for lead in leads if lead.trial_group_id}
    courses = (
        dict(
            (
                await session.execute(
                    select(Course.id, Course.title).where(Course.id.in_(course_ids))
                )
            ).all()
        )
        if course_ids
        else {}
    )
    groups = (
        dict(
            (
                await session.execute(select(Group.id, Group.name).where(Group.id.in_(group_ids)))
            ).all()
        )
        if group_ids
        else {}
    )
    return [
        LeadOut(
            id=lead.id,
            full_name=lead.full_name,
            phone=lead.phone,
            branch_id=lead.branch_id,
            course=Ref(id=lead.course_id, name=courses[lead.course_id])
            if lead.course_id in courses
            else None,
            status=lead.status,
            source=lead.source,
            note=lead.note,
            trial_group=Ref(id=lead.trial_group_id, name=groups[lead.trial_group_id])
            if lead.trial_group_id in groups
            else None,
            trial_date=lead.trial_date,
            assigned_to=_brief(people, lead.assigned_to),
            lost_reason=lead.lost_reason,
            student_id=lead.student_id,
            created_by=_brief(people, lead.created_by),
            created_at=lead.created_at,
            updated_at=lead.updated_at,
        )
        for lead in leads
    ]


async def _detail(session: AsyncSession, lead: Lead) -> LeadDetail:
    events = list(
        (
            await session.scalars(
                select(LeadEvent)
                .where(LeadEvent.lead_id == lead.id)
                .order_by(LeadEvent.created_at.desc(), LeadEvent.id)
            )
        ).all()
    )
    people = await _people(session, {e.created_by for e in events})
    base = (await _outs(session, [lead]))[0]
    return LeadDetail(
        **base.model_dump(),
        events=[
            LeadEventOut(
                id=e.id,
                kind=e.kind,
                from_status=e.from_status,
                to_status=e.to_status,
                text=e.text,
                created_by=_brief(people, e.created_by),
                created_at=e.created_at,
            )
            for e in events
        ],
    )


async def _get(
    session: AsyncSession, principal: Principal, lead_id: uuid.UUID, *, lock: bool = False
) -> Lead:
    stmt = select(Lead).where(Lead.id == lead_id, _scope(principal))
    if lock:
        stmt = stmt.with_for_update()
    lead = await session.scalar(stmt)
    if lead is None:
        raise NotFound("LEAD_NOT_FOUND", "Lead not found")
    return lead


def _event(
    session: AsyncSession,
    lead: Lead,
    principal: Principal,
    kind: str,
    *,
    text: str | None = None,
    from_status: str | None = None,
    to_status: str | None = None,
) -> None:
    session.add(
        LeadEvent(
            lead_id=lead.id,
            kind=kind,
            text=text,
            from_status=from_status,
            to_status=to_status,
            created_by=principal.id,
        )
    )


def _audit(
    session: AsyncSession, principal: Principal, action: str, lead: Lead, changes: dict[str, Any]
) -> None:
    record_audit(
        session,
        actor_id=principal.id,
        action=action,
        entity_type="lead",
        entity_id=lead.id,
        branch_id=lead.branch_id,
        changes=changes,
    )


async def _check_refs(
    session: AsyncSession,
    principal: Principal,
    branch_id: uuid.UUID,
    *,
    course_id: uuid.UUID | None = None,
    assigned_to: uuid.UUID | None = None,
    trial_group_id: uuid.UUID | None = None,
) -> None:
    if course_id is not None and await session.get(Course, course_id) is None:
        raise BadRequest("COURSE_NOT_FOUND", "Course not found")
    if assigned_to is not None:
        user = await session.get(User, assigned_to)
        if user is None or user.is_student or not user.is_active:
            raise BadRequest("ASSIGNEE_INVALID", "Leads can only be assigned to active staff")
        if user.branch_id not in (None, branch_id) and not user.is_owner:
            raise BadRequest("ASSIGNEE_INVALID", "The staff member works in another branch")
    if trial_group_id is not None:
        group = await session.get(Group, trial_group_id)
        if group is None or group.branch_id != branch_id or not can_access_group(principal, group):
            raise BadRequest("GROUP_NOT_FOUND", "Group not found in the lead's branch")


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


async def list_leads(
    session: AsyncSession, principal: Principal, f: LeadFilters, params: PageParams
) -> tuple[list[LeadOut], int]:
    stmt = _filtered(principal, f).order_by(Lead.updated_at.desc(), Lead.id)
    items, total = await paginate(session, stmt, params)
    return await _outs(session, items), total


async def board(session: AsyncSession, principal: Principal, f: LeadFilters) -> LeadBoard:
    sub = _filtered(principal, f, with_status=False).subquery()
    counts = {s.value: 0 for s in LeadStatus}
    for status, n in await session.execute(
        select(sub.c.status, func.count()).group_by(sub.c.status)
    ):
        counts[status] = int(n)
    since = datetime.now(UTC) - timedelta(days=90)
    recent, enrolled = (
        await session.execute(
            select(
                func.count(),
                func.count().filter(sub.c.status == LeadStatus.ENROLLED),
            ).where(sub.c.created_at >= since)
        )
    ).one()
    return LeadBoard(
        counts=counts,
        conversion_90d=round(enrolled * 100 / recent, 1) if recent else None,
    )


async def get_lead(session: AsyncSession, principal: Principal, lead_id: uuid.UUID) -> LeadDetail:
    return await _detail(session, await _get(session, principal, lead_id))


# ---------------------------------------------------------------------------
# Changes
# ---------------------------------------------------------------------------


async def create_lead(session: AsyncSession, principal: Principal, data: LeadCreate) -> LeadDetail:
    branch_id = resolve_branch_for_create(principal, data.branch_id)
    if not can_access_branch(principal, branch_id):
        raise Forbidden("BRANCH_OUT_OF_SCOPE", "You cannot use this branch")
    await _check_refs(
        session, principal, branch_id, course_id=data.course_id, assigned_to=data.assigned_to
    )
    duplicate = await session.scalar(
        select(Lead.id).where(
            Lead.phone == data.phone, Lead.branch_id == branch_id, Lead.status.in_(OPEN)
        )
    )
    if duplicate is not None:
        raise Conflict(
            "LEAD_DUPLICATE",
            "An open lead with this phone already exists",
            details={"lead_id": str(duplicate)},
        )
    lead = Lead(
        full_name=data.full_name,
        phone=data.phone,
        branch_id=branch_id,
        course_id=data.course_id,
        source=data.source,
        note=data.note.strip(),
        assigned_to=data.assigned_to,
        status=LeadStatus.NEW,
        created_by=principal.id,
    )
    session.add(lead)
    await session.flush()
    _event(session, lead, principal, "created", to_status=LeadStatus.NEW)
    _audit(
        session,
        principal,
        "lead.create",
        lead,
        {"full_name": lead.full_name, "source": lead.source},
    )
    await session.commit()
    await session.refresh(lead)
    return await _detail(session, lead)


def _snapshot(lead: Lead) -> dict[str, Any]:
    return {
        "full_name": lead.full_name,
        "phone": lead.phone,
        "course_id": str(lead.course_id) if lead.course_id else None,
        "source": lead.source,
        "note": lead.note,
        "assigned_to": str(lead.assigned_to) if lead.assigned_to else None,
        "trial_group_id": str(lead.trial_group_id) if lead.trial_group_id else None,
        "trial_date": lead.trial_date.isoformat() if lead.trial_date else None,
    }


async def update_lead(
    session: AsyncSession, principal: Principal, lead_id: uuid.UUID, data: LeadUpdate
) -> LeadDetail:
    lead = await _get(session, principal, lead_id, lock=True)
    await _check_refs(
        session,
        principal,
        lead.branch_id,
        course_id=data.course_id,
        assigned_to=data.assigned_to,
        trial_group_id=data.trial_group_id,
    )
    before = _snapshot(lead)
    if data.full_name is not None:
        lead.full_name = data.full_name.strip()
    if data.phone is not None:
        lead.phone = data.phone
    if data.clear_course:
        lead.course_id = None
    elif data.course_id is not None:
        lead.course_id = data.course_id
    if data.source is not None:
        lead.source = data.source
    if data.note is not None:
        lead.note = data.note.strip()
    if data.clear_assigned:
        lead.assigned_to = None
    elif data.assigned_to is not None:
        lead.assigned_to = data.assigned_to
    if data.clear_trial:
        lead.trial_group_id = None
        lead.trial_date = None
    else:
        if data.trial_group_id is not None:
            lead.trial_group_id = data.trial_group_id
        if data.trial_date is not None:
            lead.trial_date = data.trial_date
    changes = diff(before, _snapshot(lead))
    if changes["after"]:
        _audit(session, principal, "lead.update", lead, changes)
    await session.commit()
    await session.refresh(lead)
    return await _detail(session, lead)


async def set_status(
    session: AsyncSession, principal: Principal, lead_id: uuid.UUID, data: LeadStatusIn
) -> LeadDetail:
    lead = await _get(session, principal, lead_id, lock=True)
    if lead.status == LeadStatus.ENROLLED:
        raise Conflict("LEAD_ENROLLED", "The lead is already a student")
    if lead.status == data.status:
        raise Conflict("LEAD_STATUS_UNCHANGED", "The lead already has this status")
    before = lead.status
    lead.status = data.status
    lost = data.status == "lost"
    lead.lost_reason = data.lost_reason if lost else None
    text = data.lost_reason if lost else data.note
    if lost and data.note:
        text = f"{data.lost_reason}. {data.note}"
    _event(session, lead, principal, "status", from_status=before, to_status=data.status, text=text)
    _audit(session, principal, "lead.status", lead, {"from": before, "to": data.status})
    await session.commit()
    await session.refresh(lead)
    return await _detail(session, lead)


async def add_note(
    session: AsyncSession, principal: Principal, lead_id: uuid.UUID, data: LeadNoteIn
) -> LeadDetail:
    lead = await _get(session, principal, lead_id, lock=True)
    _event(session, lead, principal, "note", text=data.text)
    lead.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(lead)
    return await _detail(session, lead)


async def convert(
    session: AsyncSession, principal: Principal, lead_id: uuid.UUID, data: LeadConvertIn
) -> LeadConverted:
    """Create the student account for the lead, link it, and optionally add it to a group.

    The account is created first (and committed); a failure to join the group is reported
    in `group_error` rather than undoing the account, so staff can retry from the group.
    """
    if not principal.has("student.create"):
        raise Forbidden("PERMISSION_DENIED", "You cannot create students")
    if data.group_id is not None and not principal.has("group.manage_members"):
        raise Forbidden("PERMISSION_DENIED", "You cannot add students to groups")
    lead = await _get(session, principal, lead_id, lock=True)
    if lead.status == LeadStatus.ENROLLED:
        raise Conflict("LEAD_ENROLLED", "The lead is already a student")
    phone = data.phone or lead.phone
    user, generated = await users_service.create_student(
        session,
        principal,
        StudentCreate(
            full_name=data.full_name or lead.full_name,
            phone=phone,
            username=data.username,
            branch_id=lead.branch_id,
        ),
    )
    lead = await _get(session, principal, lead_id, lock=True)
    before = lead.status
    lead.status = LeadStatus.ENROLLED
    lead.student_id = user.id
    lead.lost_reason = None
    _event(session, lead, principal, "status", from_status=before, to_status=LeadStatus.ENROLLED)
    _audit(session, principal, "lead.convert", lead, {"student_id": str(user.id)})
    await session.commit()

    group_error: str | None = None
    if data.group_id is not None:
        try:
            await groups_service.add_member(session, principal, data.group_id, user.id)
        except AppError as e:
            await session.rollback()
            group_error = e.code
    await session.refresh(lead)
    return LeadConverted(
        lead=await _detail(session, lead),
        created=UserCreatedOut(user=UserOut.model_validate(user), generated_password=generated),
        group_error=group_error,
    )
