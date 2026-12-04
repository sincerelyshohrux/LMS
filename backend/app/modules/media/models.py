"""Uploaded files (SPEC: Media). Bytes live in object storage; the database keeps metadata."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CreatedAtMixin, TimestampMixin, UUIDPkMixin


class MediaStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


class VideoStatus(StrEnum):
    """HLS processing of a lesson video. The original file plays while this is not done."""

    QUEUED = "queued"
    PROCESSING = "processing"
    DONE = "done"
    FAILED = "failed"


class MediaPurpose(StrEnum):
    LESSON_VIDEO = "lesson_video"
    LESSON_MATERIAL = "lesson_material"
    ASSIGNMENT_ATTACHMENT = "assignment_attachment"
    SUBMISSION_FILE = "submission_file"
    REWARD_IMAGE = "reward_image"
    CERTIFICATE_IMAGE = "certificate_image"


class MediaFile(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "media_files"
    __table_args__ = (
        CheckConstraint("size > 0", name="size_positive"),
        CheckConstraint("status IN ('pending', 'ready', 'failed')", name="status"),
        CheckConstraint(
            "purpose IN ('lesson_video', 'lesson_material', 'assignment_attachment',"
            " 'submission_file', 'reward_image', 'certificate_image')",
            name="purpose",
        ),
        CheckConstraint(
            "video_status IN ('queued', 'processing', 'done', 'failed')", name="video_status"
        ),
        CheckConstraint("video_attempts >= 0", name="video_attempts"),
        # The cleanup job scans old pending uploads.
        Index("ix_media_files_status_created_at", "status", "created_at"),
        # The video sweeper looks only at unfinished work.
        Index(
            "ix_media_files_video_pending",
            "video_status",
            "updated_at",
            postgresql_where=text("video_status IN ('queued', 'processing')"),
        ),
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

    # Lesson videos only: HLS renditions under `hls/<key>/` and a poster image.
    video_status: Mapped[str | None] = mapped_column(String(16))
    video_attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    video_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    video_error: Mapped[str | None] = mapped_column(String(255))
    # [{"name": "720p", "width": 1280, "height": 720, "bandwidth": 2928000}, ...]
    hls_renditions: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    thumbnail_key: Mapped[str | None] = mapped_column(String(128))
    duration_seconds: Mapped[float | None] = mapped_column(Float)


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
