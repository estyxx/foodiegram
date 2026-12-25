"""add exercise nudges

Revision ID: a7c39e5d1f64
Revises: f6b28d4c0e53
Create Date: 2026-12-25 16:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a7c39e5d1f64"
down_revision: str | Sequence[str] | None = "f6b28d4c0e53"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create exercise_nudges: where and when surprise exercises go (D64)."""
    op.create_table(
        "exercise_nudges",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("endpoint", sa.String(), nullable=False),
        sa.Column("p256dh", sa.String(), nullable=False),
        sa.Column("auth", sa.String(), nullable=False),
        sa.Column("time_zone", sa.String(), nullable=False),
        sa.Column("first_hour", sa.Integer(), nullable=False),
        sa.Column("last_hour", sa.Integer(), nullable=False),
        sa.Column("next_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    """Drop exercise_nudges."""
    op.drop_table("exercise_nudges")
