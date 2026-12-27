from datetime import date
from typing import TYPE_CHECKING

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, ValidationError

from dispensa.app.food_log import planned_week
from dispensa.deps import DepsDep

if TYPE_CHECKING:
    from dispensa.domain.food_log import DishCalories, PlannedDay

router = APIRouter(prefix="/api/food-log")


# Here and not in api_models: that file is already past the size to split (D48).
class FoodEntryOut(BaseModel):
    """One food in API responses, with its calories worked out."""

    model_config = ConfigDict(frozen=True)

    id: int | None
    meal: str
    name: str
    portions: float
    kcal: int
    is_estimate: bool
    recipe_code: str | None


class DishCaloriesOut(BaseModel):
    """A planned dish: calories eaten, or one portion's while it is to come."""

    model_config = ConfigDict(frozen=True)

    meal_id: int | None
    kcal: int
    is_estimate: bool
    is_eaten: bool


class PlannedDayOut(BaseModel):
    """One day of the plan with its sums; the page does no arithmetic of its own."""

    model_config = ConfigDict(frozen=True)

    day: date
    eaten_kcal: int
    planned_kcal: int
    target_kcal: int | None
    left_kcal: int | None
    # Dishes to come that nobody has counted, so the sums are missing them.
    uncounted_dishes: int
    dishes: list[DishCaloriesOut]
    # Food that was not on the plan; planned dishes are under `dishes`.
    extras: list[FoodEntryOut]


def _dish_out(dish: DishCalories) -> DishCaloriesOut | None:
    """Shape a planned dish, or None when it has no calories to show."""
    if dish.eaten_as is not None:
        return DishCaloriesOut(
            meal_id=dish.dish.id,
            kcal=dish.eaten_as.kcal,
            is_estimate=dish.eaten_as.is_estimate,
            is_eaten=True,
        )
    if dish.recipe is None:
        return None
    return DishCaloriesOut(
        meal_id=dish.dish.id,
        kcal=dish.recipe.kcal_per_portion,
        is_estimate=dish.recipe.is_estimate,
        is_eaten=False,
    )


def _to_out(day: PlannedDay) -> PlannedDayOut:
    """Shape a domain day into its API response."""
    on_plan = {dish.eaten_as.id for dish in day.dishes if dish.eaten_as is not None}
    return PlannedDayOut(
        day=day.eaten.day,
        eaten_kcal=day.eaten.total,
        planned_kcal=day.planned,
        target_kcal=day.eaten.target,
        left_kcal=day.left,
        uncounted_dishes=sum(dish.recipe is None for dish in day.to_come),
        dishes=[out for dish in day.dishes if (out := _dish_out(dish)) is not None],
        extras=[
            FoodEntryOut(
                id=entry.id,
                meal=entry.meal.value,
                name=entry.name,
                portions=entry.portions,
                kcal=entry.kcal,
                is_estimate=entry.is_estimate,
                recipe_code=entry.recipe_code,
            )
            for entry in day.eaten.entries
            if entry.id not in on_plan
        ],
    )


@router.get("/{week_start}")
async def get_food_week(
    week_start: date, today: date, deps: DepsDep
) -> list[PlannedDayOut]:
    """Return a plan week's calories; today is the caller's local day."""
    try:
        week = planned_week(
            week_start,
            today=today,
            food_log=deps.food_log,
            plans=deps.plans,
            settings=deps.settings,
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=422, detail="week_start must be a Monday"
        ) from exc
    return [_to_out(day) for day in week]
