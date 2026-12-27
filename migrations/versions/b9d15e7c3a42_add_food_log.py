"""add food log and daily calorie target

Revision ID: b9d15e7c3a42
Revises: a7c39e5d1f64
Create Date: 2026-12-27 14:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b9d15e7c3a42"
down_revision: str | Sequence[str] | None = "a7c39e5d1f64"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create food_log and recipe_calories, and a daily calorie target (D67)."""
    op.create_table(
        "food_log",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("meal", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("portions", sa.Float(), nullable=False),
        sa.Column("kcal_per_portion", sa.Integer(), nullable=False),
        sa.Column("is_estimate", sa.Boolean(), nullable=False),
        sa.Column("recipe_code", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_food_log_day", "food_log", ["day"])
    op.create_table(
        "recipe_calories",
        sa.Column("recipe_code", sa.String(), nullable=False),
        sa.Column("kcal_per_portion", sa.Integer(), nullable=False),
        sa.Column("is_estimate", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["recipe_code"], ["recipes.code"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("recipe_code"),
    )
    op.add_column(
        "user_settings",
        sa.Column("daily_kcal_target", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    """Drop the target, recipe_calories and food_log."""
    op.drop_column("user_settings", "daily_kcal_target")
    op.drop_table("recipe_calories")
    op.drop_index("ix_food_log_day", table_name="food_log")
    op.drop_table("food_log")
