from datetime import date
from typing import TYPE_CHECKING

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from dispensa.app.food_log import calorie_day
from dispensa.deps import DepsDep

if TYPE_CHECKING:
    from dispensa.domain.food_log import CalorieDay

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


class CalorieDayOut(BaseModel):
    """One day's food and sums in API responses."""

    model_config = ConfigDict(frozen=True)

    day: date
    total_kcal: int
    target_kcal: int | None
    left_kcal: int | None
    entries: list[FoodEntryOut]


def _to_out(day: CalorieDay) -> CalorieDayOut:
    """Shape a domain day into its API response."""
    return CalorieDayOut(
        day=day.day,
        total_kcal=day.total,
        target_kcal=day.target,
        left_kcal=day.left,
        entries=[
            FoodEntryOut(
                id=entry.id,
                meal=entry.meal.value,
                name=entry.name,
                portions=entry.portions,
                kcal=entry.kcal,
                is_estimate=entry.is_estimate,
                recipe_code=entry.recipe_code,
            )
            for entry in day.entries
        ],
    )


@router.get("")
async def get_food_log(day: date, deps: DepsDep) -> CalorieDayOut:
    """Return what was eaten on one local day, with its total and target."""
    return _to_out(calorie_day(day, food_log=deps.food_log, settings=deps.settings))
