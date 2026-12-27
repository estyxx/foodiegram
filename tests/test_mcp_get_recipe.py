from unittest.mock import patch

from sqlalchemy import Engine

from dispensa.deps import Deps
from dispensa.mcp_server.server import get_recipe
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
from tests.test_storage_db import _full_recipe

_MED_CATEGORIES = 2


def _deps(engine: Engine) -> Deps:
    """Wire repositories for MCP tool tests."""
    return Deps(
        recipes=RecipeRepository(engine),
        extractions=ExtractionRepository(engine),
        user_state=UserStateRepository(engine),
        plans=PlanRepository(engine),
        pantry=PantryRepository(engine),
        kitchens=KitchenRepository(engine),
        settings=SettingsRepository(engine),
        targets=TargetRepository(engine),
        exercise_log=ExerciseLogRepository(engine),
        exercise_nudges=ExerciseNudgeRepository(engine),
        food_log=FoodLogRepository(engine),
        pending=PendingLinkRepository(engine),
        batches=BatchRepository(engine),
        timer_alerts=TimerAlertRepository(engine),
    )


def test_get_recipe_returns_full_detail_with_ingredients_and_instructions(
    engine: Engine,
) -> None:
    """get_recipe returns stored ingredients and instructions plus summary fields."""
    recipe = _full_recipe()
    RecipeRepository(engine).save(recipe)
    deps = _deps(engine)

    with patch("dispensa.mcp_server.server.get_deps", return_value=deps):
        result = get_recipe(code=recipe.code)

    assert result is not None
    assert result["ingredients"] == ["guanciale", "uova", "pecorino"]
    assert result["instructions"] == ["fry guanciale", "toss with eggs"]
    assert result["code"] == recipe.code
    assert result["title"] == "Carbonara"
    assert result["dish_type"] == "pasta"
    assert result["meal_type"] == "lunch"
    assert result["cuisine_type"] == "italian"
    assert result["proteins"] == ["uova"]
    assert result["total_time"] == "25 minutes"
    assert result["post_url"] == "https://instagram.com/p/ABC/"
    assert result["is_favorite"] is False
    assert result["prep_time"] == "10 minutes"
    assert result["difficulty"] == "medium"
    assert len(result["mediterranean_categories"]) == _MED_CATEGORIES


def test_get_recipe_null_title_serialises_as_null(engine: Engine) -> None:
    """A recipe with no title returns title null, not the string 'None'."""
    recipe = _full_recipe().model_copy(update={"code": "NULLT", "title": None})
    RecipeRepository(engine).save(recipe)
    deps = _deps(engine)

    with patch("dispensa.mcp_server.server.get_deps", return_value=deps):
        result = get_recipe(code="NULLT")

    assert result is not None
    assert result["title"] is None


def test_get_recipe_unknown_code_returns_none(engine: Engine) -> None:
    """An unknown code returns None without raising."""
    deps = _deps(engine)

    with patch("dispensa.mcp_server.server.get_deps", return_value=deps):
        result = get_recipe(code="UNKNOWN")

    assert result is None
