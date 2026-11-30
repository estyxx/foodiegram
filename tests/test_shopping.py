from collections.abc import Sequence
from datetime import date

from dispensa.domain.aisles import DEFAULT_AISLES
from dispensa.domain.models import Recipe
from dispensa.domain.pantry import PantryItem
from dispensa.domain.planning import PlannedMeal, WeekPlan
from dispensa.domain.shopping import shopping_list
from dispensa.domain.synonyms import canonical_term

_MONDAY = date(2024, 1, 1)
_EXPECTED_RAW_LINES = 2


def _recipe(code: str, ingredients: Sequence[str]) -> Recipe:
    """Build a minimal recipe carrying the given raw ingredient lines."""
    return Recipe(
        code=code,
        pk="1",
        post_url=f"https://instagram.com/p/{code}/",
        caption=None,
        title=f"Recipe {code}",
        ingredients=list(ingredients),
        instructions=["cook"],
    )


def _plan(*codes: str) -> WeekPlan:
    meals = tuple(
        PlannedMeal(day=_MONDAY, meal="lunch", recipe_code=code) for code in codes
    )
    return WeekPlan(week_start=_MONDAY, meals=meals)


def test_missing_ingredients_canonicalised_and_grouped_by_aisle() -> None:
    """Missing lines canonicalise to synonyms and land in the mapped aisles."""
    recipe = _recipe("A", ["200g zucchine", "50g parmigiano", "2 eggs"])
    pantry = [PantryItem(name="eggs", kind="fresh")]
    aisles = {"courgette": "produce", "parmesan": "dairy"}

    groups = shopping_list(_plan("A"), {"A": recipe}, pantry, aisles)

    assert [(g.aisle, [i.name for i in g.items]) for g in groups] == [
        ("dairy", ["parmesan"]),
        ("produce", ["courgette"]),
    ]


def test_unknown_ingredient_falls_back_to_altro() -> None:
    """An ingredient with no aisle mapping is grouped under 'altro'."""
    recipe = _recipe("A", ["1 tsp oregano"])

    groups = shopping_list(_plan("A"), {"A": recipe}, [], {})

    assert len(groups) == 1
    assert groups[0].aisle == "altro"
    assert groups[0].items[0].name == "oregano"


def test_duplicate_ingredients_dedupe_and_keep_raw_lines() -> None:
    """The same canonical ingredient across meals dedupes, keeping raw lines."""
    plan = _plan("A", "B")
    recipes = {
        "A": _recipe("A", ["200g zucchine"]),
        "B": _recipe("B", ["3 zucchine"]),
    }

    groups = shopping_list(plan, recipes, [], {"courgette": "produce"})

    items = groups[0].items
    assert len(items) == 1
    assert items[0].name == "courgette"
    assert len(items[0].raw_lines) == _EXPECTED_RAW_LINES
    assert items[0].raw_lines == ["200g zucchine", "3 zucchine"]


def test_missing_recipe_codes_are_skipped() -> None:
    """A planned meal whose recipe is absent contributes nothing."""
    groups = shopping_list(_plan("GONE"), {}, [], {})

    assert groups == []


def test_known_ingredients_group_into_real_aisles() -> None:
    """Common ingredients land in their aisle, not 'altro' (15.2)."""
    recipe = _recipe("A", ["200g ceci", "2 pomodori", "100g parmigiano", "quux"])

    groups = shopping_list(_plan("A"), {"A": recipe}, [], DEFAULT_AISLES)

    by_name = {item.name: group.aisle for group in groups for item in group.items}
    assert by_name[canonical_term("ceci")] == "dispensa"
    assert by_name[canonical_term("pomodoro")] == "ortofrutta"
    assert by_name[canonical_term("parmigiano")] == "latticini"
    assert by_name[canonical_term("quux")] == "altro"


def test_running_low_items_join_the_list_and_stop_counting_as_on_hand() -> None:
    """A low item is listed even with no recipe, and a recipe needing it lists it."""
    recipe = _recipe("A", ["50g parmigiano"])
    pantry = [
        PantryItem(name="parmigiano", kind="fresh", running_low=True),
        PantryItem(name="pepe nero", kind="staple", running_low=True),
        PantryItem(name="olio", kind="staple"),
    ]

    groups = shopping_list(_plan("A"), {"A": recipe}, pantry, {})

    items = {item.name: item for group in groups for item in group.items}
    pepper = canonical_term("pepe nero")
    assert set(items) == {canonical_term("parmigiano"), pepper}
    assert items[canonical_term("parmigiano")].raw_lines == ["50g parmigiano"]
    assert items[canonical_term("parmigiano")].running_low
    assert items[pepper].raw_lines == []
