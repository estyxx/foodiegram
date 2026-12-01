"""add program to exercise log

Revision ID: e5a17c3b9d42
Revises: d4f8b02e6c31
Create Date: 2026-12-01 17:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e5a17c3b9d42"
down_revision: str | Sequence[str] | None = "d4f8b02e6c31"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add exercise_log.program; every existing row came from the back page."""
    op.add_column(
        "exercise_log",
        sa.Column("program", sa.String(), nullable=False, server_default="back"),
    )


def downgrade() -> None:
    """Drop exercise_log.program."""
    op.drop_column("exercise_log", "program")
