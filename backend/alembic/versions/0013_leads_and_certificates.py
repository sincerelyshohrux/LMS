"""Leads CRM (leads, lead_events) and course certificates; their permissions.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-04 04:05:00.414950
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "certificates",
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("student_name", sa.String(length=200), nullable=False),
        sa.Column("course_title", sa.String(length=200), nullable=False),
        sa.Column("group_name", sa.String(length=120), nullable=False),
        sa.Column("attendance_percent", sa.Float(), nullable=True),
        sa.Column("score_percent", sa.Float(), nullable=True),
        sa.Column("manual", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("issued_by", sa.Uuid(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by", sa.Uuid(), nullable=True),
        sa.Column("revoke_reason", sa.String(length=300), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["group_id"], ["groups.id"], name=op.f("fk_certificates_group_id_groups")
        ),
        sa.ForeignKeyConstraint(
            ["issued_by"],
            ["users.id"],
            name=op.f("fk_certificates_issued_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by"],
            ["users.id"],
            name=op.f("fk_certificates_revoked_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["users.id"], name=op.f("fk_certificates_student_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_certificates")),
        sa.UniqueConstraint("code", name=op.f("uq_certificates_code")),
    )
    op.create_index("ix_certificates_group_id", "certificates", ["group_id"], unique=False)
    op.create_index(
        op.f("ix_certificates_student_id"), "certificates", ["student_id"], unique=False
    )
    op.create_index(
        "uq_certificates_student_group",
        "certificates",
        ["student_id", "group_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_table(
        "leads",
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("phone", sa.String(length=16), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("note", sa.Text(), server_default="", nullable=False),
        sa.Column("trial_group_id", sa.Uuid(), nullable=True),
        sa.Column("trial_date", sa.Date(), nullable=True),
        sa.Column("assigned_to", sa.Uuid(), nullable=True),
        sa.Column("lost_reason", sa.String(length=300), nullable=True),
        sa.Column("student_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(status = 'enrolled') = (student_id IS NOT NULL)", name=op.f("ck_leads_enrolled")
        ),
        sa.CheckConstraint(
            "source IN ('instagram', 'telegram', 'referral', 'walk_in', 'call', 'website',"
            " 'other')",
            name=op.f("ck_leads_source"),
        ),
        sa.CheckConstraint(
            "status IN ('new', 'contacted', 'trial', 'enrolled', 'lost')",
            name=op.f("ck_leads_status"),
        ),
        sa.ForeignKeyConstraint(
            ["assigned_to"],
            ["users.id"],
            name=op.f("fk_leads_assigned_to_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["branches.id"], name=op.f("fk_leads_branch_id_branches")
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_leads_course_id_courses"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_leads_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["users.id"], name=op.f("fk_leads_student_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["trial_group_id"],
            ["groups.id"],
            name=op.f("fk_leads_trial_group_id_groups"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_leads")),
        sa.UniqueConstraint("student_id", name=op.f("uq_leads_student_id")),
    )
    op.create_index("ix_leads_branch_status", "leads", ["branch_id", "status"], unique=False)
    op.create_index("ix_leads_phone", "leads", ["phone"], unique=False)
    op.create_table(
        "lead_events",
        sa.Column("lead_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("from_status", sa.String(length=16), nullable=True),
        sa.Column("to_status", sa.String(length=16), nullable=True),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('created', 'status', 'note')", name=op.f("ck_lead_events_kind")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_lead_events_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["lead_id"], ["leads.id"], name=op.f("fk_lead_events_lead_id_leads"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lead_events")),
    )
    op.create_index(
        "ix_lead_events_lead_created", "lead_events", ["lead_id", "created_at"], unique=False
    )

    op.execute(
        "INSERT INTO permissions (code, category, description, is_dangerous) VALUES "
        "('lead.view', 'leads', 'Lidlarni ko''rish', false), "
        "('lead.manage', 'leads', 'Lidlarni boshqarish va o''quvchiga aylantirish', false), "
        "('certificate.manage', 'certificates', 'Sertifikat berish va bekor qilish', false) "
        "ON CONFLICT (code) DO NOTHING"
    )
    for new, like in (
        ("lead.view", "student.create"),
        ("lead.manage", "student.create"),
        ("certificate.manage", "group.manage"),
    ):
        op.execute(
            "INSERT INTO role_permissions (role_id, permission_code) "
            f"SELECT role_id, '{new}' FROM role_permissions WHERE permission_code = '{like}' "
            "ON CONFLICT DO NOTHING"
        )


def downgrade() -> None:
    op.execute(
        "DELETE FROM permissions WHERE code IN ('lead.view', 'lead.manage', 'certificate.manage')"
    )
    op.drop_index("ix_lead_events_lead_created", table_name="lead_events")
    op.drop_table("lead_events")
    op.drop_index("ix_leads_phone", table_name="leads")
    op.drop_index("ix_leads_branch_status", table_name="leads")
    op.drop_table("leads")
    op.drop_index(
        "uq_certificates_student_group",
        table_name="certificates",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.drop_index(op.f("ix_certificates_student_id"), table_name="certificates")
    op.drop_index("ix_certificates_group_id", table_name="certificates")
    op.drop_table("certificates")
