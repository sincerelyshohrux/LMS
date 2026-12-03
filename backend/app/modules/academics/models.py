"""Courses, modules, lessons, groups, membership, lesson releases and progress (SPEC: Academics).

Courses are global (shared by all branches); groups belong to a branch.
"""

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, CreatedAtMixin, TimestampMixin, UUIDPkMixin


class GroupStatus(StrEnum):
    PLANNED = "planned"
    ACTIVE = "active"
    FINISHED = "finished"
    ARCHIVED = "archived"


# Groups that still run: their teacher cannot be deactivated or moved, members can be added.
OPEN_GROUP_STATUSES = (GroupStatus.PLANNED.value, GroupStatus.ACTIVE.value)


class MembershipStatus(StrEnum):
    ACTIVE = "active"
    FROZEN = "frozen"
    LEFT = "left"


class Course(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "courses"
    __table_args__ = (
        CheckConstraint(
            "duration_months IS NULL OR duration_months BETWEEN 1 AND 60", name="duration"
        ),
    )

    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    duration_months: Mapped[int | None] = mapped_column(SmallInteger)
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)

    modules: Mapped[list["CourseModule"]] = relationship(
        back_populates="course",
        order_by="CourseModule.position",
        cascade="all, delete-orphan",
    )


class CourseModule(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "course_modules"
    __table_args__ = (
        # Deferred so a reorder can swap positions inside one transaction.
        UniqueConstraint(
            "course_id",
            "position",
            name="uq_course_modules_course_id_position",
            deferrable=True,
            initially="DEFERRED",
        ),
    )

    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    position: Mapped[int]

    course: Mapped[Course] = relationship(back_populates="modules")
    lessons: Mapped[list["Lesson"]] = relationship(
        back_populates="module", order_by="Lesson.position", cascade="all, delete-orphan"
    )


class Lesson(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "lessons"
    __table_args__ = (
        UniqueConstraint(
            "module_id",
            "position",
            name="uq_lessons_module_id_position",
            deferrable=True,
            initially="DEFERRED",
        ),
    )

    module_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_modules.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    # Markdown; the frontend renders it sanitized (no raw HTML) - SPEC FIX-21.
    content: Mapped[str] = mapped_column(Text, default="", server_default="")
    position: Mapped[int]
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    video_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media_files.id", ondelete="SET NULL"), index=True
    )

    module: Mapped[CourseModule] = relationship(back_populates="lessons")


class Group(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "groups"
    __table_args__ = (
        UniqueConstraint("branch_id", "name", name="uq_groups_branch_id_name"),
        CheckConstraint("status IN ('planned', 'active', 'finished', 'archived')", name="status"),
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="dates"),
        CheckConstraint("monthly_fee >= 0", name="monthly_fee"),
        Index("ix_groups_teacher_id_status", "teacher_id", "status"),
    )

    name: Mapped[str] = mapped_column(String(64))
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id"), index=True)
    teacher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id"), index=True)
    # [{"weekday": 1-7, "start_time": "HH:MM", "duration_minutes": int}], local Tashkent time.
    schedule: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default=GroupStatus.PLANNED.value)
    # Whole so'm per month; 0 = free. Invoices copy it, so later changes never rewrite them.
    monthly_fee: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    # Classroom name, free text within the branch ("101", "Katta zal"); used for clash checks.
    room: Mapped[str | None] = mapped_column(String(64))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)


class GroupStudent(UUIDPkMixin, TimestampMixin, Base):
    """Membership history. Never hard-deleted; rejoining creates a new row (SPEC FIX-24)."""

    __tablename__ = "group_students"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'frozen', 'left')", name="status"),
        CheckConstraint("(status = 'left') = (left_at IS NOT NULL)", name="left_at"),
        Index(
            "uq_group_students_current",
            "group_id",
            "student_id",
            unique=True,
            postgresql_where=text("status <> 'left'"),
        ),
    )

    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("groups.id"), index=True)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    joined_at: Mapped[datetime] = mapped_column(server_default=func.now())
    left_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(16), default=MembershipStatus.ACTIVE.value)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class LessonRelease(UUIDPkMixin, Base):
    __tablename__ = "lesson_releases"
    __table_args__ = (
        UniqueConstraint("group_id", "lesson_id", name="uq_lesson_releases_group_lesson"),
    )

    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("groups.id"), index=True)
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lessons.id"), index=True)
    released_at: Mapped[datetime] = mapped_column(server_default=func.now())
    released_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class LessonProgress(UUIDPkMixin, CreatedAtMixin, Base):
    __tablename__ = "lesson_progress"
    __table_args__ = (
        UniqueConstraint("student_id", "lesson_id", name="uq_lesson_progress_student_lesson"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lessons.id"), index=True)
    completed_at: Mapped[datetime] = mapped_column(server_default=func.now())
