from datetime import date
from http import HTTPStatus
from typing import Literal

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import Engine

from dispensa.api import create_app
from dispensa.app.food_log import (
    FoodEdit,
    NewFood,
    calorie_days,
    log_food,
    remove_food,
    set_daily_target,
    set_recipe_calories,
    update_food,
)
from dispensa.app.kitchens import add_kitchen, move_to_kitchen
from dispensa.deps import Deps
from dispensa.domain.errors import FoodEntryNotFoundError, RecipeNotFoundError
from dispensa.domain.food_log import (
    CalorieDay,
    FoodEntry,
    FoodMeal,
    PlannedDay,
    RecipeCalories,
    average_kcal,
    check_daily_target,
    logged_days,
    match_dishes,
)
from dispensa.domain.models import Recipe
from dispensa.domain.planning import PlannedMeal
from dispensa.storage.batches_db import BatchRepository
from dispensa.storage.exercise_log_db import ExerciseLogRepository
from dispensa.storage.exercise_nudges_db import ExerciseNudgeRepository
from dispensa.storage.extractions_db import ExtractionRepository
from dispensa.storage.food_log_db import FoodLogRepository
from dispensa.storage.kitchens_db import KitchenRepository
from dispensa.storage.pantry_db import PantryRepository
from dispensa.storage.pending_db import PendingLinkRepository
from dispensa.storage.plans_db import PlanRepository
from dispensa.storage.recipes_db import RecipeRepository
from dispensa.storage.settings_db import SettingsRepository
from dispensa.storage.targets_db import TargetRepository
from dispensa.storage.timer_alerts_db import TimerAlertRepository
from dispensa.storage.user_state_db import UserStateRepository

_DAY = date(2026, 12, 27)
_YESTERDAY = date(2026, 12, 26)
_CODE = "m-ceci"
_TARGET = 1800
_KCAL = 400


@pytest.fixture
def deps(db_engine: Engine) -> Deps:
    """Wire repositories to the test database, with one recipe stored."""
    recipes = RecipeRepository(db_engine)
    recipes.save(
        Recipe(
            code=_CODE,
            pk=None,
            post_url=None,
            caption=None,
            title="Pasta e ceci",
            ingredients=["200g ceci"],
            instructions=["cuoci"],
            mediterranean_categories=[],
        ),
    )
    return Deps(
        recipes=recipes,
        extractions=ExtractionRepository(db_engine),
        user_state=UserStateRepository(db_engine),
        plans=PlanRepository(db_engine),
        pantry=PantryRepository(db_engine),
        kitchens=KitchenRepository(db_engine),
        settings=SettingsRepository(db_engine),
        targets=TargetRepository(db_engine),
        exercise_log=ExerciseLogRepository(db_engine),
        exercise_nudges=ExerciseNudgeRepository(db_engine),
        food_log=FoodLogRepository(db_engine),
        pending=PendingLinkRepository(db_engine),
        batches=BatchRepository(db_engine),
        timer_alerts=TimerAlertRepository(db_engine),
    )


def _entry(*, day: date = _DAY, portions: float = 1, kcal: int = _KCAL) -> FoodEntry:
    """Build a lunch entry with a few overridable fields."""
    return FoodEntry(
        day=day,
        meal=FoodMeal.LUNCH,
        name="riso",
        portions=portions,
        kcal_per_portion=kcal,
    )


def _log(deps: Deps, *foods: NewFood, day: date = _DAY) -> CalorieDay:
    """Log foods through the use-case."""
    return log_food(
        foods,
        day=day,
        food_log=deps.food_log,
        recipes=deps.recipes,
        settings=deps.settings,
    )


def _toast(kcal: int = _KCAL) -> NewFood:
    """Build a breakfast that is not a recipe."""
    return NewFood(meal=FoodMeal.BREAKFAST, name="toast", kcal_per_portion=kcal)


def test_a_day_adds_portions_and_compares_with_the_target() -> None:
    """The app does the sums: portions times calories, then target minus total."""
    day = CalorieDay(
        day=_DAY,
        entries=(_entry(portions=1.5), _entry(kcal=1300)),
        target=_TARGET,
    )

    assert (day.total, day.left) == (1900, -100)
    assert CalorieDay(day=_DAY).left is None


def test_unlogged_days_are_absent_and_do_not_lower_the_average() -> None:
    """A gap means nothing was written down, so it is not counted as zero."""
    days = logged_days(
        [_entry(), _entry(day=date(2026, 12, 20), kcal=600)],
        target=None,
    )

    assert [day.day for day in days] == [date(2026, 12, 20), _DAY]
    assert average_kcal(days) == (_KCAL + 600) / 2
    assert average_kcal([]) is None


@pytest.mark.parametrize("kcal", [0, 1199, 6001])
def test_unsafe_or_mistyped_targets_are_refused(kcal: int) -> None:
    """Too low needs a doctor; too high is a typo."""
    with pytest.raises(ValueError, match="kcal a day"):
        check_daily_target(kcal)


def test_a_recipe_logged_again_counts_the_same(deps: Deps) -> None:
    """Title and calories come from the recipe and the last time it was eaten."""
    _log(
        deps,
        NewFood(meal=FoodMeal.LUNCH, recipe_code=_CODE, kcal_per_portion=520),
        day=_YESTERDAY,
    )

    day = _log(deps, NewFood(meal=FoodMeal.DINNER, recipe_code=_CODE, portions=0.5))

    (entry,) = day.entries
    assert entry.name == "Pasta e ceci"
    assert entry.kcal == 520 / 2
    assert entry.is_estimate


def test_one_bad_food_logs_nothing(deps: Deps) -> None:
    """Unknown calories, a missing name or an unknown recipe stop the whole call."""
    bad = [
        (NewFood(meal=FoodMeal.LUNCH, recipe_code=_CODE), ValueError),
        (NewFood(meal=FoodMeal.LUNCH, kcal_per_portion=1), ValueError),
        (NewFood(meal=FoodMeal.LUNCH, recipe_code="nope"), RecipeNotFoundError),
    ]
    for food, error in bad:
        with pytest.raises(error):
            _log(deps, _toast(), food)

    assert deps.food_log.list_between(start=_DAY, end=_DAY) == []


def test_moving_an_entry_returns_both_days(deps: Deps) -> None:
    """A correction changes only what it names, and shows every day it touched."""
    entry_id = _log(deps, _toast()).entries[0].id
    assert entry_id is not None

    before, after = update_food(
        [FoodEdit(id=entry_id, day=_YESTERDAY, kcal_per_portion=250)],
        food_log=deps.food_log,
        recipes=deps.recipes,
        settings=deps.settings,
    )

    assert (before.day, before.total) == (_YESTERDAY, 250)
    assert before.entries[0].name == "toast"
    assert (after.day, after.entries) == (_DAY, ())


def test_removing_an_unknown_id_removes_nothing(deps: Deps) -> None:
    """All or nothing, naming the id that is not there."""
    entry_id = _log(deps, _toast()).entries[0].id
    assert entry_id is not None

    with pytest.raises(FoodEntryNotFoundError, match="999"):
        remove_food([entry_id, 999], food_log=deps.food_log, settings=deps.settings)
    assert len(deps.food_log.list_between(start=_DAY, end=_DAY)) == 1

    (day,) = remove_food([entry_id], food_log=deps.food_log, settings=deps.settings)
    assert day.entries == ()


def test_the_target_survives_changing_kitchen(deps: Deps) -> None:
    """Target and kitchen share one settings row; saving one keeps the other."""
    set_daily_target(_TARGET, settings=deps.settings)
    kitchen = add_kitchen("Parents", kitchens=deps.kitchens)
    move_to_kitchen(kitchen.id, kitchens=deps.kitchens, settings=deps.settings)

    assert deps.settings.get().daily_kcal_target == _TARGET

    set_daily_target(None, settings=deps.settings)
    assert deps.settings.get().daily_kcal_target is None
    assert deps.settings.get().current_kitchen_id == kitchen.id


def test_a_range_is_capped(deps: Deps) -> None:
    """A backwards or very long range is refused, not silently cut."""
    for start, end in ((_DAY, _YESTERDAY), (date(2026, 1, 1), _DAY)):
        with pytest.raises(ValueError, match="at most 31 days"):
            calorie_days(
                start=start,
                end=end,
                food_log=deps.food_log,
                settings=deps.settings,
            )


def test_no_calories_below_zero() -> None:
    """A negative number would quietly hide food from the total."""
    with pytest.raises(ValidationError):
        _toast(-1)


def _dish(meal: Literal["lunch", "dinner"], *, code: str = _CODE) -> PlannedMeal:
    """Build a planned dish for the test day."""
    return PlannedMeal(day=_DAY, meal=meal, recipe_code=code)


def _eaten(meal: FoodMeal, *, code: str = _CODE) -> FoodEntry:
    """Build an eaten portion of a recipe."""
    return _entry().model_copy(update={"meal": meal, "recipe_code": code})


def test_a_dish_pairs_with_its_own_meal_first() -> None:
    """Leftovers planned twice: eating the dinner leaves the lunch to come."""
    lunch, dinner = match_dishes(
        [_dish("lunch"), _dish("dinner")],
        entries=[_eaten(FoodMeal.DINNER)],
        recipes={},
    )

    assert lunch.eaten_as is None
    assert dinner.eaten_as is not None


def test_a_dish_eaten_at_another_meal_is_still_eaten() -> None:
    """A planned dinner eaten at lunch must not be counted a second time."""
    (dish,) = match_dishes(
        [_dish("dinner")],
        entries=[_eaten(FoodMeal.LUNCH)],
        recipes={},
    )

    assert dish.eaten_as is not None


def test_dishes_to_come_count_one_portion_until_the_day_is_past() -> None:
    """Cooking for two is not eating for two, and yesterday's plan is over."""
    dishes = match_dishes(
        [_dish("lunch"), _dish("dinner", code="uncounted")],
        entries=[],
        recipes={_CODE: RecipeCalories(recipe_code=_CODE, kcal_per_portion=_KCAL)},
    )
    eaten = CalorieDay(day=_DAY, entries=(_entry(),), target=_TARGET)

    ahead = PlannedDay(eaten=eaten, dishes=dishes)
    past = PlannedDay(eaten=eaten, dishes=dishes, is_past=True)

    assert (ahead.planned, ahead.left) == (_KCAL, _TARGET - 2 * _KCAL)
    assert (past.planned, past.left) == (0, _TARGET - _KCAL)


def test_correcting_a_recipe_entry_corrects_the_recipe(deps: Deps) -> None:
    """The next time the dish is eaten or planned uses the corrected number."""
    food = NewFood(meal=FoodMeal.LUNCH, recipe_code=_CODE, kcal_per_portion=900)
    entry_id = _log(deps, food).entries[0].id
    assert entry_id is not None

    update_food(
        [FoodEdit(id=entry_id, kcal_per_portion=_KCAL)],
        food_log=deps.food_log,
        recipes=deps.recipes,
        settings=deps.settings,
    )

    known = deps.food_log.recipe_calories([_CODE])
    assert known[_CODE].kcal_per_portion == _KCAL


def test_calories_for_an_unknown_recipe_change_nothing(deps: Deps) -> None:
    """All or nothing, naming the code that is not there."""
    calories = [
        RecipeCalories(recipe_code=code, kcal_per_portion=_KCAL)
        for code in (_CODE, "nope")
    ]
    with pytest.raises(RecipeNotFoundError, match="nope"):
        set_recipe_calories(calories, food_log=deps.food_log, recipes=deps.recipes)

    assert deps.food_log.recipe_calories([_CODE]) == {}


def test_the_api_returns_the_week_as_the_plan_shows_it(deps: Deps) -> None:
    """Eaten dishes are ticked, dishes to come are counted, the rest are extras."""
    monday = date(2026, 12, 21)
    set_daily_target(_TARGET, settings=deps.settings)
    for meal in ("lunch", "dinner"):
        deps.plans.add_meal(
            week_start=monday, day=_DAY, meal=meal, recipe_code=_CODE, portions=2
        )
    lunch = NewFood(meal=FoodMeal.LUNCH, recipe_code=_CODE, kcal_per_portion=_KCAL)
    _log(deps, _toast(), lunch)
    client = TestClient(create_app(deps=deps))

    week = client.get("/api/food-log/2026-12-21", params={"today": "2026-12-27"})
    bad = client.get("/api/food-log/2026-12-22", params={"today": "2026-12-27"})

    assert bad.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    sunday = week.json()[-1]
    assert sunday["day"] == "2026-12-27"
    assert (sunday["eaten_kcal"], sunday["planned_kcal"]) == (2 * _KCAL, _KCAL)
    assert sunday["left_kcal"] == _TARGET - 3 * _KCAL
    assert [dish["is_eaten"] for dish in sunday["dishes"]] == [True, False]
    assert [extra["name"] for extra in sunday["extras"]] == ["toast"]
    assert week.json()[0]["dishes"] == []
