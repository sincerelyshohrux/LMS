"""Uploaded files (SPEC: Media). Bytes live in object storage; the database keeps metadata."""

import uuid
from enum import StrEnum

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CreatedAtMixin, TimestampMixin, UUIDPkMixin


class MediaStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


class MediaPurpose(StrEnum):
    LESSON_VIDEO = "lesson_video"
    LESSON_MATERIAL = "lesson_material"
    ASSIGNMENT_ATTACHMENT = "assignment_attachment"
    SUBMISSION_FILE = "submission_file"


class MediaFile(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "media_files"
    __table_args__ = (
        CheckConstraint("size > 0", name="size_positive"),
        CheckConstraint("status IN ('pending', 'ready', 'failed')", name="status"),
        CheckConstraint(
            "purpose IN ('lesson_video', 'lesson_material', 'assignment_attachment',"
            " 'submission_file')",
            name="purpose",
        ),
        # The cleanup job scans old pending uploads.
        Index("ix_media_files_status_created_at", "status", "created_at"),
    )

    # Random object key: never derived from the file name or the uploader.
    key: Mapped[str] = mapped_column(String(64), unique=True)
    original_name: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(127))
    size: Mapped[int] = mapped_column(BigInteger)
    purpose: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default=MediaStatus.PENDING)
    # Set only for multipart uploads, until they are completed or aborted.
    upload_id: Mapped[str | None] = mapped_column(String(1024))
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


class LessonMaterial(UUIDPkMixin, CreatedAtMixin, Base):
    __tablename__ = "lesson_materials"
    __table_args__ = (UniqueConstraint("lesson_id", "media_id", name="uq_lesson_materials_pair"),)

    lesson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), index=True
    )
    media_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("media_files.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
