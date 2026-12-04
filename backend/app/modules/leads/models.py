"""Leads: people interested in a course, followed from first contact to enrolment.

A lead moves new -> contacted -> trial -> enrolled (or lost at any point, and back). Each
status change and note is kept in lead_events. Enrolling creates the student account
(and optionally adds them to a group) and links it to the lead.
"""

import uuid
from datetime import date
from enum import StrEnum

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CreatedAtMixin, TimestampMixin, UUIDPkMixin


class LeadStatus(StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    TRIAL = "trial"
    ENROLLED = "enrolled"
    LOST = "lost"


class LeadSource(StrEnum):
    INSTAGRAM = "instagram"
    TELEGRAM = "telegram"
    REFERRAL = "referral"
    WALK_IN = "walk_in"
    CALL = "call"
    WEBSITE = "website"
    OTHER = "other"


class Lead(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "leads"
    __table_args__ = (
        CheckConstraint(
            "status IN ('new', 'contacted', 'trial', 'enrolled', 'lost')", name="status"
        ),
        CheckConstraint(
            "source IN ('instagram', 'telegram', 'referral', 'walk_in', 'call', 'website',"
            " 'other')",
            name="source",
        ),
        CheckConstraint("(status = 'enrolled') = (student_id IS NOT NULL)", name="enrolled"),
        Index("ix_leads_branch_status", "branch_id", "status"),
        Index("ix_leads_phone", "phone"),
    )

    full_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(16))
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id"))
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(16), default=LeadStatus.NEW)
    source: Mapped[str] = mapped_column(String(16), default=LeadSource.OTHER)
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    trial_group_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("groups.id", ondelete="SET NULL")
    )
    trial_date: Mapped[date | None] = mapped_column(Date)
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    lost_reason: Mapped[str | None] = mapped_column(String(300))
    student_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), unique=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class LeadEvent(UUIDPkMixin, CreatedAtMixin, Base):
    """History of a lead: creation, status changes and notes (append-only)."""

    __tablename__ = "lead_events"
    __table_args__ = (
        CheckConstraint("kind IN ('created', 'status', 'note')", name="kind"),
        Index("ix_lead_events_lead_created", "lead_id", "created_at"),
    )

    lead_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16))
    from_status: Mapped[str | None] = mapped_column(String(16))
    to_status: Mapped[str | None] = mapped_column(String(16))
    text: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
