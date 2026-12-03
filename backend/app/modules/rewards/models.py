"""Coins and rewards: teachers award coins, students spend them on prizes staff publish.

- The whole feature is off until staff with reward.manage switch it on (center_settings).
- Coin balances are never stored: they are the sum of an append-only ledger
  (coin_transactions). Corrections are new rows (a revoke, a refund), never edits.
- A redemption takes the coins (and one item of stock) at once and waits for staff to hand
  the prize over (issued) or turn it down (rejected, coins and stock come back). A student
  may cancel a pending request the same way.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CreatedAtMixin, TimestampMixin, UUIDPkMixin


class CenterSetting(Base):
    """Centre-wide switches set from the UI, as key -> JSON value."""

    __tablename__ = "center_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class CoinKind(StrEnum):
    AWARD = "award"  # a teacher rewards a student (+)
    REVOKE = "revoke"  # an award taken back (-)
    REDEEM = "redeem"  # spent on a prize (-)
    REFUND = "refund"  # a request rejected or cancelled (+)


class CoinReason(StrEnum):
    HOMEWORK = "homework"
    ATTENDANCE = "attendance"
    ACTIVITY = "activity"
    QUIZ = "quiz"  # automatic quiz coins only
    OTHER = "other"


class CoinTransaction(UUIDPkMixin, CreatedAtMixin, Base):
    __tablename__ = "coin_transactions"
    __table_args__ = (
        CheckConstraint("amount <> 0", name="amount"),
        CheckConstraint("kind IN ('award', 'revoke', 'redeem', 'refund')", name="kind"),
        CheckConstraint("(kind IN ('award', 'refund')) = (amount > 0)", name="sign_matches_kind"),
        CheckConstraint(
            "reason IS NULL OR reason IN ('homework', 'attendance', 'activity', 'quiz', 'other')",
            name="reason",
        ),
        CheckConstraint("(kind = 'award') = (reason IS NOT NULL)", name="award_has_reason"),
        CheckConstraint("(kind = 'revoke') = (revokes_id IS NOT NULL)", name="revoke_target"),
        Index("ix_coin_transactions_student_created", "student_id", "created_at"),
        Index("ix_coin_transactions_group_created", "group_id", "created_at"),
        # An award can be revoked once.
        Index("uq_coin_transactions_revokes_id", "revokes_id", unique=True),
        Index(
            "ix_coin_transactions_source",
            "source",
            postgresql_where=text("source IS NOT NULL"),
        ),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    amount: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str | None] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(String(300))
    group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("groups.id"))
    redemption_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("reward_redemptions.id"))
    revokes_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("coin_transactions.id"))
    # Automatic awards only: what earned them, e.g. "att:<session>:<student>" (see auto.py).
    source: Mapped[str | None] = mapped_column(String(100))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class Reward(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "rewards"
    __table_args__ = (
        CheckConstraint("price > 0", name="price"),
        CheckConstraint("stock IS NULL OR stock >= 0", name="stock"),
    )

    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(1000), default="", server_default="")
    image_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("media_files.id"))
    price: Mapped[int] = mapped_column(Integer)
    # NULL = unlimited.
    stock: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class RedemptionStatus(StrEnum):
    PENDING = "pending"
    ISSUED = "issued"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class Redemption(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "reward_redemptions"
    __table_args__ = (
        CheckConstraint("price > 0", name="price"),
        CheckConstraint("status IN ('pending', 'issued', 'rejected', 'cancelled')", name="status"),
        CheckConstraint("(status = 'pending') = (decided_at IS NULL)", name="decided"),
        Index("ix_reward_redemptions_status_created", "status", "created_at"),
        Index("ix_reward_redemptions_student_id", "student_id"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reward_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rewards.id"))
    # The price when requested; later price changes do not touch it.
    price: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default=RedemptionStatus.PENDING)
    note: Mapped[str | None] = mapped_column(String(300))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    decided_at: Mapped[datetime | None]
