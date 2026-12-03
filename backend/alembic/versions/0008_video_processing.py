"""video processing

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-03 04:20:39.931602
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("media_files", sa.Column("video_status", sa.String(length=16), nullable=True))
    op.add_column(
        "media_files", sa.Column("video_attempts", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column(
        "media_files", sa.Column("video_started_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("media_files", sa.Column("video_error", sa.String(length=255), nullable=True))
    op.add_column(
        "media_files",
        sa.Column("hls_renditions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("media_files", sa.Column("thumbnail_key", sa.String(length=128), nullable=True))
    op.add_column("media_files", sa.Column("duration_seconds", sa.Float(), nullable=True))
    op.create_check_constraint(
        op.f("ck_media_files_video_status"),
        "media_files",
        "video_status IN ('queued', 'processing', 'done', 'failed')",
    )
    op.create_check_constraint(
        op.f("ck_media_files_video_attempts"), "media_files", "video_attempts >= 0"
    )
    # Videos uploaded before this phase are transcoded by the sweeper too.
    op.execute(
        "UPDATE media_files SET video_status = 'queued'"
        " WHERE purpose = 'lesson_video' AND status = 'ready'"
    )
    op.create_index(
        "ix_media_files_video_pending",
        "media_files",
        ["video_status", "updated_at"],
        unique=False,
        postgresql_where=sa.text("video_status IN ('queued', 'processing')"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_media_files_video_pending",
        table_name="media_files",
        postgresql_where=sa.text("video_status IN ('queued', 'processing')"),
    )
    op.drop_constraint(op.f("ck_media_files_video_attempts"), "media_files", type_="check")
    op.drop_constraint(op.f("ck_media_files_video_status"), "media_files", type_="check")
    op.drop_column("media_files", "duration_seconds")
    op.drop_column("media_files", "thumbnail_key")
    op.drop_column("media_files", "hls_renditions")
    op.drop_column("media_files", "video_error")
    op.drop_column("media_files", "video_started_at")
    op.drop_column("media_files", "video_attempts")
    op.drop_column("media_files", "video_status")
