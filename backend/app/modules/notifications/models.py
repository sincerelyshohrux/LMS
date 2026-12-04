"""In-app notifications: short messages for one user, read in the bell menu.

The text is not stored. A row keeps a `kind` and the values to fill in (`data`), and the
frontend renders them in the reader's language. Rows are deleted after
NOTIFICATION_RETENTION_DAYS by the worker.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CreatedAtMixin, UUIDPkMixin


class NotificationKind:
    LESSON_RELEASED = "lesson.released"
    SUBMISSION_NEW = "submission.new"
    SUBMISSION_GRADED = "submission.graded"
    SUBMISSION_RETURNED = "submission.returned"
    COIN_AWARDED = "coin.awarded"
    REDEMPTION_NEW = "redemption.new"
    REWARD_ISSUED = "reward.issued"
    REWARD_REJECTED = "reward.rejected"
    INVOICE_DUE = "invoice.due"
    CERTIFICATE_ISSUED = "certificate.issued"


class Notification(UUIDPkMixin, CreatedAtMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index(
            "ix_notifications_user_unread",
            "user_id",
            postgresql_where=text("read_at IS NULL"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))
    data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    # In-app path to open (an opaque-id route, never names in the URL).
    link: Mapped[str | None] = mapped_column(String(255))
    read_at: Mapped[datetime | None]
