"""Coins and rewards

Teachers award coins, students spend them on prizes. Also: the reward_image upload
purpose, and the new permissions granted to existing roles that hold the closest ones
(coin.award with submission.grade, reward.manage with invoice.manage), so centres that
already edited their roles do not have to tick them by hand.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-03 09:22:00.291999
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "center_settings",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_center_settings_updated_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_center_settings")),
    )
    op.create_table(
        "rewards",
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=1000), server_default="", nullable=False),
        sa.Column("image_id", sa.Uuid(), nullable=True),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("stock", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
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
        sa.CheckConstraint("price > 0", name=op.f("ck_rewards_price")),
        sa.CheckConstraint("stock IS NULL OR stock >= 0", name=op.f("ck_rewards_stock")),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_rewards_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["image_id"], ["media_files.id"], name=op.f("fk_rewards_image_id_media_files")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rewards")),
    )
    op.create_table(
        "reward_redemptions",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("reward_id", sa.Uuid(), nullable=False),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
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
            "(status = 'pending') = (decided_at IS NULL)",
            name=op.f("ck_reward_redemptions_decided"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'issued', 'rejected', 'cancelled')",
            name=op.f("ck_reward_redemptions_status"),
        ),
        sa.CheckConstraint("price > 0", name=op.f("ck_reward_redemptions_price")),
        sa.ForeignKeyConstraint(
            ["decided_by"],
            ["users.id"],
            name=op.f("fk_reward_redemptions_decided_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reward_id"], ["rewards.id"], name=op.f("fk_reward_redemptions_reward_id_rewards")
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["users.id"], name=op.f("fk_reward_redemptions_student_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reward_redemptions")),
    )
    op.create_index(
        "ix_reward_redemptions_status_created",
        "reward_redemptions",
        ["status", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_reward_redemptions_student_id", "reward_redemptions", ["student_id"], unique=False
    )
    op.create_table(
        "coin_transactions",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("reason", sa.String(length=16), nullable=True),
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.Column("group_id", sa.Uuid(), nullable=True),
        sa.Column("redemption_id", sa.Uuid(), nullable=True),
        sa.Column("revokes_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(kind = 'award') = (reason IS NOT NULL)",
            name=op.f("ck_coin_transactions_award_has_reason"),
        ),
        sa.CheckConstraint(
            "(kind = 'revoke') = (revokes_id IS NOT NULL)",
            name=op.f("ck_coin_transactions_revoke_target"),
        ),
        sa.CheckConstraint(
            "(kind IN ('award', 'refund')) = (amount > 0)",
            name=op.f("ck_coin_transactions_sign_matches_kind"),
        ),
        sa.CheckConstraint(
            "kind IN ('award', 'revoke', 'redeem', 'refund')",
            name=op.f("ck_coin_transactions_kind"),
        ),
        sa.CheckConstraint(
            "reason IS NULL OR reason IN ('homework', 'attendance', 'activity', 'other')",
            name=op.f("ck_coin_transactions_reason"),
        ),
        sa.CheckConstraint("amount <> 0", name=op.f("ck_coin_transactions_amount")),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_coin_transactions_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["group_id"], ["groups.id"], name=op.f("fk_coin_transactions_group_id_groups")
        ),
        sa.ForeignKeyConstraint(
            ["redemption_id"],
            ["reward_redemptions.id"],
            name=op.f("fk_coin_transactions_redemption_id_reward_redemptions"),
        ),
        sa.ForeignKeyConstraint(
            ["revokes_id"],
            ["coin_transactions.id"],
            name=op.f("fk_coin_transactions_revokes_id_coin_transactions"),
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["users.id"], name=op.f("fk_coin_transactions_student_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_coin_transactions")),
    )
    op.create_index(
        "ix_coin_transactions_group_created",
        "coin_transactions",
        ["group_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_coin_transactions_student_created",
        "coin_transactions",
        ["student_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "uq_coin_transactions_revokes_id", "coin_transactions", ["revokes_id"], unique=True
    )

    op.drop_constraint(op.f("ck_media_files_purpose"), "media_files", type_="check")
    op.create_check_constraint(
        "purpose",
        "media_files",
        "purpose IN ('lesson_video', 'lesson_material', 'assignment_attachment',"
        " 'submission_file', 'reward_image')",
    )
    op.execute(
        "INSERT INTO permissions (code, category, description, is_dangerous) VALUES "
        "('coin.award', 'rewards', 'O''quvchilarga coin berish', false), "
        "('reward.manage', 'rewards', 'Sovg''alar va coin tizimini boshqarish', true) "
        "ON CONFLICT (code) DO NOTHING"
    )
    for new, like in (("coin.award", "submission.grade"), ("reward.manage", "invoice.manage")):
        op.execute(
            "INSERT INTO role_permissions (role_id, permission_code) "
            f"SELECT role_id, '{new}' FROM role_permissions WHERE permission_code = '{like}' "
            "ON CONFLICT DO NOTHING"
        )


def downgrade() -> None:
    op.execute("DELETE FROM permissions WHERE code IN ('coin.award', 'reward.manage')")
    op.drop_index("uq_coin_transactions_revokes_id", table_name="coin_transactions")
    op.drop_index("ix_coin_transactions_student_created", table_name="coin_transactions")
    op.drop_index("ix_coin_transactions_group_created", table_name="coin_transactions")
    op.drop_table("coin_transactions")
    op.drop_index("ix_reward_redemptions_student_id", table_name="reward_redemptions")
    op.drop_index("ix_reward_redemptions_status_created", table_name="reward_redemptions")
    op.drop_table("reward_redemptions")
    op.drop_table("rewards")
    op.drop_table("center_settings")
    op.execute("DELETE FROM media_files WHERE purpose = 'reward_image'")
    op.drop_constraint(op.f("ck_media_files_purpose"), "media_files", type_="check")
    op.create_check_constraint(
        "purpose",
        "media_files",
        "purpose IN ('lesson_video', 'lesson_material', 'assignment_attachment',"
        " 'submission_file')",
    )
