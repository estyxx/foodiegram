"""add running_low to pantry items

Revision ID: d4f8b02e6c31
Revises: c3e7a91d5b20
Create Date: 2026-11-30 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d4f8b02e6c31"
down_revision: str | Sequence[str] | None = "c3e7a91d5b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add pantry_items.running_low; nothing is low until the person says so."""
    op.add_column(
        "pantry_items",
        sa.Column(
            "running_low", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )


def downgrade() -> None:
    """Drop pantry_items.running_low."""
    op.drop_column("pantry_items", "running_low")
