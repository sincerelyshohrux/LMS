"""Monthly fees: one invoice per student, group and month; payments against invoices.

Money is stored as whole so'm in BIGINT. Nothing financial is ever deleted: invoices are
cancelled and payments voided, each with who, when and why.
"""

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPkMixin


class PaymentMethod(StrEnum):
    CASH = "cash"
    CARD = "card"
    TRANSFER = "transfer"


class Invoice(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        # One live invoice per student, group and month; a cancelled one may be re-issued.
        Index(
            "uq_invoices_student_group_period",
            "student_id",
            "group_id",
            "period",
            unique=True,
            postgresql_where=text("cancelled_at IS NULL"),
        ),
        CheckConstraint("EXTRACT(DAY FROM period) = 1", name="period_first_day"),
        CheckConstraint("amount >= 0", name="amount"),
        CheckConstraint("discount >= 0 AND discount <= amount", name="discount"),
        CheckConstraint("(cancelled_at IS NULL) = (cancel_reason IS NULL)", name="cancelled"),
        Index("ix_invoices_group_id_period", "group_id", "period"),
        Index("ix_invoices_period", "period"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("groups.id"))
    # First day of the billed month.
    period: Mapped[date] = mapped_column(Date)
    # The group's monthly fee when the invoice was issued.
    amount: Mapped[int] = mapped_column(BigInteger)
    discount: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    note: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    cancelled_at: Mapped[datetime | None]
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    # When the student was last reminded to pay it (see reminders.py).
    reminded_at: Mapped[datetime | None]


class Payment(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount"),
        CheckConstraint("method IN ('cash', 'card', 'transfer')", name="method"),
        CheckConstraint("(voided_at IS NULL) = (void_reason IS NULL)", name="voided"),
        Index("ix_payments_paid_at", "paid_at"),
    )

    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id"), index=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    method: Mapped[str] = mapped_column(String(16))
    paid_at: Mapped[datetime]
    received_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    note: Mapped[str | None] = mapped_column(Text)
    voided_at: Mapped[datetime | None]
    voided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    void_reason: Mapped[str | None] = mapped_column(String(500))
