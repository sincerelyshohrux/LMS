"""Assignments, versioned submissions and grading (SPEC: Assignments)."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CreatedAtMixin, TimestampMixin, UUIDPkMixin


class SubmissionType(StrEnum):
    FILE = "file"
    TEXT = "text"
    LINK = "link"


class SubmissionStatus(StrEnum):
    SUBMITTED = "submitted"
    RETURNED = "returned"
    GRADED = "graded"


class Assignment(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "assignments"
    __table_args__ = (
        CheckConstraint("max_score > 0 AND max_score <= 1000", name="max_score"),
        CheckConstraint("submission_type IN ('file', 'text', 'link')", name="submission_type"),
        Index("ix_assignments_group_id_deadline", "group_id", "deadline"),
    )

    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"))
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("lessons.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    # Markdown; rendered sanitized (no raw HTML) like lesson content.
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    deadline: Mapped[datetime]
    max_score: Mapped[int]
    submission_type: Mapped[str] = mapped_column(String(8))
    allow_late: Mapped[bool] = mapped_column(default=False, server_default="false")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


class AssignmentAttachment(UUIDPkMixin, CreatedAtMixin, Base):
    __tablename__ = "assignment_attachments"
    __table_args__ = (
        UniqueConstraint("assignment_id", "media_id", name="uq_assignment_attachments_pair"),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assignments.id", ondelete="CASCADE"), index=True
    )
    media_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("media_files.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]


class Submission(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "submissions"
    __table_args__ = (
        UniqueConstraint(
            "assignment_id",
            "student_id",
            "version",
            name="uq_submissions_assignment_student_version",
        ),
        CheckConstraint("version >= 1", name="version"),
        CheckConstraint("status IN ('submitted', 'returned', 'graded')", name="status"),
        CheckConstraint("score IS NULL OR score >= 0", name="score"),
        CheckConstraint(
            "(status = 'graded') = (score IS NOT NULL AND graded_at IS NOT NULL)", name="graded"
        ),
        # The teacher queue: latest submitted versions, oldest first.
        Index("ix_submissions_status_submitted_at", "status", "submitted_at"),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assignments.id", ondelete="CASCADE"), index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    version: Mapped[int]
    text: Mapped[str | None] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(2000))
    submitted_at: Mapped[datetime]
    is_late: Mapped[bool]
    status: Mapped[str] = mapped_column(String(16), default=SubmissionStatus.SUBMITTED)
    score: Mapped[int | None]
    feedback: Mapped[str | None] = mapped_column(Text)
    graded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    graded_at: Mapped[datetime | None]


class SubmissionFile(UUIDPkMixin, CreatedAtMixin, Base):
    __tablename__ = "submission_files"
    __table_args__ = (
        UniqueConstraint("submission_id", "media_id", name="uq_submission_files_pair"),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submissions.id", ondelete="CASCADE"), index=True
    )
    media_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("media_files.id"), index=True)
    position: Mapped[int]
