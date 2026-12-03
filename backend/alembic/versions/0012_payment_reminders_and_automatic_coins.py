"""Payment reminders and automatic coins.

- invoices.reminded_at: when the student was last reminded to pay the invoice.
- coin_transactions.source: what earned an automatic award (one live award per source).
- A new coin reason, "quiz", for automatic quiz coins.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-03 14:38:39.006557
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_REASONS = "reason IS NULL OR reason IN ('homework', 'attendance', 'activity', 'other')"
NEW_REASONS = "reason IS NULL OR reason IN ('homework', 'attendance', 'activity', 'quiz', 'other')"


def upgrade() -> None:
    op.add_column("coin_transactions", sa.Column("source", sa.String(length=100), nullable=True))
    op.create_index(
        "ix_coin_transactions_source",
        "coin_transactions",
        ["source"],
        unique=False,
        postgresql_where=sa.text("source IS NOT NULL"),
    )
    op.drop_constraint(op.f("ck_coin_transactions_reason"), "coin_transactions", type_="check")
    op.create_check_constraint("reason", "coin_transactions", NEW_REASONS)
    op.add_column("invoices", sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("invoices", "reminded_at")
    op.execute("UPDATE coin_transactions SET reason = 'other' WHERE reason = 'quiz'")
    op.drop_constraint(op.f("ck_coin_transactions_reason"), "coin_transactions", type_="check")
    op.create_check_constraint("reason", "coin_transactions", OLD_REASONS)
    op.drop_index(
        "ix_coin_transactions_source",
        table_name="coin_transactions",
        postgresql_where=sa.text("source IS NOT NULL"),
    )
    op.drop_column("coin_transactions", "source")
