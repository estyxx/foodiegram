import logging
from datetime import date
from typing import TYPE_CHECKING, Annotated, Any

from pydantic import Field

from dispensa.app.food_log import (
    FoodEdit,
    NewFood,
    calorie_days,
    remove_food,
    set_daily_target,
    update_food,
)
from dispensa.app.food_log import log_food as log_food_use_case
from dispensa.app.food_log import set_recipe_calories as set_recipe_calories_use_case
from dispensa.domain.errors import FoodEntryNotFoundError, RecipeNotFoundError
from dispensa.domain.food_log import RecipeCalories, average_kcal
from dispensa.mcp_server.runtime import get_deps, mcp

if TYPE_CHECKING:
    from dispensa.domain.food_log import CalorieDay

logger = logging.getLogger(__name__)


def _parse_day(name: str, value: str) -> date:
    """Parse an ISO date argument, naming the argument when it is malformed."""
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        msg = f"{name} must be an ISO date, e.g. '2024-01-01'; got {value!r}"
        raise ValueError(msg) from exc


def _to_mcp_day(day: CalorieDay) -> dict[str, Any]:
    """Serialise one day's food, with the sums done, for the MCP wire."""
    return {
        "day": day.day.isoformat(),
        "total_kcal": day.total,
        "target_kcal": day.target,
        "left_kcal": day.left,
        "entries": [
            {**entry.model_dump(mode="json", exclude={"day"}), "kcal": entry.kcal}
            for entry in day.entries
        ],
    }


@mcp.tool()
def log_food(
    *,
    day: Annotated[
        str,
        Field(
            description=(
                "The user's local day it was eaten, 'YYYY-MM-DD'. Today unless they "
                "say otherwise."
            ),
        ),
    ],
    foods: Annotated[
        list[NewFood],
        Field(
            description=(
                "One entry per food or dish. `meal`: breakfast, lunch, dinner or "
                "snack. `name` as the user says it, any language. `portions` "
                "eaten (0.5 for half). `kcal_per_portion`: your own estimate for "
                "one portion; the app multiplies and adds. `is_estimate`: leave "
                "true unless the number comes from a label or from the user. "
                "`recipe_code`: set it for a library recipe; `name` may then be "
                "left out, and so may `kcal_per_portion` if that recipe already "
                "has calories (logged before, or set_recipe_calories)."
            ),
            min_length=1,
        ),
    ],
) -> dict[str, Any]:
    """Log what the user ate on a day and return that day with its total.

    For a planned meal, take the recipe code from get_planning_context; for a
    recipe without calories yet, read it with get_recipe and estimate one portion
    from its ingredients and servings. Ask when the amount is unclear and would
    change the number a lot; otherwise estimate and say what you assumed. All or
    nothing: on an error, nothing is logged.

    Returns total_kcal, target_kcal and left_kcal (null without a target; below
    zero when past it). Use these sums, do not redo them. Be warm and plain about
    the numbers: never scold, and never suggest skipping meals to make up for a
    day.
    """
    logger.info("log_food: %d food(s) on %s", len(foods), day)
    deps = get_deps()
    try:
        logged = log_food_use_case(
            foods,
            day=_parse_day("day", day),
            food_log=deps.food_log,
            recipes=deps.recipes,
            settings=deps.settings,
        )
    except RecipeNotFoundError as exc:
        msg = f"{exc}. Copy a `code` from search_recipes or get_planning_context."
        raise ValueError(msg) from exc
    return _to_mcp_day(logged)


@mcp.tool()
def get_calories(
    *,
    start: Annotated[str, Field(description="First day, 'YYYY-MM-DD'.")],
    end: Annotated[
        str | None,
        Field(description="Last day, included. Leave out for a single day."),
    ] = None,
) -> dict[str, Any]:
    """Return what was eaten from start to end, day by day, with the totals.

    `days` holds only days with something logged: a missing day means nothing was
    written down, not that nothing was eaten. `average_kcal` is over the logged
    days only. Each entry has the `id` that update_food_entries and
    remove_food_entries take. At most 31 days per call.
    """
    logger.info("get_calories: %s to %s", start, end)
    deps = get_deps()
    days = calorie_days(
        start=_parse_day("start", start),
        end=_parse_day("end", end or start),
        food_log=deps.food_log,
        settings=deps.settings,
    )
    return {
        "target_kcal": deps.settings.get().daily_kcal_target,
        "average_kcal": average_kcal(days),
        "days": [_to_mcp_day(day) for day in days],
    }


@mcp.tool()
def update_food_entries(
    *,
    edits: Annotated[
        list[FoodEdit],
        Field(
            description=(
                "One per entry: its `id` plus only the fields to change: `day`, "
                "`meal`, `name`, `portions`, `kcal_per_portion`, `is_estimate`."
            ),
            min_length=1,
        ),
    ],
) -> list[dict[str, Any]]:
    """Correct logged food and return every day it touched.

    All or nothing: an unknown id changes nothing and is named in the error.
    """
    logger.info("update_food_entries: ids=%s", [edit.id for edit in edits])
    deps = get_deps()
    try:
        days = update_food(
            edits,
            food_log=deps.food_log,
            recipes=deps.recipes,
            settings=deps.settings,
        )
    except FoodEntryNotFoundError as exc:
        msg = f"{exc}. Call get_calories for the current ids."
        raise ValueError(msg) from exc
    return [_to_mcp_day(day) for day in days]


@mcp.tool()
def remove_food_entries(
    *,
    ids: Annotated[
        list[int],
        Field(description="The entry `id`s to remove.", min_length=1),
    ],
) -> list[dict[str, Any]]:
    """Remove food logged by mistake and return every day it touched.

    All or nothing: an unknown id removes nothing and is named in the error.
    """
    logger.info("remove_food_entries: ids=%s", ids)
    deps = get_deps()
    try:
        days = remove_food(ids, food_log=deps.food_log, settings=deps.settings)
    except FoodEntryNotFoundError as exc:
        msg = f"{exc}. Call get_calories for the current ids."
        raise ValueError(msg) from exc
    return [_to_mcp_day(day) for day in days]


@mcp.tool()
def set_recipe_calories(
    *,
    calories: Annotated[
        list[RecipeCalories],
        Field(
            description=(
                "One per recipe: `recipe_code`, `kcal_per_portion` for one "
                "person's portion, and `is_estimate` (leave true unless the user "
                "gave the number)."
            ),
            min_length=1,
        ),
    ],
) -> dict[str, Any]:
    """Give library recipes their calories, so the plan can count dishes to come.

    Estimate from the ingredients and servings of get_recipe. Use it after
    planning meals, or when the user asks what a planned day adds up to; it logs
    nothing as eaten. A new number replaces the old one, for future use only. All
    or nothing: an unknown code changes nothing.
    """
    logger.info("set_recipe_calories: %d recipe(s)", len(calories))
    deps = get_deps()
    try:
        set_recipe_calories_use_case(
            calories, food_log=deps.food_log, recipes=deps.recipes
        )
    except RecipeNotFoundError as exc:
        msg = f"{exc}. Copy a `code` from search_recipes or get_planning_context."
        raise ValueError(msg) from exc
    return {"saved": [item.model_dump() for item in calories]}


@mcp.tool()
def set_calorie_target(
    *,
    kcal: Annotated[
        int | None,
        Field(description="Calories a day, or null to have no target."),
    ],
) -> dict[str, Any]:
    """Set the user's daily calorie target; it applies until changed.

    Only store a number the user has chosen or agreed to. Targets below 1200 are
    refused: they need a doctor or dietitian.
    """
    logger.info("set_calorie_target")
    return {"target_kcal": set_daily_target(kcal, settings=get_deps().settings)}
