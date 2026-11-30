"""add food_group to pantry items

Revision ID: c3e7a91d5b20
Revises: 8b4d2f6a9c13
Create Date: 2026-11-30 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from dispensa.domain.food_groups import guess_food_group

revision: str = "c3e7a91d5b20"
down_revision: str | Sequence[str] | None = "8b4d2f6a9c13"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add pantry_items.food_group, guessed from each existing item's name (D59)."""
    op.add_column(
        "pantry_items",
        sa.Column("food_group", sa.String(), nullable=True, server_default="unknown"),
    )
    connection = op.get_bind()
    rows = connection.execute(sa.text("SELECT id, name FROM pantry_items")).fetchall()
    for item_id, name in rows:
        connection.execute(
            sa.text("UPDATE pantry_items SET food_group = :g WHERE id = :i"),
            {"g": guess_food_group(name).value, "i": item_id},
        )
    op.alter_column("pantry_items", "food_group", nullable=False)


def downgrade() -> None:
    """Drop pantry_items.food_group."""
    op.drop_column("pantry_items", "food_group")
