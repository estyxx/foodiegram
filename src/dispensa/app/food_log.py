import logging
from datetime import date, timedelta
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from dispensa.domain.errors import FoodEntryNotFoundError, RecipeNotFoundError
from dispensa.domain.food_log import (
    MAX_KCAL_PER_PORTION,
    CalorieDay,
    FoodEntry,
    FoodMeal,
    PlannedDay,
    RecipeCalories,
    check_daily_target,
    logged_days,
    match_dishes,
)
from dispensa.domain.planning import WeekPlan

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from dispensa.storage.food_log_db import FoodLogRepository
    from dispensa.storage.plans_db import PlanRepository
    from dispensa.storage.recipes_db import RecipeRepository
    from dispensa.storage.settings_db import SettingsRepository

logger = logging.getLogger(__name__)

# A month at a glance; the cap only keeps a typo from reading the whole table.
_MAX_RANGE_DAYS = 31
_WEEK_DAYS = 7


class NewFood(BaseModel):
    """Something eaten, before the gaps are filled from its recipe."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    meal: FoodMeal
    name: str | None = Field(default=None, min_length=1)
    portions: float = Field(default=1, gt=0)
    kcal_per_portion: int | None = Field(default=None, ge=0, le=MAX_KCAL_PER_PORTION)
    is_estimate: bool = True
    recipe_code: str | None = None


class FoodEdit(BaseModel):
    """A partial correction of one entry; only the fields set are applied."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: int
    day: date | None = None
    meal: FoodMeal | None = None
    name: str | None = Field(default=None, min_length=1)
    portions: float | None = Field(default=None, gt=0)
    kcal_per_portion: int | None = Field(default=None, ge=0, le=MAX_KCAL_PER_PORTION)
    is_estimate: bool | None = None


def calorie_day(
    day: date,
    *,
    food_log: FoodLogRepository,
    settings: SettingsRepository,
) -> CalorieDay:
    """Return one day's food and total, empty when nothing was logged."""
    return CalorieDay(
        day=day,
        entries=tuple(food_log.list_between(start=day, end=day)),
        target=settings.get().daily_kcal_target,
    )


def calorie_days(
    *,
    start: date,
    end: date,
    food_log: FoodLogRepository,
    settings: SettingsRepository,
) -> list[CalorieDay]:
    """Return the days from start to end that have food logged, oldest first."""
    if end < start or (end - start).days >= _MAX_RANGE_DAYS:
        msg = f"end must not precede start, and span at most {_MAX_RANGE_DAYS} days"
        raise ValueError(msg)
    return logged_days(
        food_log.list_between(start=start, end=end),
        target=settings.get().daily_kcal_target,
    )


def _entry_from(
    food: NewFood,
    *,
    day: date,
    food_log: FoodLogRepository,
    recipes: RecipeRepository,
) -> FoodEntry:
    """Complete a food from its recipe: the title, and its known calories."""
    name = food.name
    kcal = food.kcal_per_portion
    is_estimate = food.is_estimate
    if food.recipe_code is not None:
        recipe = recipes.get(food.recipe_code)
        if recipe is None:
            msg = f"Recipe {food.recipe_code!r} not found"
            raise RecipeNotFoundError(msg)
        name = name or recipe.title
        known = food_log.recipe_calories([food.recipe_code]).get(food.recipe_code)
        if kcal is None and known is not None:
            kcal = known.kcal_per_portion
            is_estimate = known.is_estimate
    if not name:
        msg = "Each food needs a name, or a recipe_code whose recipe has a title"
        raise ValueError(msg)
    if kcal is None:
        msg = f"No calories known for {name!r} yet: pass kcal_per_portion"
        raise ValueError(msg)
    return FoodEntry(
        day=day,
        meal=food.meal,
        name=name,
        portions=food.portions,
        kcal_per_portion=kcal,
        is_estimate=is_estimate,
        recipe_code=food.recipe_code,
    )


def _remember(
    entries: Iterable[FoodEntry],
    *,
    food_log: FoodLogRepository,
    recipes: RecipeRepository,
) -> None:
    """Keep the calories used for each recipe, for the plan and the next time."""
    food_log.save_recipe_calories(
        [
            RecipeCalories(
                recipe_code=entry.recipe_code,
                kcal_per_portion=entry.kcal_per_portion,
                is_estimate=entry.is_estimate,
            )
            for entry in entries
            # A recipe can be deleted after it was eaten.
            if entry.recipe_code is not None and recipes.exists(entry.recipe_code)
        ],
    )


def set_recipe_calories(
    calories: Sequence[RecipeCalories],
    *,
    food_log: FoodLogRepository,
    recipes: RecipeRepository,
) -> None:
    """Give recipes their calories before they are eaten, all or nothing.

    Raises RecipeNotFoundError naming every unknown code, before any write.
    """
    unknown = [
        item.recipe_code for item in calories if not recipes.exists(item.recipe_code)
    ]
    if unknown:
        msg = f"Recipe(s) not found: {', '.join(unknown)}"
        raise RecipeNotFoundError(msg)
    food_log.save_recipe_calories(calories)
    logger.info("Set the calories of %d recipe(s)", len(calories))


def planned_week(
    week_start: date,
    *,
    today: date,
    food_log: FoodLogRepository,
    plans: PlanRepository,
    settings: SettingsRepository,
) -> list[PlannedDay]:
    """Return the seven days of a plan week with food eaten and still to come."""
    days = [week_start + timedelta(days=offset) for offset in range(_WEEK_DAYS)]
    plan = plans.get(week_start) or WeekPlan(week_start=week_start)
    entries = food_log.list_between(start=days[0], end=days[-1])
    known = food_log.recipe_calories({meal.recipe_code for meal in plan.meals})
    target = settings.get().daily_kcal_target
    week = []
    for day in days:
        eaten = tuple(entry for entry in entries if entry.day == day)
        week.append(
            PlannedDay(
                eaten=CalorieDay(day=day, entries=eaten, target=target),
                dishes=match_dishes(
                    [meal for meal in plan.meals if meal.day == day],
                    entries=eaten,
                    recipes=known,
                ),
                is_past=day < today,
            ),
        )
    return week


def log_food(
    foods: Sequence[NewFood],
    *,
    day: date,
    food_log: FoodLogRepository,
    recipes: RecipeRepository,
    settings: SettingsRepository,
) -> CalorieDay:
    """Log foods on a day, all or nothing, and return that day.

    A recipe with known calories uses them when none are given, and remembers the
    ones it is logged with, so the same dish counts the same each time.
    Raises RecipeNotFoundError for an unknown recipe and ValueError for a food with
    no name or no calories.
    """
    entries = food_log.add_all(
        [
            _entry_from(food, day=day, food_log=food_log, recipes=recipes)
            for food in foods
        ],
    )
    _remember(entries, food_log=food_log, recipes=recipes)
    logger.info("Logged %d food(s) on %s", len(foods), day.isoformat())
    return calorie_day(day, food_log=food_log, settings=settings)


def _stored(
    entry_ids: Sequence[int],
    *,
    food_log: FoodLogRepository,
) -> dict[int, FoodEntry]:
    """Return the entries by id, or raise naming every id that is not stored."""
    stored = food_log.get_many(entry_ids)
    unknown = sorted(set(entry_ids) - set(stored))
    if unknown:
        msg = f"Food entry id(s) not found: {', '.join(map(str, unknown))}"
        raise FoodEntryNotFoundError(msg)
    return stored


def _days_of(
    days: set[date],
    *,
    food_log: FoodLogRepository,
    settings: SettingsRepository,
) -> list[CalorieDay]:
    """Return each day after a write, oldest first, even if it is now empty."""
    return [
        calorie_day(day, food_log=food_log, settings=settings) for day in sorted(days)
    ]


def update_food(
    edits: Sequence[FoodEdit],
    *,
    food_log: FoodLogRepository,
    recipes: RecipeRepository,
    settings: SettingsRepository,
) -> list[CalorieDay]:
    """Correct entries, all or nothing; return every day touched.

    Raises FoodEntryNotFoundError for an unknown id before anything is written.
    """
    stored = _stored([edit.id for edit in edits], food_log=food_log)
    days = {entry.day for entry in stored.values()}
    for edit in edits:
        stored[edit.id] = stored[edit.id].model_copy(
            update=edit.model_dump(exclude={"id"}, exclude_none=True),
        )
    food_log.update_all(list(stored.values()))
    recounted = {edit.id for edit in edits if edit.kcal_per_portion is not None}
    _remember(
        [stored[entry_id] for entry_id in sorted(recounted)],
        food_log=food_log,
        recipes=recipes,
    )
    days |= {entry.day for entry in stored.values()}
    logger.info("Updated food entries %s", sorted(stored))
    return _days_of(days, food_log=food_log, settings=settings)


def remove_food(
    entry_ids: Sequence[int],
    *,
    food_log: FoodLogRepository,
    settings: SettingsRepository,
) -> list[CalorieDay]:
    """Delete entries, all or nothing; return every day touched.

    Raises FoodEntryNotFoundError for an unknown id before anything is deleted.
    """
    stored = _stored(entry_ids, food_log=food_log)
    food_log.delete_all(list(stored))
    logger.info("Removed food entries %s", sorted(stored))
    return _days_of(
        {entry.day for entry in stored.values()},
        food_log=food_log,
        settings=settings,
    )


def set_daily_target(
    kcal: int | None,
    *,
    settings: SettingsRepository,
) -> int | None:
    """Store the daily calorie target (None removes it) and return it.

    Raises ValueError for a target too low to be safe, or implausibly high.
    """
    if kcal is not None:
        check_daily_target(kcal)
    saved = settings.save(
        settings.get().model_copy(update={"daily_kcal_target": kcal}),
    )
    logger.info("Daily calorie target changed")
    return saved.daily_kcal_target
