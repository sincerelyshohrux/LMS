"""Attendance: one session per group per day, one mark per student (SPEC: Attendance)."""

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, Date, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CreatedAtMixin, TimestampMixin, UUIDPkMixin


class AttendanceStatus(StrEnum):
    PRESENT = "present"
    ABSENT = "absent"
    LATE = "late"
    EXCUSED = "excused"


class AttendanceSession(UUIDPkMixin, CreatedAtMixin, Base):
    """A held lesson. Extra lessons outside the schedule are allowed."""

    __tablename__ = "attendance_sessions"
    __table_args__ = (
        UniqueConstraint("group_id", "session_date", name="uq_attendance_sessions_group_date"),
    )

    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"))
    session_date: Mapped[date] = mapped_column(Date)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class AttendanceMark(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "attendance_marks"
    __table_args__ = (
        UniqueConstraint("session_id", "student_id", name="uq_attendance_marks_session_student"),
        CheckConstraint("status IN ('present', 'absent', 'late', 'excused')", name="status"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("attendance_sessions.id", ondelete="CASCADE")
    )
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(8))
    marked_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    marked_at: Mapped[datetime] = mapped_column(server_default=func.now())
