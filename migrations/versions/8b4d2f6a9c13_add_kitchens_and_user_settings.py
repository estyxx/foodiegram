"""add kitchens and user settings

Revision ID: 8b4d2f6a9c13
Revises: 5c2e8a1f4b7d
Create Date: 2026-11-30 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel

from alembic import op

revision: str = "8b4d2f6a9c13"
down_revision: str | Sequence[str] | None = "5c2e8a1f4b7d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add kitchens and user_settings; every existing pantry item goes to Home."""
    op.create_table(
        "kitchens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("is_home", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.execute("INSERT INTO kitchens (name, is_home) VALUES ('Home', TRUE)")
    op.create_table(
        "user_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("current_kitchen_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["current_kitchen_id"], ["kitchens.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.add_column("pantry_items", sa.Column("kitchen_id", sa.Integer(), nullable=True))
    op.execute(
        "UPDATE pantry_items SET kitchen_id = (SELECT id FROM kitchens WHERE is_home)",
    )
    op.alter_column("pantry_items", "kitchen_id", nullable=False)
    op.create_foreign_key(None, "pantry_items", "kitchens", ["kitchen_id"], ["id"])


def downgrade() -> None:
    """Drop kitchens and user_settings; pantry items lose their kitchen."""
    op.drop_constraint("pantry_items_kitchen_id_fkey", "pantry_items", type_="foreignkey")
    op.drop_column("pantry_items", "kitchen_id")
    op.drop_table("user_settings")
    op.drop_table("kitchens")
