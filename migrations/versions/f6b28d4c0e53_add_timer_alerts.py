"""add timer alerts

Revision ID: f6b28d4c0e53
Revises: e5a17c3b9d42
Create Date: 2026-12-14 19:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f6b28d4c0e53"
down_revision: str | Sequence[str] | None = "e5a17c3b9d42"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create timer_alerts: pending "timer done" Web Push messages (D63)."""
    op.create_table(
        "timer_alerts",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("endpoint", sa.String(), nullable=False),
        sa.Column("p256dh", sa.String(), nullable=False),
        sa.Column("auth", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("due_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_timer_alerts_due_at", "timer_alerts", ["due_at"])


def downgrade() -> None:
    """Drop timer_alerts."""
    op.drop_index("ix_timer_alerts_due_at", table_name="timer_alerts")
    op.drop_table("timer_alerts")
