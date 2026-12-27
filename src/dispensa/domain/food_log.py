from datetime import date
from enum import StrEnum
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from dispensa.domain.planning import PlannedMeal

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

# Below this, a daily target needs a doctor or dietitian, so it is not stored.
MIN_DAILY_KCAL = 1200
# Only here to catch a typo such as an extra zero.
MAX_DAILY_KCAL = 6000
MAX_KCAL_PER_PORTION = 5000


# No UNKNOWN member: the meal is validated at the edge, so a value outside these
# four is rejected rather than stored.
class FoodMeal(StrEnum):
    """When in the day something was eaten."""

    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    DINNER = "dinner"
    SNACK = "snack"


class FoodEntry(BaseModel):
    """Something eaten on a local day, with the calories of one portion."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Storage identity; None until persisted.
    id: int | None = None
    # The user's local calendar day; the server cannot derive it.
    day: date
    meal: FoodMeal
    name: str = Field(min_length=1)
    portions: float = Field(gt=0)
    kcal_per_portion: int = Field(ge=0, le=MAX_KCAL_PER_PORTION)
    # False only for a number read off a label or given by the user.
    is_estimate: bool = True
    recipe_code: str | None = None

    @property
    def kcal(self) -> int:
        """Return the calories of everything eaten, to the nearest whole one."""
        return round(self.portions * self.kcal_per_portion)


class RecipeCalories(BaseModel):
    """What one portion of a recipe counts, so it counts the same each time."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    recipe_code: str
    kcal_per_portion: int = Field(ge=0, le=MAX_KCAL_PER_PORTION)
    is_estimate: bool = True


class CalorieDay(BaseModel):
    """One day's food with its total, against the daily target if there is one."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    day: date
    entries: tuple[FoodEntry, ...] = ()
    target: int | None = None

    @property
    def total(self) -> int:
        """Return the calories eaten that day."""
        return sum(entry.kcal for entry in self.entries)

    @property
    def left(self) -> int | None:
        """Return target minus total (negative when past it), None without a target."""
        return None if self.target is None else self.target - self.total


def logged_days(
    entries: Sequence[FoodEntry],
    *,
    target: int | None,
) -> list[CalorieDay]:
    """Group entries by day, oldest first; a day with nothing logged is left out."""
    return [
        CalorieDay(
            day=day,
            entries=tuple(entry for entry in entries if entry.day == day),
            target=target,
        )
        for day in sorted({entry.day for entry in entries})
    ]


class DishCalories(BaseModel):
    """A planned dish: one portion's calories, and the entry that ate it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # None when nobody has given the recipe a number yet.
    recipe: RecipeCalories | None
    dish: PlannedMeal
    eaten_as: FoodEntry | None = None


class PlannedDay(BaseModel):
    """A day of the plan: what was eaten, and what is still to come."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    eaten: CalorieDay
    dishes: tuple[DishCalories, ...] = ()
    # A past day's uneaten dishes are not coming any more, so they count nothing.
    is_past: bool = False

    @property
    def to_come(self) -> tuple[DishCalories, ...]:
        """Return the dishes still expected to be eaten that day."""
        if self.is_past:
            return ()
        return tuple(dish for dish in self.dishes if dish.eaten_as is None)

    @property
    def planned(self) -> int:
        """Return one portion of each dish to come, where the number is known.

        Not the dish's own portions: those say how much to cook, for everyone.
        """
        return sum(
            dish.recipe.kcal_per_portion
            for dish in self.to_come
            if dish.recipe is not None
        )

    @property
    def left(self) -> int | None:
        """Return what the target leaves after eating the plan; None without one."""
        return None if self.eaten.left is None else self.eaten.left - self.planned


def match_dishes(
    dishes: Sequence[PlannedMeal],
    *,
    entries: Sequence[FoodEntry],
    recipes: Mapping[str, RecipeCalories],
) -> tuple[DishCalories, ...]:
    """Pair one day's planned dishes with the entries that ate them.

    The same recipe at the same meal pairs first; then a dish eaten at another
    meal than planned. An entry pairs once, so leftovers planned twice stay two.
    """
    free = [entry for entry in entries if entry.recipe_code is not None]
    eaten: dict[int, FoodEntry] = {}
    for same_meal in (True, False):
        for position, dish in enumerate(dishes):
            if position in eaten:
                continue
            for entry in free:
                if entry.recipe_code == dish.recipe_code and (
                    not same_meal or entry.meal.value == dish.meal
                ):
                    eaten[position] = entry
                    free.remove(entry)
                    break
    return tuple(
        DishCalories(
            dish=dish,
            recipe=recipes.get(dish.recipe_code),
            eaten_as=eaten.get(position),
        )
        for position, dish in enumerate(dishes)
    )


def average_kcal(days: Sequence[CalorieDay]) -> int | None:
    """Return the mean total over days, or None when there are none."""
    return round(sum(day.total for day in days) / len(days)) if days else None


def check_daily_target(kcal: int) -> None:
    """Reject a daily target that is unsafe without a doctor, or a typo."""
    if kcal < MIN_DAILY_KCAL:
        msg = (
            f"{kcal} kcal a day is below {MIN_DAILY_KCAL}, which should only be "
            "done with a doctor or dietitian, so it is not saved"
        )
        raise ValueError(msg)
    if kcal > MAX_DAILY_KCAL:
        msg = f"{kcal} kcal a day is above {MAX_DAILY_KCAL}; is it a typo?"
        raise ValueError(msg)
