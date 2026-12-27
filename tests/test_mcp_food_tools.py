import asyncio
from collections.abc import Generator
from unittest.mock import patch

import pytest
from sqlalchemy import Engine

from dispensa.app.food_log import FoodEdit, NewFood
from dispensa.domain.food_log import FoodMeal, RecipeCalories
from dispensa.mcp_server import mcp
from dispensa.mcp_server.food_tools import (
    get_calories,
    log_food,
    remove_food_entries,
    set_calorie_target,
    set_recipe_calories,
    update_food_entries,
)
from dispensa.storage.food_log_db import FoodLogRepository
from dispensa.storage.recipes_db import RecipeRepository
from dispensa.storage.settings_db import SettingsRepository

_DAY = "2026-12-27"
_TWO_EGGS = 160
_THREE_EGGS = 240
_TARGET = 1800


@pytest.fixture(autouse=True)
def _wired(db_engine: Engine) -> Generator[None]:
    """Point the food tools at the clean test database."""
    with patch("dispensa.mcp_server.food_tools.get_deps") as get_deps:
        get_deps.return_value.food_log = FoodLogRepository(db_engine)
        get_deps.return_value.recipes = RecipeRepository(db_engine)
        get_deps.return_value.settings = SettingsRepository(db_engine)
        yield


def _eggs() -> NewFood:
    """Build two eggs at 80 kcal each."""
    return NewFood(meal=FoodMeal.BREAKFAST, name="uova", portions=2, kcal_per_portion=80)


def test_log_correct_and_remove() -> None:
    """Each tool returns the day with the app's own sums."""
    assert set_calorie_target(kcal=_TARGET) == {"target_kcal": _TARGET}

    logged = log_food(day=_DAY, foods=[_eggs()])
    assert (logged["total_kcal"], logged["left_kcal"]) == (
        _TWO_EGGS,
        _TARGET - _TWO_EGGS,
    )
    entry = logged["entries"][0]
    assert (entry["name"], entry["meal"], entry["kcal"]) == (
        "uova",
        "breakfast",
        _TWO_EGGS,
    )

    (corrected,) = update_food_entries(edits=[FoodEdit(id=entry["id"], portions=3)])
    assert corrected["total_kcal"] == _THREE_EGGS

    week = get_calories(start="2026-12-21", end=_DAY)
    assert (week["average_kcal"], len(week["days"])) == (_THREE_EGGS, 1)

    assert remove_food_entries(ids=[entry["id"]])[0]["entries"] == []
    assert get_calories(start=_DAY)["days"] == []


def test_errors_say_what_to_do_next() -> None:
    """A wrong recipe or id points at the tool that has the right one."""
    unknown = NewFood(meal=FoodMeal.LUNCH, recipe_code="nope", kcal_per_portion=1)
    with pytest.raises(ValueError, match="search_recipes"):
        log_food(day=_DAY, foods=[unknown])
    with pytest.raises(ValueError, match="search_recipes"):
        set_recipe_calories(
            calories=[RecipeCalories(recipe_code="nope", kcal_per_portion=1)]
        )
    with pytest.raises(ValueError, match="get_calories"):
        remove_food_entries(ids=[999])
    with pytest.raises(ValueError, match="get_calories"):
        update_food_entries(edits=[FoodEdit(id=999, portions=1)])
    with pytest.raises(ValueError, match="start must be an ISO date"):
        get_calories(start="yesterday")
    with pytest.raises(ValueError, match="doctor"):
        set_calorie_target(kcal=900)


async def _tool_names() -> set[str]:
    """Return the names a connected Claude sees."""
    return {tool.name for tool in await mcp.list_tools()}


def test_the_tools_are_registered() -> None:
    """Importing the server registers the food tools."""
    assert {"log_food", "get_calories"} <= asyncio.run(_tool_names())
