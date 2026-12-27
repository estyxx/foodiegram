from typing import TYPE_CHECKING

from sqlmodel import col, select

from dispensa.domain.food_log import FoodEntry, RecipeCalories
from dispensa.storage._tables import FoodLogRow, RecipeCaloriesRow
from dispensa.storage.db import get_session

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence
    from datetime import date

    from sqlalchemy import Engine


def _to_entry(row: FoodLogRow) -> FoodEntry:
    """Map a food-log row to the domain model."""
    return FoodEntry.model_validate(
        {
            "id": row.id,
            "day": row.day,
            "meal": row.meal,
            "name": row.name,
            "portions": row.portions,
            "kcal_per_portion": row.kcal_per_portion,
            "is_estimate": row.is_estimate,
            "recipe_code": row.recipe_code,
        },
    )


def _fill(row: FoodLogRow, entry: FoodEntry) -> None:
    """Copy every user-editable field of entry onto row."""
    row.day = entry.day
    row.meal = entry.meal.value
    row.name = entry.name
    row.portions = entry.portions
    row.kcal_per_portion = entry.kcal_per_portion
    row.is_estimate = entry.is_estimate
    row.recipe_code = entry.recipe_code


class FoodLogRepository:
    """Store for what was eaten, and what one portion of a recipe counts."""

    def __init__(self, engine: Engine) -> None:
        """Bind the repository to a database engine."""
        self._engine = engine

    def add_all(self, entries: Sequence[FoodEntry]) -> list[FoodEntry]:
        """Insert entries in one transaction and return them with their ids."""
        with get_session(self._engine) as session:
            rows = [
                FoodLogRow(
                    day=entry.day,
                    meal=entry.meal.value,
                    name=entry.name,
                    portions=entry.portions,
                    kcal_per_portion=entry.kcal_per_portion,
                    is_estimate=entry.is_estimate,
                    recipe_code=entry.recipe_code,
                )
                for entry in entries
            ]
            session.add_all(rows)
            session.commit()
            return [_to_entry(row) for row in rows]

    def list_between(self, *, start: date, end: date) -> list[FoodEntry]:
        """Return entries with start <= day <= end, in the order they were logged."""
        with get_session(self._engine) as session:
            rows = session.exec(
                select(FoodLogRow)
                .where(col(FoodLogRow.day) >= start, col(FoodLogRow.day) <= end)
                .order_by(col(FoodLogRow.day), col(FoodLogRow.id)),
            ).all()
            return [_to_entry(row) for row in rows]

    def get_many(self, entry_ids: Sequence[int]) -> dict[int, FoodEntry]:
        """Return the stored entries among entry_ids, by id."""
        with get_session(self._engine) as session:
            rows = session.exec(
                select(FoodLogRow).where(col(FoodLogRow.id).in_(entry_ids)),
            ).all()
            return {row.id: _to_entry(row) for row in rows if row.id is not None}

    def recipe_calories(self, codes: Collection[str]) -> dict[str, RecipeCalories]:
        """Return the known calories among these recipes, by code."""
        with get_session(self._engine) as session:
            rows = session.exec(
                select(RecipeCaloriesRow).where(
                    col(RecipeCaloriesRow.recipe_code).in_(codes),
                ),
            ).all()
            return {
                row.recipe_code: RecipeCalories(
                    recipe_code=row.recipe_code,
                    kcal_per_portion=row.kcal_per_portion,
                    is_estimate=row.is_estimate,
                )
                for row in rows
            }

    def save_recipe_calories(self, recipes: Sequence[RecipeCalories]) -> None:
        """Store each recipe's calories, replacing what it had."""
        with get_session(self._engine) as session:
            for recipe in recipes:
                session.merge(
                    RecipeCaloriesRow(
                        recipe_code=recipe.recipe_code,
                        kcal_per_portion=recipe.kcal_per_portion,
                        is_estimate=recipe.is_estimate,
                    ),
                )
            session.commit()

    def update_all(self, entries: Sequence[FoodEntry]) -> None:
        """Replace the stored fields of each entry, by id, in one transaction."""
        with get_session(self._engine) as session:
            for entry in entries:
                row = session.get(FoodLogRow, entry.id)
                if row is not None:
                    _fill(row, entry)
                    session.add(row)
            session.commit()

    def delete_all(self, entry_ids: Sequence[int]) -> None:
        """Delete the entries with these ids in one transaction."""
        with get_session(self._engine) as session:
            for row in session.exec(
                select(FoodLogRow).where(col(FoodLogRow.id).in_(entry_ids)),
            ).all():
                session.delete(row)
            session.commit()
