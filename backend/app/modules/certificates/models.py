"""Course completion certificates.

A certificate is issued to a member of a group who met the centre's rules (attendance and
average result), or by hand regardless of them. It keeps a snapshot of the names it was
issued with, and a short random code anyone can check at the public verify endpoint.
Certificates are never deleted: a mistaken one is revoked with a reason.
"""

import uuid
from datetime import datetime

from sqlalchemy import Float, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UUIDPkMixin


class Certificate(UUIDPkMixin, Base):
    __tablename__ = "certificates"
    __table_args__ = (
        # One valid certificate per student and group; a revoked one may be issued again.
        Index(
            "uq_certificates_student_group",
            "student_id",
            "group_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index("ix_certificates_group_id", "group_id"),
    )

    code: Mapped[str] = mapped_column(String(16), unique=True)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("groups.id"))
    student_name: Mapped[str] = mapped_column(String(200))
    course_title: Mapped[str] = mapped_column(String(200))
    group_name: Mapped[str] = mapped_column(String(120))
    # The group's teacher when issued (older certificates have none).
    teacher_name: Mapped[str | None] = mapped_column(String(200))
    attendance_percent: Mapped[float | None] = mapped_column(Float)
    score_percent: Mapped[float | None] = mapped_column(Float)
    # True when issued although the rules were not met.
    manual: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    issued_at: Mapped[datetime]
    issued_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    revoked_at: Mapped[datetime | None]
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    revoke_reason: Mapped[str | None] = mapped_column(String(300))
