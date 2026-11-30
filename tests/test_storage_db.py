from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import Engine, text

from dispensa.domain.enums import (
    Course,
    CuisineType,
    Difficulty,
    DishType,
    MealType,
    MedCategory,
    PantryLocation,
    RecipeSource,
)
from dispensa.domain.models import (
    CategoryServing,
    ExtractedRecipe,
    Extraction,
    Recipe,
)
from dispensa.domain.pantry import PantryItem
from dispensa.domain.planning import DEFAULT_TARGETS, CategoryTarget
from dispensa.storage.db import init_db
from dispensa.storage.extractions_db import ExtractionRepository
from dispensa.storage.pantry_db import PantryRepository
from dispensa.storage.recipes_db import RecipeRepository
from dispensa.storage.targets_db import TargetRepository
from dispensa.storage.user_state_db import UserStateRepository

_EXTRACTED_AT = datetime(2026, 7, 4, 12, 0, tzinfo=UTC)
_SECONDARY_SERVINGS = 0.5
_TWO_RECIPES = 2
_THREE_RECIPES = 3
_EDITED_SERVINGS = 6
_REEXTRACTED_SERVINGS = 2


def _full_recipe() -> Recipe:
    """Build a recipe exercising enums, JSON lists, and edited_fields."""
    return Recipe(
        code="ABC",
        source=RecipeSource.MANUAL,
        pk="42",
        post_url="https://instagram.com/p/ABC/",
        caption="Una caption verbatim 🍝",
        author_username="chef_test",
        title="Carbonara",
        ingredients=["guanciale", "uova", "pecorino"],
        instructions=["fry guanciale", "toss with eggs"],
        meal_type=MealType.LUNCH,
        dish_type=DishType.PASTA,
        cuisine_type=CuisineType.ITALIAN,
        difficulty=Difficulty.MEDIUM,
        course=Course.PRIMO,
        mediterranean_categories=[
            CategoryServing(category=MedCategory.EGGS),
            CategoryServing(
                category=MedCategory.PROCESSED_MEAT,
                servings=_SECONDARY_SERVINGS,
                source="manual",
            ),
        ],
        proteins=["uova"],
        vegetables=[],
        grains_starches=["pasta"],
        herbs_spices=["black pepper"],
        cooking_methods=["boiling", "frying"],
        equipment=["pot", "pan"],
        prep_time="10 minutes",
        cook_time="15 minutes",
        total_time="25 minutes",
        servings="2",
        base_servings=2,
        temperature="hot",
        texture=["creamy"],
        flavor_profile=["savory"],
        dietary_tags=["comfort"],
        health_tags=[],
        season=["year_round"],
        occasion=["weeknight"],
        skill_level="home",
        style_tags=["traditional"],
        prep_style=["quick"],
        cloudinary_url="https://cdn/cloud.jpg",
        thumbnail_url="https://cdn/thumb.jpg",
        edited_fields=frozenset({"ingredients", "title"}),
        inspired_by=["XYZ", "m-pasta-e-ceci-AB12"],
        archived=False,
        is_recipe=True,
        confidence=0.95,
        extracted_at=_EXTRACTED_AT,
        model_used="gpt-5.4-mini-2026-03-17",
        prompt_version="2",
    )


def _payload() -> ExtractedRecipe:
    """Build a minimal valid extraction payload."""
    return ExtractedRecipe(
        title="Carbonara",
        ingredients=["guanciale"],
        instructions=["cook"],
        dish_type="pasta",
        meal_type="lunch",
        cuisine_type="italian",
        difficulty="easy",
        course="primo",
        mediterranean_categories=[],
        proteins=["uova"],
        vegetables=[],
        grains_starches=["pasta"],
        herbs_spices=[],
        cooking_methods=["boil"],
        equipment=["pot"],
        prep_time="10m",
        cook_time="15m",
        total_time="25m",
        servings="2",
        temperature="hot",
        texture=["creamy"],
        flavor_profile=["savory"],
        dietary_tags=[],
        health_tags=[],
        season=[],
        occasion=[],
        skill_level="home",
        style_tags=[],
        prep_style=[],
        is_recipe=True,
        confidence=0.9,
    )


def _extraction(
    *,
    prompt_version: str,
    kind: Literal["batch", "repair", "categories", "paste"] = "batch",
) -> Extraction:
    """Build an extraction for recipe ABC at a given prompt version."""
    return Extraction(
        id=None,
        recipe_code="ABC",
        prompt_version=prompt_version,
        model="gpt-5.4-mini-2026-03-17",
        batch_id=None,
        kind=kind,
        extracted_at=_EXTRACTED_AT,
        payload=_payload(),
    )


def test_recipe_round_trips_fully(engine: Engine) -> None:
    """A saved recipe reloads equal, with enums, JSON lists, and frozenset intact."""
    repo = RecipeRepository(engine)
    original = _full_recipe()

    repo.save(original)
    loaded = repo.get("ABC")

    assert loaded == original
    assert loaded is not None
    assert loaded.author_username == "chef_test"
    assert loaded.source is RecipeSource.MANUAL
    assert loaded.dish_type is DishType.PASTA
    assert isinstance(loaded.edited_fields, frozenset)
    assert loaded.edited_fields == {"ingredients", "title"}
    assert loaded.mediterranean_categories[1].category is MedCategory.PROCESSED_MEAT
    assert loaded.mediterranean_categories[1].servings == _SECONDARY_SERVINGS


def test_archived_flag_round_trips(engine: Engine) -> None:
    """The archived flag persists so a save can hide a recipe from Browse."""
    repo = RecipeRepository(engine)
    repo.save(_full_recipe().model_copy(update={"archived": True}))

    loaded = repo.get("ABC")
    assert loaded is not None
    assert loaded.archived is True


def test_find_excludes_archived_by_default_and_on_request(engine: Engine) -> None:
    """Find hides archived saves by default; archived=None keeps them, True only."""
    repo = RecipeRepository(engine)
    repo.save(_full_recipe())
    repo.save(_full_recipe().model_copy(update={"code": "ARCH", "archived": True}))

    assert [r.code for r in repo.find()] == ["ABC"]
    assert sorted(r.code for r in repo.find(archived=None)) == ["ABC", "ARCH"]
    assert [r.code for r in repo.find(archived=True)] == ["ARCH"]


def test_save_keeps_the_edit_marker_when_a_reextraction_drops_it(
    engine: Engine,
) -> None:
    """A non-promote save() cannot erase edited_fields; the next promote needs it."""
    repo = RecipeRepository(engine)
    repo.save(
        _full_recipe().model_copy(
            update={
                "base_servings": _EDITED_SERVINGS,
                "edited_fields": frozenset({"base_servings"}),
            },
        ),
    )

    # A later save (e.g. AI re-extraction) that reconstructs the recipe without
    # any edit bookkeeping of its own.
    repo.save(
        _full_recipe().model_copy(
            update={
                "base_servings": _REEXTRACTED_SERVINGS,
                "edited_fields": frozenset(),
            },
        ),
    )

    loaded = repo.get("ABC")
    assert loaded is not None
    assert loaded.edited_fields == {"base_servings"}


def test_missing_title_round_trips_as_missing(engine: Engine) -> None:
    """The NOT NULL column stores absence as empty and reads it back as None."""
    repo = RecipeRepository(engine)
    repo.save(_full_recipe().model_copy(update={"title": None}))

    loaded = repo.get("ABC")

    assert loaded is not None
    assert loaded.title is None


def test_stringified_title_in_storage_reads_back_as_missing(engine: Engine) -> None:
    """Rows written before the ingest fix hold "None"; reads must not show it."""
    repo = RecipeRepository(engine)
    repo.save(_full_recipe())
    with engine.connect() as connection:
        connection.execute(text("UPDATE recipes SET title = 'None' WHERE code = 'ABC'"))
        connection.commit()

    loaded = repo.get("ABC")

    assert loaded is not None
    assert loaded.title is None


def test_search_tolerates_a_missing_title(engine: Engine) -> None:
    """A recipe with no title is still searchable by its other text."""
    repo = RecipeRepository(engine)
    repo.save(_full_recipe().model_copy(update={"title": None}))

    assert [r.code for r in repo.find(q="guanciale")] == ["ABC"]
    assert repo.find(q="carbonara") == []


def test_exists_and_list_all(engine: Engine) -> None:
    """Exists reflects presence; list_all returns saved recipes ordered by code."""
    repo = RecipeRepository(engine)
    assert repo.exists("ABC") is False

    repo.save(_full_recipe())

    assert repo.exists("ABC") is True
    assert [r.code for r in repo.list_all()] == ["ABC"]


def test_list_all_sees_writes_from_another_repository(engine: Engine) -> None:
    """A warm list cache reloads after another repository inserts, edits or deletes.

    The web app and the MCP server each hold a RecipeRepository on the same
    table; a recipe saved through one must reach the other's plan balance.
    """
    web = RecipeRepository(engine)
    mcp = RecipeRepository(engine)
    original = _full_recipe()
    web.save(original)
    assert [r.code for r in web.list_all()] == [original.code]

    mcp.save(original.model_copy(update={"code": "M1"}))
    assert [r.code for r in web.list_all()] == [original.code, "M1"]

    mcp.save(original.model_copy(update={"title": "Renamed"}))
    assert web.list_all()[0].title == "Renamed"

    assert mcp.delete("M1")
    assert [r.code for r in web.list_all()] == [original.code]


def test_find_filters_on_is_recipe(engine: Engine) -> None:
    """is_recipe splits real recipes from inspiration saves; None keeps both."""
    repo = RecipeRepository(engine)
    repo.save(_full_recipe())
    repo.save(
        _full_recipe().model_copy(update={"code": "NOTR", "is_recipe": False}),
    )

    assert [r.code for r in repo.find(is_recipe=True)] == ["ABC"]
    assert [r.code for r in repo.find(is_recipe=False)] == ["NOTR"]
    assert [r.code for r in repo.find()] == ["ABC", "NOTR"]


def test_find_combines_is_recipe_with_other_filters(engine: Engine) -> None:
    """is_recipe narrows within another facet rather than replacing it."""
    repo = RecipeRepository(engine)
    repo.save(_full_recipe())
    repo.save(
        _full_recipe().model_copy(
            update={"code": "SOUP", "dish_type": DishType.SOUP, "is_recipe": False},
        ),
    )

    assert [r.code for r in repo.find(dish_type=DishType.SOUP, is_recipe=True)] == []
    assert [r.code for r in repo.find(dish_type=DishType.SOUP)] == ["SOUP"]


def test_find_filters_on_completeness(engine: Engine) -> None:
    """Complete keeps recipes with both a shopping list and a method."""
    repo = RecipeRepository(engine)
    repo.save(_full_recipe())
    repo.save(_full_recipe().model_copy(update={"code": "NOIN", "instructions": []}))
    repo.save(_full_recipe().model_copy(update={"code": "NOIG", "ingredients": []}))

    assert [r.code for r in repo.find(complete=True)] == ["ABC"]
    assert [r.code for r in repo.find(complete=False)] == ["NOIG", "NOIN"]
    assert len(repo.find()) == _THREE_RECIPES


def test_completeness_is_independent_of_is_recipe(engine: Engine) -> None:
    """The two axes compose: a save can be cookable without being a recipe."""
    repo = RecipeRepository(engine)
    repo.save(_full_recipe().model_copy(update={"code": "SAVE", "is_recipe": False}))

    assert [r.code for r in repo.find(complete=True)] == ["SAVE"]
    assert repo.find(complete=True, is_recipe=True) == []


def _faceted(code: str, *, proteins: list[str], assigned: MedCategory | None) -> Recipe:
    """Build a recipe with the given protein words and one LLM category."""
    categories = [CategoryServing(category=assigned)] if assigned else []
    return _full_recipe().model_copy(
        update={
            "code": code,
            "proteins": proteins,
            "mediterranean_categories": categories,
        },
    )


def test_find_filters_on_protein_facet(engine: Engine) -> None:
    """A protein facet selects the recipes carrying that group."""
    repo = RecipeRepository(engine)
    repo.save(_faceted("FISH", proteins=["salmon"], assigned=MedCategory.FISH))
    repo.save(_faceted("BEEF", proteins=["beef"], assigned=MedCategory.RED_MEAT))
    repo.save(_faceted("NONE", proteins=[], assigned=None))

    matched = repo.find(protein_categories=[MedCategory.FISH])
    assert [r.code for r in matched] == ["FISH"]


def test_find_ors_several_protein_categories(engine: Engine) -> None:
    """Two facets OR together rather than intersecting."""
    repo = RecipeRepository(engine)
    repo.save(_faceted("FISH", proteins=["salmon"], assigned=MedCategory.FISH))
    repo.save(_faceted("BEEF", proteins=["beef"], assigned=MedCategory.RED_MEAT))
    repo.save(_faceted("TOFU", proteins=["tofu"], assigned=None))

    matched = repo.find(
        protein_categories=[MedCategory.FISH, MedCategory.RED_MEAT],
    )
    assert [r.code for r in matched] == ["BEEF", "FISH"]


def test_find_without_protein_categories_keeps_everything(engine: Engine) -> None:
    """None and an empty list both mean no protein filter."""
    repo = RecipeRepository(engine)
    repo.save(_faceted("FISH", proteins=["salmon"], assigned=MedCategory.FISH))
    repo.save(_faceted("NONE", proteins=[], assigned=None))

    assert len(repo.find()) == _TWO_RECIPES
    assert len(repo.find(protein_categories=[])) == _TWO_RECIPES


def test_protein_facet_follows_the_llm_except_for_plant(engine: Engine) -> None:
    """Animal facets come from the LLM; plant protein comes from the words."""
    repo = RecipeRepository(engine)
    # Cured meat the protein words miss entirely, but the LLM tagged.
    repo.save(_faceted("CURED", proteins=["pork"], assigned=MedCategory.PROCESSED_MEAT))
    # Tofu the LLM filed under legumes; the word list supplies plant protein.
    repo.save(_faceted("TOFU", proteins=["tofu"], assigned=MedCategory.LEGUMES))

    processed = repo.find(protein_categories=[MedCategory.PROCESSED_MEAT])
    assert [r.code for r in processed] == ["CURED"]

    plant = repo.find(protein_categories=[MedCategory.PLANT_PROTEIN])
    assert [r.code for r in plant] == ["TOFU"]

    # "pork" maps to red meat by word, but the LLM did not tag it as such.
    assert repo.find(protein_categories=[MedCategory.RED_MEAT]) == []


def _with_ingredients(code: str, ingredients: list[str]) -> Recipe:
    """Build a recipe carrying the given ingredient lines and no caption."""
    return _full_recipe().model_copy(
        update={"code": code, "ingredients": ingredients, "caption": None},
    )


def test_find_ands_every_ingredient_term(engine: Engine) -> None:
    """A recipe must match every chip, not just one of them."""
    repo = RecipeRepository(engine)
    repo.save(_with_ingredients("BOTH", ["300g zucca", "200g tofu"]))
    repo.save(_with_ingredients("ONE", ["300g zucca", "olio"]))

    matched = repo.find(ingredients=["zucca", "tofu"])
    assert [r.code for r in matched] == ["BOTH"]


def test_ingredient_terms_expand_through_synonyms(engine: Engine) -> None:
    """Zucca finds pumpkin and squash, and does not collide with zucchine."""
    repo = RecipeRepository(engine)
    repo.save(_with_ingredients("PUMP", ["500g pumpkin puree"]))
    repo.save(_with_ingredients("SQSH", ["1 butternut squash"]))
    repo.save(_with_ingredients("ZUCC", ["2 zucchine"]))

    matched = repo.find(ingredients=["zucca"])
    assert [r.code for r in matched] == ["PUMP", "SQSH"]


def test_ingredient_terms_match_title_and_caption(engine: Engine) -> None:
    """A term counts if it appears in the title or caption, as q does."""
    repo = RecipeRepository(engine)
    repo.save(
        _with_ingredients("TITL", ["olio"]).model_copy(
            update={"title": "Vellutata di zucca"},
        ),
    )
    repo.save(
        _with_ingredients("CAPT", ["olio"]).model_copy(
            update={"caption": "Con la zucca del mercato"},
        ),
    )
    repo.save(_with_ingredients("NONE", ["olio"]))

    matched = repo.find(ingredients=["zucca"])
    assert [r.code for r in matched] == ["CAPT", "TITL"]


def test_empty_ingredient_list_is_not_a_filter(engine: Engine) -> None:
    """No chips means no ingredient filter."""
    repo = RecipeRepository(engine)
    repo.save(_with_ingredients("ONE", ["olio"]))

    assert len(repo.find(ingredients=[])) == 1


def test_ingredients_and_q_combine(engine: Engine) -> None:
    """The chips and the free-text box narrow together."""
    repo = RecipeRepository(engine)
    repo.save(_with_ingredients("A", ["zucca", "tofu"]))
    repo.save(
        _with_ingredients("B", ["zucca", "tofu"]).model_copy(
            update={"title": "Vellutata"},
        ),
    )

    matched = repo.find(ingredients=["zucca", "tofu"], q="vellutata")
    assert [r.code for r in matched] == ["B"]


def test_extraction_append_and_latest_for(engine: Engine) -> None:
    """Extractions append with ids; latest_for returns the newest, version-aware."""
    RecipeRepository(engine).save(_full_recipe())
    repo = ExtractionRepository(engine)

    first = repo.add(_extraction(prompt_version="1"))
    second = repo.add(_extraction(prompt_version="2"))
    third = repo.add(_extraction(prompt_version="2", kind="repair"))

    assert first.id is not None
    assert second.id is not None
    assert third.id is not None

    latest = repo.latest_for("ABC")
    assert latest is not None
    assert latest.id == third.id

    latest_v1 = repo.latest_for("ABC", prompt_version="1")
    assert latest_v1 is not None
    assert latest_v1.id == first.id

    assert repo.list_versions("ABC") == ["1", "2"]
    assert [e.id for e in repo.for_version("2")] == [second.id, third.id]


def test_user_state_upsert(engine: Engine) -> None:
    """Favourite and notes upsert into one row; all_favorites lists the codes."""
    repo = UserStateRepository(engine)
    assert repo.get("ABC") is None

    repo.set_favorite("ABC", is_favorite=True)
    updated = repo.set_notes("ABC", notes="best carbonara")

    assert updated.is_favorite is True
    assert updated.user_notes == "best carbonara"

    stored = repo.get("ABC")
    assert stored is not None
    assert stored.is_favorite is True
    assert stored.user_notes == "best carbonara"

    repo.set_favorite("XYZ", is_favorite=True)
    assert repo.all_favorites() == ["ABC", "XYZ"]


def test_init_db_backfills_a_missing_target_and_keeps_edits(engine: Engine) -> None:
    """A database seeded before plant_protein existed gains it; edits survive."""
    targets = TargetRepository(engine)
    edited = CategoryTarget(category=MedCategory.FISH, min_servings=3, max_servings=4)
    targets.set_all([edited])
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM targets WHERE category = 'plant_protein'"))
    assert len(targets.list_all()) == len(DEFAULT_TARGETS) - 1

    init_db(engine)
    init_db(engine)

    by_category = {target.category: target for target in targets.list_all()}
    assert set(by_category) == {target.category for target in DEFAULT_TARGETS}
    assert by_category[MedCategory.FISH] == edited
    assert MedCategory.PLANT_PROTEIN in by_category


def test_pantry_item_round_trips_location_and_quantity(
    engine: Engine, home_id: int
) -> None:
    """D31 fields survive a save and read."""
    repo = PantryRepository(engine)
    item = PantryItem(
        name="spinaci",
        kind="fresh",
        location=PantryLocation.FREEZER,
        quantity="1 busta",
    )

    saved = repo.add(item, kitchen_id=home_id)

    assert repo.list_all(kitchen_id=home_id) == [
        item.model_copy(update={"id": saved.id})
    ]


def test_pre_d31_pantry_row_reads_as_unknown_location(
    engine: Engine, home_id: int
) -> None:
    """A row stored before location/quantity existed reads back as unknown / ''."""
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO pantry_items (kitchen_id, name, kind) "
                "VALUES (:kitchen, 'sale', 'staple')",
            ),
            {"kitchen": home_id},
        )

    (item,) = PantryRepository(engine).list_all(kitchen_id=home_id)

    assert item.location is PantryLocation.UNKNOWN
    assert item.quantity == ""


def test_language_defaults_to_italian_and_round_trips(engine: Engine) -> None:
    """A recipe's content language defaults to Italian and a set value persists."""
    repo = RecipeRepository(engine)
    repo.save(_full_recipe())

    stored = repo.get("ABC")
    assert stored is not None
    assert stored.language == "it"

    repo.save(_full_recipe().model_copy(update={"language": "en"}))
    reloaded = repo.get("ABC")
    assert reloaded is not None
    assert reloaded.language == "en"


def test_codes_newest_first_puts_the_latest_addition_on_top(engine: Engine) -> None:
    """Browse order: most recently stored first, whatever the code."""
    repo = RecipeRepository(engine)
    for code in ("ZZZ", "AAA", "MMM"):
        repo.save(
            Recipe(
                code=code,
                pk="1",
                post_url=None,
                caption=None,
                title=code,
                ingredients=["x"],
                instructions=["y"],
            ),
        )

    assert repo.codes_newest_first() == ["MMM", "AAA", "ZZZ"]
    assert [r.code for r in repo.list_all()] == ["AAA", "MMM", "ZZZ"]
