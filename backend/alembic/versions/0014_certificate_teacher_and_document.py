"""Certificates: teacher name snapshot and the centre's licence picture uploads.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-04 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BEFORE = (
    "purpose IN ('lesson_video', 'lesson_material', 'assignment_attachment',"
    " 'submission_file', 'reward_image')"
)
_AFTER = (
    "purpose IN ('lesson_video', 'lesson_material', 'assignment_attachment',"
    " 'submission_file', 'reward_image', 'certificate_image')"
)


def upgrade() -> None:
    op.add_column("certificates", sa.Column("teacher_name", sa.String(length=200), nullable=True))
    # Existing certificates take the name of their group's current teacher.
    op.execute(
        "UPDATE certificates c SET teacher_name = u.full_name "
        "FROM groups g JOIN users u ON u.id = g.teacher_id WHERE g.id = c.group_id"
    )
    op.drop_constraint(op.f("ck_media_files_purpose"), "media_files", type_="check")
    op.create_check_constraint("purpose", "media_files", _AFTER)


def downgrade() -> None:
    op.execute("DELETE FROM center_settings WHERE key = 'certificate_document'")
    op.execute("DELETE FROM media_files WHERE purpose = 'certificate_image'")
    op.drop_constraint(op.f("ck_media_files_purpose"), "media_files", type_="check")
    op.create_check_constraint("purpose", "media_files", _BEFORE)
    op.drop_column("certificates", "teacher_name")
