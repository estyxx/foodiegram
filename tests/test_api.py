from collections.abc import Sequence
from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path
from typing import cast
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from dispensa.api import create_app
from dispensa.app import queue_extraction, queue_import
from dispensa.deps import (
    AuthConfig,
    Deps,
    get_caption_fetcher,
    get_openai_client,
    get_recipe_extractor,
)
from dispensa.domain.enums import MedCategory, PendingStatus, RecipeSource
from dispensa.domain.models import CategoryServing, ExtractedRecipe, Recipe
from dispensa.domain.pending import PendingLink
from dispensa.instagram import CaptionFetch, CaptionOutcome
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

_MONDAY = "2024-01-01"
# "/api/recipes/<name>" has three slashes.
_RECIPE_ROUTE_DEPTH = 3
_TUESDAY = "2024-01-02"
_WEDNESDAY = "2024-01-03"
_NEXT_MONDAY = "2024-01-08"
_NEXT_TUESDAY = "2024-01-09"
_SEEDED_TARGETS = 8
_TWO_SERVINGS = 2.0
_UPDATED_MIN = 3.0
_UPDATED_SERVINGS = 4


def _fish_recipe(code: str, *, confidence: float = 0.8) -> Recipe:
    """Build a minimal one-serving fish recipe."""
    return Recipe(
        code=code,
        pk="1",
        post_url=f"https://instagram.com/p/{code}/",
        caption=None,
        title=f"Recipe {code}",
        ingredients=["200g salmon", "2 eggs"],
        instructions=["cook"],
        mediterranean_categories=[CategoryServing(category=MedCategory.FISH)],
        confidence=confidence,
    )


def _inspiration_recipe(code: str) -> Recipe:
    """Build a saved post the extractor judged not to be a recipe."""
    return _fish_recipe(code).model_copy(update={"is_recipe": False})


def _make_deps(engine: Engine) -> Deps:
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


@pytest.fixture
def deps(db_engine: Engine) -> Deps:
    """Repositories wired to the temp SQLite engine."""
    return _make_deps(db_engine)


@pytest.fixture
def client(deps: Deps) -> TestClient:
    """Return a TestClient over an auth-disabled app."""
    return TestClient(create_app(deps=deps))


def _fish_category(body: dict[str, object]) -> dict[str, object]:
    balance = body["balance"]
    assert isinstance(balance, list)
    return next(s for s in balance if s["category"] == MedCategory.FISH.value)


def test_get_plan_returns_balance_and_suggestions(
    client: TestClient,
    deps: Deps,
) -> None:
    """An empty plan reports every target and suggests recipes for the gaps."""
    deps.recipes.save(_fish_recipe("F1"))

    response = client.get(f"/api/plans/{_MONDAY}")

    assert response.status_code == HTTPStatus.OK
    body = response.json()
    assert body["week_start"] == _MONDAY
    assert body["meals"] == []
    assert len(body["balance"]) == _SEEDED_TARGETS
    assert _fish_category(body)["state"] == "under"

    fish_gap = next(
        gap for gap in body["suggestions"] if gap["category"] == MedCategory.FISH.value
    )
    assert [recipe["code"] for recipe in fish_gap["recipes"]] == ["F1"]


def test_non_monday_week_start_is_rejected(client: TestClient) -> None:
    """A non-Monday week_start returns 422."""
    assert client.get(f"/api/plans/{_TUESDAY}").status_code == (
        HTTPStatus.UNPROCESSABLE_ENTITY
    )


def test_post_meal_adds_dishes_and_moves_the_balance(
    client: TestClient,
    deps: Deps,
) -> None:
    """Two POSTs to one slot keep both dishes (D34); a repeat does not duplicate."""
    deps.recipes.save(_fish_recipe("F1"))
    deps.recipes.save(_fish_recipe("F2"))

    first = client.post(
        f"/api/plans/{_MONDAY}/meals",
        json={"day": _MONDAY, "meal": "lunch", "recipe_code": "F1"},
    )
    assert first.status_code == HTTPStatus.OK

    second = client.post(
        f"/api/plans/{_MONDAY}/meals",
        json={"day": _MONDAY, "meal": "lunch", "recipe_code": "F2"},
    )
    assert [meal["recipe_code"] for meal in second.json()["meals"]] == ["F1", "F2"]

    repeat = client.post(
        f"/api/plans/{_MONDAY}/meals",
        json={"day": _MONDAY, "meal": "lunch", "recipe_code": "F2"},
    )
    assert len(repeat.json()["meals"]) == _TWO_SERVINGS

    body = client.get(f"/api/plans/{_MONDAY}").json()
    assert _fish_category(body)["planned"] == _TWO_SERVINGS
    assert _fish_category(body)["state"] == "ok"


def test_put_meal_swaps_one_dish_by_id(client: TestClient, deps: Deps) -> None:
    """PUT by id replaces that dish only; a sibling's recipe or a bad id is refused."""
    deps.recipes.save(_fish_recipe("F1"))
    deps.recipes.save(_fish_recipe("F2"))
    deps.recipes.save(_fish_recipe("F3"))
    for code in ("F1", "F2"):
        client.post(
            f"/api/plans/{_MONDAY}/meals",
            json={"day": _MONDAY, "meal": "dinner", "recipe_code": code},
        )
    meals = client.get(f"/api/plans/{_MONDAY}").json()["meals"]
    first_id = meals[0]["id"]

    swapped = client.put(
        f"/api/plans/{_MONDAY}/meals/{first_id}",
        json={"recipe_code": "F3", "portions": 4},
    )
    assert swapped.status_code == HTTPStatus.OK
    assert [(m["recipe_code"], m["portions"]) for m in swapped.json()["meals"]] == [
        ("F3", 4),
        ("F2", 2),
    ]

    clash = client.put(
        f"/api/plans/{_MONDAY}/meals/{first_id}",
        json={"recipe_code": "F2"},
    )
    assert clash.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    missing = client.put(
        f"/api/plans/{_MONDAY}/meals/999999",
        json={"recipe_code": "F1"},
    )
    assert missing.status_code == HTTPStatus.NOT_FOUND


def test_move_meal_changes_slot_and_keeps_the_dish(
    client: TestClient,
    deps: Deps,
) -> None:
    """A dish moves to another day and slot with its portions; clashes are refused."""
    deps.recipes.save(_fish_recipe("F1"))
    deps.recipes.save(_fish_recipe("F2"))
    client.post(
        f"/api/plans/{_MONDAY}/meals",
        json={"day": _MONDAY, "meal": "lunch", "recipe_code": "F1"},
    )
    client.post(
        f"/api/plans/{_MONDAY}/meals",
        json={"day": _WEDNESDAY, "meal": "dinner", "recipe_code": "F1"},
    )
    client.post(
        f"/api/plans/{_MONDAY}/meals",
        json={
            "day": _MONDAY,
            "meal": "lunch",
            "recipe_code": "F2",
            "portions": _UPDATED_SERVINGS,
        },
    )
    meals = client.get(f"/api/plans/{_MONDAY}").json()["meals"]
    by_code = {(m["recipe_code"], m["day"]): m["id"] for m in meals}
    f2_id = by_code[("F2", _MONDAY)]
    f1_id = by_code[("F1", _MONDAY)]

    moved = client.post(
        f"/api/plans/{_MONDAY}/meals/{f2_id}/move",
        json={"day": _TUESDAY, "meal": "dinner"},
    )
    assert moved.status_code == HTTPStatus.OK
    f2 = next(m for m in moved.json()["meals"] if m["id"] == f2_id)
    assert (f2["day"], f2["meal"], f2["recipe_code"], f2["portions"]) == (
        _TUESDAY,
        "dinner",
        "F2",
        _UPDATED_SERVINGS,
    )

    # Wednesday dinner already holds F1, so F1 cannot join it a second time.
    clash = client.post(
        f"/api/plans/{_MONDAY}/meals/{f1_id}/move",
        json={"day": _WEDNESDAY, "meal": "dinner"},
    )
    assert clash.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    # A day in another week moves the dish into that week's plan.
    next_week = client.post(
        f"/api/plans/{_MONDAY}/meals/{f1_id}/move",
        json={"day": _NEXT_TUESDAY, "meal": "lunch"},
    )
    assert next_week.status_code == HTTPStatus.OK
    assert f1_id not in [m["id"] for m in next_week.json()["meals"]]
    arrived = client.get(f"/api/plans/{_NEXT_MONDAY}").json()["meals"]
    assert [(m["id"], m["day"], m["meal"]) for m in arrived] == [
        (f1_id, _NEXT_TUESDAY, "lunch"),
    ]

    # Moving back finds next week's dish by the week it now lives in, and a
    # clash there is refused like a clash at home.
    back_clash = client.post(
        f"/api/plans/{_NEXT_MONDAY}/meals/{f1_id}/move",
        json={"day": _WEDNESDAY, "meal": "dinner"},
    )
    assert back_clash.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    missing = client.post(
        f"/api/plans/{_MONDAY}/meals/999999/move",
        json={"day": _TUESDAY, "meal": "lunch"},
    )
    assert missing.status_code == HTTPStatus.NOT_FOUND


def test_delete_meal(client: TestClient, deps: Deps) -> None:
    """A meal can be deleted by id; deleting a missing id is 404."""
    deps.recipes.save(_fish_recipe("F1"))
    created = client.post(
        f"/api/plans/{_MONDAY}/meals",
        json={"day": _MONDAY, "meal": "lunch", "recipe_code": "F1"},
    ).json()
    meal_id = created["meals"][0]["id"]

    deleted = client.delete(f"/api/plans/{_MONDAY}/meals/{meal_id}")
    assert deleted.status_code == HTTPStatus.OK
    assert deleted.json()["meals"] == []

    missing = client.delete(f"/api/plans/{_MONDAY}/meals/{meal_id}")
    assert missing.status_code == HTTPStatus.NOT_FOUND


def test_post_meal_rejects_an_unknown_recipe_code(client: TestClient) -> None:
    """Slotting a code that is not in the library is a 404, and nothing is stored."""
    response = client.post(
        f"/api/plans/{_MONDAY}/meals",
        json={"day": _MONDAY, "meal": "lunch", "recipe_code": "NOPE"},
    )
    assert response.status_code == HTTPStatus.NOT_FOUND
    assert client.get(f"/api/plans/{_MONDAY}").json()["meals"] == []


def test_post_meal_rejects_a_day_outside_the_week(
    client: TestClient,
    deps: Deps,
) -> None:
    """A day from another week is a 422 with the valid range in the detail."""
    deps.recipes.save(_fish_recipe("F1"))
    response = client.post(
        f"/api/plans/{_MONDAY}/meals",
        json={"day": "2024-01-08", "meal": "lunch", "recipe_code": "F1"},
    )
    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert "outside the week" in response.json()["detail"]


def test_pantry_crud(client: TestClient) -> None:
    """Pantry items can be created, listed, and deleted."""
    created = client.post(
        "/api/pantry",
        json={"name": "olive oil", "kind": "staple"},
    )
    assert created.status_code == HTTPStatus.CREATED
    item_id = created.json()["id"]

    listed = client.get("/api/pantry").json()
    assert [item["name"] for item in listed] == ["olive oil"]

    assert client.delete(f"/api/pantry/{item_id}").status_code == (HTTPStatus.NO_CONTENT)
    assert client.get("/api/pantry").json() == []
    assert client.delete(f"/api/pantry/{item_id}").status_code == HTTPStatus.NOT_FOUND


def test_pantry_item_carries_location_and_quantity(client: TestClient) -> None:
    """D31: location and free-text quantity are accepted and returned."""
    created = client.post(
        "/api/pantry",
        json={
            "name": "ceci",
            "kind": "fresh",
            "location": "fridge",
            "quantity": "mezzo barattolo",
        },
    ).json()
    assert created["location"] == "fridge"
    assert created["quantity"] == "mezzo barattolo"

    rejected = client.post(
        "/api/pantry",
        json={"name": "ceci", "kind": "fresh", "location": "garage"},
    )
    assert rejected.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_targets_seeded_and_updatable(client: TestClient) -> None:
    """Targets are seeded on init and updatable via PUT."""
    seeded = client.get("/api/targets").json()
    assert len(seeded) == _SEEDED_TARGETS

    updated = client.put(
        "/api/targets",
        json={
            "targets": [
                {
                    "category": MedCategory.FISH.value,
                    "min_servings": 3,
                    "max_servings": 4,
                },
            ],
        },
    )
    assert updated.status_code == HTTPStatus.OK
    fish = next(t for t in updated.json() if t["category"] == MedCategory.FISH.value)
    assert fish["min_servings"] == _UPDATED_MIN


def test_targets_reject_unknown_category(client: TestClient) -> None:
    """An unknown target category is rejected with 422."""
    response = client.put(
        "/api/targets",
        json={"targets": [{"category": "nope", "min_servings": 1, "max_servings": 2}]},
    )
    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_shopping_list_lists_missing_ingredients(
    client: TestClient,
    deps: Deps,
) -> None:
    """Planned ingredients not in the pantry appear in the shopping list."""
    deps.recipes.save(_fish_recipe("F1"))
    client.post(
        f"/api/plans/{_MONDAY}/meals",
        json={"day": _MONDAY, "meal": "lunch", "recipe_code": "F1"},
    )

    groups = client.get(f"/api/plans/{_MONDAY}/shopping-list").json()
    names = {item["name"] for group in groups for item in group["items"]}
    assert "salmon" in names


def test_favourite_and_notes_round_trip(client: TestClient, deps: Deps) -> None:
    """PATCH persists favourite/notes to user_state and reads them back."""
    deps.recipes.save(_fish_recipe("F1"))

    patched = client.patch(
        "/api/recipes/F1",
        json={"is_favorite": True, "user_notes": "weeknight winner"},
    )
    assert patched.status_code == HTTPStatus.OK
    assert patched.json()["is_favorite"] is True
    assert patched.json()["user_notes"] == "weeknight winner"

    detail = client.get("/api/recipes/F1").json()
    assert detail["is_favorite"] is True
    assert detail["user_notes"] == "weeknight winner"

    only_favs = client.get("/api/recipes", params={"is_favorite": "true"}).json()
    assert [r["code"] for r in only_favs] == ["F1"]
    assert only_favs[0]["is_favorite"] is True

    client.patch("/api/recipes/F1", json={"is_favorite": False})
    assert client.get("/api/recipes", params={"is_favorite": "true"}).json() == []


def test_create_custom_recipe_persists_manual_source(client: TestClient) -> None:
    """POST /api/recipes saves a hand-authored draft as a MANUAL recipe."""
    created = client.post(
        "/api/recipes",
        json={
            "title": "Pasta e ceci",
            "ingredients": ["200g ceci", "160g pasta"],
            "instructions": ["Cook the chickpeas", "Add the pasta"],
            "mediterranean_categories": [{"category": "legumes", "servings": 2.0}],
        },
    )
    assert created.status_code == HTTPStatus.CREATED
    body = created.json()
    assert body["source"] == "manual"
    assert body["post_url"] is None
    assert body["code"].startswith("m-pasta-e-ceci-")
    assert [c["source"] for c in body["mediterranean_categories"]] == ["manual"]

    detail = client.get(f"/api/recipes/{body['code']}").json()
    assert detail["title"] == "Pasta e ceci"
    assert detail["is_favorite"] is False


def test_create_custom_recipe_records_inspired_by(
    client: TestClient,
    deps: Deps,
) -> None:
    """inspired_by may point at a saved post the extractor judged not a recipe (D24)."""
    deps.recipes.save(_inspiration_recipe("N1"))

    created = client.post(
        "/api/recipes",
        json={
            "title": "My version",
            "ingredients": ["stuff"],
            "instructions": ["do it"],
            "inspired_by": ["N1"],
        },
    )
    assert created.status_code == HTTPStatus.CREATED

    detail = client.get(f"/api/recipes/{created.json()['code']}").json()
    assert detail["inspired_by"] == ["N1"]


def test_create_custom_recipe_rejects_a_malformed_draft(client: TestClient) -> None:
    """A draft missing required fields is a 422, not a save."""
    response = client.post("/api/recipes", json={"title": "No body"})
    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_patch_base_servings_marks_recipe_edited(
    client: TestClient,
    deps: Deps,
) -> None:
    """A recipe-field PATCH persists and flags the recipe as user-edited."""
    deps.recipes.save(_fish_recipe("F1"))

    patched = client.patch("/api/recipes/F1", json={"base_servings": 4})
    assert patched.status_code == HTTPStatus.OK

    detail = client.get("/api/recipes/F1").json()
    assert detail["base_servings"] == _UPDATED_SERVINGS
    assert "base_servings" in detail["edited_fields"]


def test_recipe_index_carries_server_derived_filter_fields(
    client: TestClient,
    deps: Deps,
) -> None:
    """D27: one payload with facets, completeness, search text and synonyms."""
    deps.recipes.save(
        _fish_recipe("F1").model_copy(
            update={"caption": "Salmone al FORNO", "proteins": ["tofu"]},
        ),
    )
    deps.recipes.save(_inspiration_recipe("I1"))
    client.patch("/api/recipes/F1", json={"is_favorite": True})

    body = client.get("/api/recipes/index").json()

    by_code = {entry["code"]: entry for entry in body["recipes"]}
    # Newest first: I1 was saved after F1.
    assert list(by_code) == ["I1", "F1"]
    fish = by_code["F1"]
    assert fish["is_favorite"] is True
    assert fish["is_recipe"] is True
    # facets_for: the LLM category plus plant_protein derived from "tofu".
    assert fish["facets"] == ["fish", "plant_protein"]
    # category_servings_for: the plan's chip weights, fallback included.
    assert fish["category_servings"] == [
        {"category": "fish", "servings": 1.0},
        {"category": "plant_protein", "servings": 1.0},
    ]
    assert "salmone al forno" in fish["search_text"]
    assert by_code["I1"]["is_recipe"] is False
    assert ["ceci", "chickpea", "chickpeas", "garbanzo", "garbanzos"] in body["synonyms"]


def test_list_recipes_filters_on_is_recipe(client: TestClient, deps: Deps) -> None:
    """The is_recipe parameter selects a segment; omitting it returns both."""
    deps.recipes.save(_fish_recipe("F1"))
    deps.recipes.save(_inspiration_recipe("N1"))

    only_recipes = client.get("/api/recipes", params={"is_recipe": "true"}).json()
    assert [r["code"] for r in only_recipes] == ["F1"]

    only_saves = client.get("/api/recipes", params={"is_recipe": "false"}).json()
    assert [r["code"] for r in only_saves] == ["N1"]

    everything = client.get("/api/recipes").json()
    assert {r["code"] for r in everything} == {"F1", "N1"}


def test_recipe_counts_report_every_segment(client: TestClient, deps: Deps) -> None:
    """The count endpoint returns each segment total under the active facets."""
    deps.recipes.save(_fish_recipe("F1"))
    deps.recipes.save(_fish_recipe("F2"))
    deps.recipes.save(_inspiration_recipe("N1"))

    body = client.get("/api/recipes/count").json()
    assert body == {"complete": 2, "recipes": 2, "all_saves": 3}

    # A facet shared with /recipes narrows every total the same way.
    client.patch("/api/recipes/F1", json={"is_favorite": True})
    favourites_only = client.get(
        "/api/recipes/count",
        params={"is_favorite": "true"},
    ).json()
    assert favourites_only == {"complete": 1, "recipes": 1, "all_saves": 1}


def test_complete_filter_separates_cookable_from_half_extracted(
    client: TestClient,
    deps: Deps,
) -> None:
    """Complete keeps recipes with both a shopping list and a method."""
    deps.recipes.save(_fish_recipe("FULL"))
    deps.recipes.save(_fish_recipe("NOMETHOD").model_copy(update={"instructions": []}))
    deps.recipes.save(_fish_recipe("EMPTY").model_copy(update={"ingredients": []}))

    cookable = client.get("/api/recipes", params={"complete": "true"}).json()
    assert [r["code"] for r in cookable] == ["FULL"]

    gaps = client.get("/api/recipes", params={"complete": "false"}).json()
    assert {r["code"] for r in gaps} == {"NOMETHOD", "EMPTY"}

    everything = client.get("/api/recipes").json()
    assert {r["code"] for r in everything} == {"FULL", "NOMETHOD", "EMPTY"}


def test_segment_counts_nest(client: TestClient, deps: Deps) -> None:
    """Each tier is a subset of the next: complete, then recipes, then saves."""
    deps.recipes.save(_fish_recipe("FULL"))
    deps.recipes.save(_fish_recipe("NOMETHOD").model_copy(update={"instructions": []}))
    deps.recipes.save(_inspiration_recipe("N1"))

    body = client.get("/api/recipes/count").json()

    assert body == {"complete": 1, "recipes": 2, "all_saves": 3}


def test_summary_reports_both_halves_of_completeness(
    client: TestClient,
    deps: Deps,
) -> None:
    """A card can tell "no method recorded" from "nothing recorded"."""
    deps.recipes.save(_fish_recipe("NOMETHOD").model_copy(update={"instructions": []}))

    summary = client.get("/api/recipes").json()[0]

    assert summary["has_ingredients"] is True
    assert summary["has_instructions"] is False


def test_semantic_search_empty_query_returns_no_results(
    client: TestClient,
    deps: Deps,
) -> None:
    """An empty q returns [] without needing to embed anything."""
    deps.recipes.save(_fish_recipe("F1"))
    client.app.dependency_overrides[get_openai_client] = lambda: MagicMock()  # type: ignore[attr-defined]  # reason: TestClient wraps a FastAPI app

    response = client.get("/api/recipes/semantic")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == []


def test_semantic_search_ranks_by_similarity_and_reports_score(
    client: TestClient,
    deps: Deps,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Results come back in ranked order, each carrying its similarity score."""
    deps.recipes.save(_fish_recipe("CLOSE"))
    deps.recipes.save(_fish_recipe("FAR"))
    deps.recipes.save_embedding("CLOSE", [1.0, 0.0, 0.0], model="text-embedding-3-small")
    deps.recipes.save_embedding("FAR", [0.0, 1.0, 0.0], model="text-embedding-3-small")
    monkeypatch.setattr(
        "dispensa.app.search_recipes.embed_texts",
        lambda _texts, *, client, model: [[1.0, 0.0, 0.0]],  # noqa: ARG005
    )
    client.app.dependency_overrides[get_openai_client] = lambda: MagicMock()  # type: ignore[attr-defined]  # reason: TestClient wraps a FastAPI app

    response = client.get("/api/recipes/semantic", params={"q": "salmon dinner"})

    assert response.status_code == HTTPStatus.OK
    body = response.json()
    assert [r["code"] for r in body] == ["CLOSE", "FAR"]
    assert body[0]["score"] > body[1]["score"]


def _protein_recipe(
    code: str,
    *,
    proteins: list[str],
    assigned: MedCategory | None,
) -> Recipe:
    """Build a recipe with the given protein words and one LLM category."""
    categories = [CategoryServing(category=assigned)] if assigned else []
    return _fish_recipe(code).model_copy(
        update={"proteins": proteins, "mediterranean_categories": categories},
    )


def test_protein_category_facet_filters_and_ors(client: TestClient, deps: Deps) -> None:
    """A protein facet selects its group; repeating the parameter ORs the groups."""
    deps.recipes.save(_protein_recipe("TOFU", proteins=["tofu"], assigned=None))
    deps.recipes.save(
        _protein_recipe("SALM", proteins=["salmon"], assigned=MedCategory.FISH),
    )
    deps.recipes.save(
        _protein_recipe("BEEF", proteins=["beef"], assigned=MedCategory.RED_MEAT),
    )

    plant = client.get("/api/recipes", params={"protein_category": "plant_protein"})
    assert [r["code"] for r in plant.json()] == ["TOFU"]

    both = client.get(
        "/api/recipes",
        params=[("protein_category", "plant_protein"), ("protein_category", "fish")],
    )
    assert [r["code"] for r in both.json()] == ["SALM", "TOFU"]


def test_unknown_protein_category_is_ignored(client: TestClient, deps: Deps) -> None:
    """An invalid facet value is dropped rather than raising a 500."""
    deps.recipes.save(_protein_recipe("TOFU", proteins=["tofu"], assigned=None))

    response = client.get("/api/recipes", params={"protein_category": "unicorn"})
    assert response.status_code == HTTPStatus.OK
    assert [r["code"] for r in response.json()] == ["TOFU"]

    # A valid value alongside an invalid one still filters on the valid one.
    mixed = client.get(
        "/api/recipes",
        params=[("protein_category", "unicorn"), ("protein_category", "fish")],
    )
    assert mixed.json() == []


def test_processed_meat_facet_reads_the_llm_tag(client: TestClient, deps: Deps) -> None:
    """Cured meat has no protein word, so the facet relies on the LLM category."""
    deps.recipes.save(
        _protein_recipe("CURED", proteins=["pork"], assigned=MedCategory.PROCESSED_MEAT),
    )
    deps.recipes.save(
        _protein_recipe("ROAST", proteins=["pork"], assigned=MedCategory.RED_MEAT),
    )

    response = client.get("/api/recipes", params={"protein_category": "processed_meat"})

    assert [r["code"] for r in response.json()] == ["CURED"]


def test_recipe_counts_respect_the_protein_facet(client: TestClient, deps: Deps) -> None:
    """The count endpoint narrows by the same facet the list uses."""
    deps.recipes.save(_protein_recipe("TOFU", proteins=["tofu"], assigned=None))
    deps.recipes.save(
        _protein_recipe("SALM", proteins=["salmon"], assigned=MedCategory.FISH),
    )
    deps.recipes.save(
        _protein_recipe("NOTR", proteins=["tofu"], assigned=None).model_copy(
            update={"is_recipe": False},
        ),
    )

    body = client.get(
        "/api/recipes/count",
        params={"protein_category": "plant_protein"},
    ).json()

    assert body == {"complete": 1, "recipes": 1, "all_saves": 2}


def _ingredient_recipe(code: str, ingredients: list[str]) -> Recipe:
    """Build a recipe carrying the given ingredient lines."""
    return _fish_recipe(code).model_copy(update={"ingredients": ingredients})


def test_ingredient_chips_and_together(client: TestClient, deps: Deps) -> None:
    """Repeating ingredient requires every term, and expands through synonyms."""
    deps.recipes.save(_ingredient_recipe("BOTH", ["300g zucca", "200g tofu"]))
    deps.recipes.save(_ingredient_recipe("PUMP", ["pumpkin puree", "tofu"]))
    deps.recipes.save(_ingredient_recipe("ONE", ["300g zucca"]))

    response = client.get(
        "/api/recipes",
        params=[("ingredient", "zucca"), ("ingredient", "tofu")],
    )

    assert [r["code"] for r in response.json()] == ["BOTH", "PUMP"]


def test_blank_ingredient_values_are_ignored(client: TestClient, deps: Deps) -> None:
    """An empty chip does not collapse the result set."""
    deps.recipes.save(_ingredient_recipe("ONE", ["300g zucca"]))

    response = client.get("/api/recipes", params={"ingredient": "  "})

    assert response.status_code == HTTPStatus.OK
    assert [r["code"] for r in response.json()] == ["ONE"]


def test_recipe_counts_respect_ingredient_chips(client: TestClient, deps: Deps) -> None:
    """The count endpoint narrows by the chips too, so "Show N" tracks them."""
    deps.recipes.save(_ingredient_recipe("BOTH", ["zucca", "tofu"]))
    deps.recipes.save(_ingredient_recipe("ONE", ["zucca"]))

    body = client.get(
        "/api/recipes/count",
        params=[("ingredient", "zucca"), ("ingredient", "tofu")],
    ).json()

    assert body == {"complete": 1, "recipes": 1, "all_saves": 1}


def test_recipe_count_route_is_not_read_as_a_code(client: TestClient) -> None:
    """/recipes/count resolves to the count endpoint, not the detail route."""
    response = client.get("/api/recipes/count")

    assert response.status_code == HTTPStatus.OK
    assert "complete" in response.json()


def _credentialed_client(engine: Engine, creds: Sequence[str]) -> TestClient:
    deps = _make_deps(engine)
    app = create_app(deps=deps, auth=AuthConfig(username=creds[0], password=creds[1]))
    return TestClient(app)


def test_basic_auth_blocks_and_allows(db_engine: Engine) -> None:
    """With auth enabled, missing creds get 401 and correct creds pass."""
    client = _credentialed_client(db_engine, ("user", "pass"))

    unauthorized = client.get("/api/targets")
    assert unauthorized.status_code == HTTPStatus.UNAUTHORIZED
    assert unauthorized.headers["WWW-Authenticate"] == 'Basic realm="dispensa"'

    # Before the successful login: that sets a session cookie which would
    # (rightly) authorize every later request from this client.
    wrong = client.get("/api/targets", auth=("user", "nope"))
    assert wrong.status_code == HTTPStatus.UNAUTHORIZED

    ok = client.get("/api/targets", auth=("user", "pass"))
    assert ok.status_code == HTTPStatus.OK


def test_recipe_detail_is_reachable_without_credentials(db_engine: Engine) -> None:
    """A single recipe's GET stays public so its own link needs no password."""
    deps = _make_deps(db_engine)
    deps.recipes.save(_fish_recipe("SHR1"))
    client = _credentialed_client(db_engine, ("user", "pass"))

    response = client.get("/api/recipes/SHR1")

    assert response.status_code == HTTPStatus.OK
    assert response.json()["code"] == "SHR1"


def test_shared_recipe_hides_the_owners_notes_and_favourite(db_engine: Engine) -> None:
    """A visitor reading a shared link gets the recipe, never the owner's layer."""
    deps = _make_deps(db_engine)
    deps.recipes.save(_fish_recipe("SHR3"))
    deps.user_state.set_favorite("SHR3", is_favorite=True)
    deps.user_state.set_notes("SHR3", notes="less salt next time")
    client = _credentialed_client(db_engine, ("user", "pass"))

    body = client.get("/api/recipes/SHR3").json()

    assert body["title"] == "Recipe SHR3"
    assert body["ingredients"] == ["200g salmon", "2 eggs"]
    assert body["is_favorite"] is False
    assert body["user_notes"] is None


def test_owner_still_sees_notes_and_favourite_on_a_recipe(db_engine: Engine) -> None:
    """With credentials the same GET carries the owner's notes and favourite."""
    deps = _make_deps(db_engine)
    deps.recipes.save(_fish_recipe("SHR4"))
    deps.user_state.set_favorite("SHR4", is_favorite=True)
    deps.user_state.set_notes("SHR4", notes="less salt next time")
    client = _credentialed_client(db_engine, ("user", "pass"))

    body = client.get("/api/recipes/SHR4", auth=("user", "pass")).json()

    assert body["is_favorite"] is True
    assert body["user_notes"] == "less salt next time"


def test_wrong_password_on_a_shared_recipe_is_a_visitor(db_engine: Engine) -> None:
    """Bad credentials on the public GET still read the recipe, as a visitor."""
    deps = _make_deps(db_engine)
    deps.recipes.save(_fish_recipe("SHR5"))
    deps.user_state.set_notes("SHR5", notes="private")
    client = _credentialed_client(db_engine, ("user", "pass"))

    response = client.get("/api/recipes/SHR5", auth=("user", "nope"))

    assert response.status_code == HTTPStatus.OK
    assert response.json()["user_notes"] is None
    assert "set-cookie" not in response.headers


def test_recipe_list_still_requires_credentials(db_engine: Engine) -> None:
    """The recipe list (as opposed to one detail page) stays behind the password."""
    client = _credentialed_client(db_engine, ("user", "pass"))

    response = client.get("/api/recipes")

    assert response.status_code == HTTPStatus.UNAUTHORIZED


def test_recipe_count_route_still_requires_credentials(db_engine: Engine) -> None:
    """/recipes/count is not read as a shareable recipe code."""
    client = _credentialed_client(db_engine, ("user", "pass"))

    response = client.get("/api/recipes/count")

    assert response.status_code == HTTPStatus.UNAUTHORIZED


def test_fixed_recipe_routes_all_require_credentials(db_engine: Engine) -> None:
    """Every fixed /api/recipes/<name> GET route stays private, now and later.

    They share a recipe code's shape, so the share-link exemption must not
    swallow them: /index is the whole library and /semantic bills OpenAI.
    """
    app = create_app(
        deps=_make_deps(db_engine),
        auth=AuthConfig(username="user", password="pass"),
    )
    fixed = sorted(
        route.path
        for route in app.routes
        if isinstance(route, APIRoute)
        and "GET" in route.methods
        and route.path.startswith("/api/recipes/")
        and route.path.count("/") == _RECIPE_ROUTE_DEPTH
        and "{" not in route.path
    )
    assert fixed == ["/api/recipes/count", "/api/recipes/index", "/api/recipes/semantic"]
    client = TestClient(app)
    for path in fixed:
        assert client.get(path).status_code == HTTPStatus.UNAUTHORIZED, path


def test_recipe_mutation_still_requires_credentials(db_engine: Engine) -> None:
    """PATCHing a recipe stays owner-only even though its GET is public."""
    deps = _make_deps(db_engine)
    deps.recipes.save(_fish_recipe("SHR2"))
    client = _credentialed_client(db_engine, ("user", "pass"))

    response = client.patch("/api/recipes/SHR2", json={"is_favorite": True})

    assert response.status_code == HTTPStatus.UNAUTHORIZED


def test_spa_shell_is_reachable_without_credentials(db_engine: Engine) -> None:
    """The static app shell loads with no password, so a shared link can open."""
    client = _credentialed_client(db_engine, ("user", "pass"))

    response = client.get("/")

    assert response.status_code == HTTPStatus.OK


def test_recipe_detail_includes_author(client: TestClient, deps: Deps) -> None:
    """The detail response exposes the post author's Instagram handle."""
    deps.recipes.save(
        _fish_recipe("F1").model_copy(update={"author_username": "chef_ig"}),
    )

    body = client.get("/api/recipes/F1").json()

    assert body["author_username"] == "chef_ig"


def test_version_endpoint_reports_build(client: TestClient) -> None:
    """The version endpoint returns a package version and a commit field."""
    body = client.get("/api/version").json()

    assert body["version"]
    assert "commit" in body


def test_serves_spa_from_configured_frontend_dir(
    deps: Deps,
    tmp_path: Path,
) -> None:
    """The SPA is served from the injected frontend_dir, not a fixed path."""
    (tmp_path / "index.html").write_text("<h1>hi</h1>", encoding="utf-8")
    client = TestClient(create_app(deps=deps, frontend_dir=tmp_path))

    response = client.get("/")

    assert response.status_code == HTTPStatus.OK
    assert "<h1>hi</h1>" in response.text


class _Clock:
    """A movable wall clock, so cookie expiry is tested without sleeping."""

    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


_THIRTY_DAYS = 30 * 24 * 60 * 60
_COOKIE = "dispensa_session"


def _session_client(
    engine: Engine,
    *,
    clock: _Clock,
    creds: Sequence[str] = ("user", "pass"),
) -> TestClient:
    """Build an auth-enabled client whose session cookie follows clock."""
    app = create_app(
        deps=_make_deps(engine),
        auth=AuthConfig(username=creds[0], password=creds[1]),
        clock=clock,
    )
    return TestClient(app)


def test_basic_login_sets_a_remember_me_cookie(db_engine: Engine) -> None:
    """A valid Basic login also hands the browser a hardened 30-day cookie."""
    client = _session_client(db_engine, clock=_Clock(1_000.0))

    response = client.get("/api/targets", auth=("user", "pass"))

    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{_COOKIE}=")
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert f"Max-Age={_THIRTY_DAYS}" in cookie


def test_cookie_alone_authorizes_later_requests(db_engine: Engine) -> None:
    """After one login, requests with no Authorization header still pass."""
    client = _session_client(db_engine, clock=_Clock(1_000.0))
    client.get("/api/targets", auth=("user", "pass"))

    assert client.get("/api/targets").status_code == HTTPStatus.OK


def test_failed_login_sets_no_cookie(db_engine: Engine) -> None:
    """A wrong password gets a 401 and no session."""
    client = _session_client(db_engine, clock=_Clock(1_000.0))

    response = client.get("/api/targets", auth=("user", "nope"))

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert "set-cookie" not in response.headers


def test_tampered_cookie_is_rejected(db_engine: Engine) -> None:
    """Changing any part of the signed value logs the browser out."""
    client = _session_client(db_engine, clock=_Clock(1_000.0))
    token = client.get("/api/targets", auth=("user", "pass")).cookies[_COOKIE]
    forged = _session_client(db_engine, clock=_Clock(1_000.0))
    forged.cookies.set(_COOKIE, token[:-1] + ("0" if token[-1] != "0" else "1"))

    assert forged.get("/api/targets").status_code == HTTPStatus.UNAUTHORIZED


def test_cookie_expires_without_use(db_engine: Engine) -> None:
    """An unused cookie is good for 30 days from issue, not a second longer."""
    clock = _Clock(1_000.0)
    client = _session_client(db_engine, clock=clock)
    client.get("/api/targets", auth=("user", "pass"))

    clock.now = 1_000.0 + _THIRTY_DAYS + 1
    assert client.get("/api/targets").status_code == HTTPStatus.UNAUTHORIZED


def test_cookie_renews_on_use(db_engine: Engine) -> None:
    """Using the cookie slides its expiry forward, so an active app stays signed in."""
    clock = _Clock(1_000.0)
    client = _session_client(db_engine, clock=clock)
    client.get("/api/targets", auth=("user", "pass"))

    # Used just before the original 30-day expiry: it renews from this moment.
    clock.now = 1_000.0 + _THIRTY_DAYS - 1
    assert client.get("/api/targets").status_code == HTTPStatus.OK

    # Past the original expiry, still valid thanks to that renewal.
    clock.now = 1_000.0 + _THIRTY_DAYS + 1
    assert client.get("/api/targets").status_code == HTTPStatus.OK

    # Left unused beyond a fresh 30 days, it finally lapses.
    clock.now = 1_000.0 + 3 * _THIRTY_DAYS
    assert client.get("/api/targets").status_code == HTTPStatus.UNAUTHORIZED


def test_changing_the_password_invalidates_old_cookies(db_engine: Engine) -> None:
    """A cookie minted under the old password is useless once it changes."""
    old = _session_client(db_engine, clock=_Clock(1_000.0), creds=("user", "old"))
    token = old.get("/api/targets", auth=("user", "old")).cookies[_COOKIE]
    new = _session_client(db_engine, clock=_Clock(1_000.0), creds=("user", "new"))
    new.cookies.set(_COOKIE, token)

    assert new.get("/api/targets").status_code == HTTPStatus.UNAUTHORIZED


def test_cookie_is_marked_secure_behind_a_tls_proxy(db_engine: Engine) -> None:
    """X-Forwarded-Proto: https (FastAPI Cloud's proxy) turns on Secure."""
    client = _session_client(db_engine, clock=_Clock(1_000.0))

    response = client.get(
        "/api/targets",
        auth=("user", "pass"),
        headers={"X-Forwarded-Proto": "https"},
    )

    assert "Secure" in response.headers["set-cookie"]


def test_public_pages_never_issue_a_cookie(db_engine: Engine) -> None:
    """Only a real login mints a session; the open SPA shell does not."""
    client = _session_client(db_engine, clock=_Clock(1_000.0))

    assert "set-cookie" not in client.get("/").headers


def test_pages_are_stored_but_revalidated(db_engine: Engine) -> None:
    """Both the index route and static files carry no-cache."""
    client = _session_client(db_engine, clock=_Clock(1_000.0))

    for path in ("/", "/schiena.html"):
        assert client.get(path).headers["cache-control"] == "no-cache"


def test_static_file_answers_a_conditional_request_with_304(db_engine: Engine) -> None:
    """Revalidation is cheap: an unchanged file is a 304 that keeps no-cache."""
    client = _session_client(db_engine, clock=_Clock(1_000.0))
    etag = client.get("/schiena.html").headers["etag"]

    again = client.get("/schiena.html", headers={"If-None-Match": etag})

    assert again.status_code == HTTPStatus.NOT_MODIFIED
    assert again.headers["cache-control"] == "no-cache"


def test_health_is_public_and_shallow(client: TestClient) -> None:
    """GET /api/health needs no auth and no database — just liveness."""
    response = client.get("/api/health")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ok"}


def test_deep_health_reads_the_database(client: TestClient) -> None:
    """deep=1 performs a real database read and reports it."""
    response = client.get("/api/health?deep=1")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ok", "database": "ok"}


def test_shallow_health_public_but_deep_needs_auth(db_engine: Engine) -> None:
    """With auth on, liveness stays open; the deep check demands the password."""
    client = _credentialed_client(db_engine, ("user", "pass"))

    assert client.get("/api/health").status_code == HTTPStatus.OK
    assert client.get("/api/health?deep=1").status_code == HTTPStatus.UNAUTHORIZED

    ok = client.get("/api/health?deep=1", auth=("user", "pass"))
    assert ok.status_code == HTTPStatus.OK
    assert ok.json() == {"status": "ok", "database": "ok"}


def test_patch_edits_content_and_records_it(client: TestClient, deps: Deps) -> None:
    """PATCH can now fix title/ingredients, and marks them user-owned (16.1)."""
    deps.recipes.save(_fish_recipe("EDIT1"))

    response = client.patch(
        "/api/recipes/EDIT1",
        json={"ingredients": ["300g cod", "1 lemon"], "title": "Baked cod"},
    )

    assert response.status_code == HTTPStatus.OK
    body = response.json()
    assert body["ingredients"] == ["300g cod", "1 lemon"]
    assert body["title"] == "Baked cod"
    assert set(body["edited_fields"]) >= {"ingredients", "title"}


def test_index_excludes_archived_recipes(client: TestClient, deps: Deps) -> None:
    """Archived recipes drop out of the Browse index (16.6)."""
    deps.recipes.save(_fish_recipe("KEEP1"))
    deps.recipes.save(_fish_recipe("ARCH1").model_copy(update={"archived": True}))

    index = client.get("/api/recipes/index").json()
    codes = [entry["code"] for entry in index["recipes"]]

    assert "KEEP1" in codes
    assert "ARCH1" not in codes


def test_delete_removes_a_manual_recipe(client: TestClient, deps: Deps) -> None:
    """A manual recipe can be deleted outright."""
    deps.recipes.save(
        _fish_recipe("MAN1").model_copy(update={"source": RecipeSource.MANUAL}),
    )

    assert client.delete("/api/recipes/MAN1").status_code == HTTPStatus.NO_CONTENT
    assert deps.recipes.get("MAN1") is None


def test_delete_refuses_an_instagram_recipe(client: TestClient, deps: Deps) -> None:
    """An Instagram save is archived, not deleted."""
    deps.recipes.save(_fish_recipe("IG1"))

    assert client.delete("/api/recipes/IG1").status_code == HTTPStatus.CONFLICT
    assert deps.recipes.get("IG1") is not None


def test_delete_unknown_recipe_is_404(client: TestClient) -> None:
    """Deleting a code that does not exist is a 404."""
    assert client.delete("/api/recipes/NOPE").status_code == HTTPStatus.NOT_FOUND


def _ready_link(code: str) -> PendingLink:
    """Build a captioned queue link ready for extraction."""
    return PendingLink(
        code=code,
        url=f"https://www.instagram.com/p/{code}/",
        caption="a pasted caption long enough to extract from",
        status=PendingStatus.READY,
        created_at=datetime.now(tz=UTC),
    )


def test_queue_extract_endpoint_submits_ready_links(
    client: TestClient, deps: Deps, monkeypatch: pytest.MonkeyPatch
) -> None:
    """POST /queue/extract submits the ready links and marks them extracting."""
    deps.pending.add(_ready_link("DQ111111111"))

    def _create(_settings: object, *, input_path: object) -> str:
        _ = input_path
        return "batch_api"

    monkeypatch.setattr(
        queue_extraction, "write_batch_input", lambda _items: Path("unused.jsonl")
    )
    monkeypatch.setattr(queue_extraction, "create_batch", _create)

    response = client.post("/api/instagram/queue/extract")

    assert response.status_code == HTTPStatus.OK
    assert response.json()["count"] == 1
    link = deps.pending.get("DQ111111111")
    assert link is not None
    assert link.status is PendingStatus.EXTRACTING


def test_queue_import_endpoint_returns_count_when_batch_not_ready(
    client: TestClient, deps: Deps, monkeypatch: pytest.MonkeyPatch
) -> None:
    """POST /queue/import wires to the use-case; an unfinished batch imports 0."""
    deps.pending.add(
        _ready_link("DQ222222222").model_copy(
            update={"status": PendingStatus.EXTRACTING, "batch_id": "batch_api"},
        ),
    )
    monkeypatch.setattr(
        queue_import, "fetch_batch_output", lambda _settings, _batch_id: None
    )
    app = cast("FastAPI", client.app)
    app.dependency_overrides[get_openai_client] = _FakeEmbeddingClient

    response = client.post("/api/instagram/queue/import")

    assert response.status_code == HTTPStatus.OK
    assert response.json()["count"] == 0


def test_patch_language_updates_the_recipe(client: TestClient, deps: Deps) -> None:
    """PATCH language changes the recipe's content language and is readable back."""
    deps.recipes.save(_fish_recipe("LANG1"))

    patched = client.patch("/api/recipes/LANG1", json={"language": "en"})

    assert patched.status_code == HTTPStatus.OK
    assert client.get("/api/recipes/LANG1").json()["language"] == "en"


def test_pantry_item_moves_between_sections_and_edits(client: TestClient) -> None:
    """PATCH moves a pantry item to another location and edits its quantity."""
    created = client.post(
        "/api/pantry",
        json={"name": "yogurt", "kind": "fresh", "location": "fridge"},
    )
    item_id = created.json()["id"]

    moved = client.patch(
        f"/api/pantry/{item_id}",
        json={"location": "freezer", "quantity": "2 vasetti"},
    )

    assert moved.status_code == HTTPStatus.OK
    body = moved.json()
    assert body["location"] == "freezer"
    assert body["quantity"] == "2 vasetti"
    assert body["name"] == "yogurt"
    listed = client.get("/api/pantry").json()
    assert listed[0]["location"] == "freezer"


def test_patch_unknown_pantry_item_is_404(client: TestClient) -> None:
    """Editing a pantry item that does not exist is a 404."""
    response = client.patch("/api/pantry/9999", json={"location": "pantry"})
    assert response.status_code == HTTPStatus.NOT_FOUND


def _fake_instagram(client: TestClient, result: CaptionFetch) -> list[str]:
    """Answer every caption lookup with result; return the codes looked up."""
    calls: list[str] = []

    def fetch(code: str, /) -> CaptionFetch:
        calls.append(code)
        return result

    app = cast("FastAPI", client.app)
    app.dependency_overrides[get_caption_fetcher] = lambda: fetch
    return calls


def test_queueing_a_link_reads_its_caption(client: TestClient) -> None:
    """A link with a public caption is ready at once, no paste needed."""
    _fake_instagram(
        client,
        CaptionFetch(
            outcome=CaptionOutcome.FOUND, caption="Pasta e ceci", source="yt-dlp"
        ),
    )

    response = client.post(
        "/api/instagram/queue",
        json={"url": "https://www.instagram.com/p/ABC123/"},
    )

    body = response.json()
    assert response.status_code == HTTPStatus.CREATED
    assert body["status"] == "ready"
    assert body["caption"] == "Pasta e ceci"
    assert body["caption_lookup"] == "found"


def test_a_refused_lookup_still_queues_the_link(client: TestClient) -> None:
    """When Instagram refuses, the link waits for a paste and says why."""
    _fake_instagram(client, CaptionFetch(outcome=CaptionOutcome.LOGIN_WALL))

    body = client.post(
        "/api/instagram/queue",
        json={"url": "https://www.instagram.com/p/ABC123/"},
    ).json()

    assert body["status"] == "new"
    assert body["caption"] is None
    assert body["caption_lookup"] == "login_wall"


def test_a_caption_sent_with_the_link_skips_the_lookup(client: TestClient) -> None:
    """A share sheet that already has the caption never touches Instagram."""
    calls = _fake_instagram(
        client, CaptionFetch(outcome=CaptionOutcome.FOUND, caption="x")
    )

    body = client.post(
        "/api/instagram/queue",
        json={"url": "https://www.instagram.com/p/ABC123/", "caption": " Mine "},
    ).json()

    assert body["caption"] == "Mine"
    assert body["status"] == "ready"
    assert calls == []


def test_caption_lookup_can_be_retried(client: TestClient) -> None:
    """A link that was refused can be looked up again; unknown links are 404."""
    _fake_instagram(client, CaptionFetch(outcome=CaptionOutcome.RATE_LIMITED))
    client.post(
        "/api/instagram/queue", json={"url": "https://www.instagram.com/p/ABC123/"}
    )
    _fake_instagram(client, CaptionFetch(outcome=CaptionOutcome.FOUND, caption="Later"))

    retry = client.post("/api/instagram/queue/ABC123/caption-lookup")
    missing = client.post("/api/instagram/queue/NOPE/caption-lookup")

    assert retry.json()["caption"] == "Later"
    assert retry.json()["caption_lookup"] == "found"
    assert missing.status_code == HTTPStatus.NOT_FOUND


def test_a_link_can_be_queued_without_reading_its_caption(client: TestClient) -> None:
    """After Instagram refuses, the rest of a list is queued without asking it."""
    found = CaptionFetch(outcome=CaptionOutcome.FOUND, caption="x")
    calls = _fake_instagram(client, found)

    body = client.post(
        "/api/instagram/queue",
        json={"url": "https://www.instagram.com/p/ABC123/", "read_caption": False},
    ).json()

    assert body["status"] == "new"
    assert body["caption_lookup"] is None
    assert calls == []


class _VectorItem:
    """One embedding in a fake OpenAI response."""

    def __init__(self, index: int) -> None:
        self.index = index
        self.embedding = [1.0, 0.0]


class _FakeEmbeddingClient:
    """Answer embeddings.create with one vector per input."""

    def __init__(self) -> None:
        self.embeddings = self

    def create(self, *, input: list[str], model: str) -> MagicMock:  # noqa: A002
        """Return an object whose data holds one vector per input."""
        _ = model
        return MagicMock(data=[_VectorItem(i) for i in range(len(input))])


def test_reextract_route_extracts_now_from_new_text(client: TestClient) -> None:
    """Edited notes are extracted at once, the link is imported and embedded."""
    _fake_instagram(client, CaptionFetch(outcome=CaptionOutcome.FOUND, caption="Old"))
    client.post(
        "/api/instagram/queue", json={"url": "https://www.instagram.com/p/ABC123/"}
    )
    inputs: list[str] = []

    def extract(caption: str) -> ExtractedRecipe:
        inputs.append(caption)
        return ExtractedRecipe.model_validate(
            {
                **{name: [] for name in _LIST_FIELDS},
                "title": "Pasta e zucca",
                "ingredients": ["300g zucca"],
                "instructions": ["cuoci"],
                "dish_type": "pasta",
                "meal_type": "lunch",
                "cuisine_type": "italian",
                "difficulty": "easy",
                "prep_time": "",
                "cook_time": "",
                "total_time": "",
                "servings": "2",
                "temperature": "hot",
                "skill_level": "home",
                "is_recipe": True,
                "confidence": 0.9,
            },
        )

    app = cast("FastAPI", client.app)
    app.dependency_overrides[get_recipe_extractor] = lambda: extract
    app.dependency_overrides[get_openai_client] = _FakeEmbeddingClient

    response = client.post(
        "/api/instagram/queue/ABC123/reextract",
        json={"caption": "Ingredients from the comments"},
    )
    detail = client.get("/api/recipes/ABC123").json()
    missing = client.post("/api/instagram/queue/NOPE/reextract", json={"caption": "x"})

    assert response.status_code == HTTPStatus.OK
    assert response.json()["status"] == "imported"
    assert inputs == ["Ingredients from the comments"]
    assert detail["title"] == "Pasta e zucca"
    assert missing.status_code == HTTPStatus.NOT_FOUND


_LIST_FIELDS = (
    "proteins",
    "vegetables",
    "grains_starches",
    "herbs_spices",
    "cooking_methods",
    "equipment",
    "texture",
    "flavor_profile",
    "dietary_tags",
    "health_tags",
    "season",
    "occasion",
    "style_tags",
    "prep_style",
)


def _add_kitchen(client: TestClient, name: str) -> int:
    """Add a kitchen through the API and return its id."""
    body = client.post("/api/kitchens", json={"name": name}).json()
    return int(next(k["id"] for k in body["kitchens"] if k["name"] == name))


def test_settings_start_at_home(client: TestClient) -> None:
    """A fresh install has one kitchen, Home, and you are in it."""
    body = client.get("/api/settings").json()

    assert [(k["name"], k["is_home"], k["is_current"]) for k in body["kitchens"]] == [
        ("Home", True, True),
    ]
    assert body["current_kitchen_id"] == body["kitchens"][0]["id"]


def test_pantry_follows_the_kitchen_you_are_in(client: TestClient) -> None:
    """Away from home, the pantry lists and adds there; home stays as it was."""
    home_id = client.get("/api/settings").json()["current_kitchen_id"]
    client.post("/api/pantry", json={"name": "olio", "kind": "staple"})
    parents_id = _add_kitchen(client, "Mamma e papà")

    switched = client.patch("/api/settings", json={"current_kitchen_id": parents_id})
    client.post("/api/pantry", json={"name": "caffè", "kind": "staple"})

    assert switched.json()["current_kitchen_id"] == parents_id
    assert [i["name"] for i in client.get("/api/pantry").json()] == ["caffè"]
    home = client.get(f"/api/pantry?kitchen_id={home_id}").json()
    assert [i["name"] for i in home] == ["olio"]


def test_shopping_list_subtracts_the_home_pantry_even_away(
    client: TestClient,
    deps: Deps,
) -> None:
    """While you are away, the list still counts what is at home."""
    deps.recipes.save(_fish_recipe("F1"))
    client.post(
        f"/api/plans/{_MONDAY}/meals",
        json={"day": _MONDAY, "meal": "lunch", "recipe_code": "F1"},
    )
    client.post("/api/pantry", json={"name": "salmon", "kind": "fresh"})
    parents_id = _add_kitchen(client, "Mamma e papà")
    client.patch("/api/settings", json={"current_kitchen_id": parents_id})
    client.post("/api/pantry", json={"name": "eggs", "kind": "fresh"})

    groups = client.get(f"/api/plans/{_MONDAY}/shopping-list").json()

    names = {item["name"] for group in groups for item in group["items"]}
    assert "salmon" not in names
    assert "egg" in names


def test_kitchen_names_are_unique_and_home_stays(client: TestClient) -> None:
    """A repeated name or removing Home is refused; an unknown kitchen is 404."""
    home_id = client.get("/api/settings").json()["current_kitchen_id"]
    _add_kitchen(client, "Mamma e papà")

    clash = client.post("/api/kitchens", json={"name": "mamma e papà"})
    no_home = client.delete(f"/api/kitchens/{home_id}")
    missing = client.patch("/api/settings", json={"current_kitchen_id": 9999})

    assert clash.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert no_home.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert missing.status_code == HTTPStatus.NOT_FOUND


def test_removing_a_kitchen_moves_its_items_home(client: TestClient) -> None:
    """Nothing is lost: the items go home, and so do you."""
    parents_id = _add_kitchen(client, "Mamma e papà")
    client.patch("/api/settings", json={"current_kitchen_id": parents_id})
    client.post("/api/pantry", json={"name": "caffè", "kind": "staple"})

    body = client.delete(f"/api/kitchens/{parents_id}").json()

    assert [k["name"] for k in body["kitchens"]] == ["Home"]
    assert body["kitchens"][0]["is_current"] is True
    assert [i["name"] for i in client.get("/api/pantry").json()] == ["caffè"]


def test_renaming_a_kitchen(client: TestClient) -> None:
    """A kitchen can be renamed; Home can be too."""
    parents_id = _add_kitchen(client, "Parents")

    body = client.patch(
        f"/api/kitchens/{parents_id}", json={"name": "Mamma e papà"}
    ).json()

    assert [k["name"] for k in body["kitchens"]] == ["Home", "Mamma e papà"]


def test_pantry_guesses_group_and_place_from_the_name(client: TestClient) -> None:
    """An item added with only a name is grouped and placed; a chosen value wins."""
    guess = client.get("/api/pantry/guess", params={"name": "Paprika affumicata"}).json()
    guessed = client.post(
        "/api/pantry", json={"name": "Ricotta", "kind": "fresh"}
    ).json()
    chosen = client.post(
        "/api/pantry",
        json={"name": "Ricotta", "kind": "fresh", "food_group": "baking"},
    ).json()

    assert guess == {"food_group": "spices", "location": "pantry"}
    assert (guessed["food_group"], guessed["location"]) == ("dairy_eggs", "fridge")
    assert chosen["food_group"] == "baking"


def test_pantry_item_changes_group(client: TestClient) -> None:
    """The group is editable like any other field."""
    created = client.post(
        "/api/pantry", json={"name": "Lievito", "kind": "staple"}
    ).json()

    moved = client.patch(f"/api/pantry/{created['id']}", json={"food_group": "spices"})

    assert created["food_group"] == "baking"
    assert moved.json()["food_group"] == "spices"


def test_pantry_item_running_low_goes_on_the_shopping_list(client: TestClient) -> None:
    """Marking an item low puts it on the week's list; clearing it takes it off."""
    created = client.post(
        "/api/pantry", json={"name": "pepe nero", "kind": "staple"}
    ).json()
    url = "/api/plans/2026-11-30/shopping-list"

    low = client.patch(f"/api/pantry/{created['id']}", json={"running_low": True})
    listed = [item for group in client.get(url).json() for item in group["items"]]
    client.patch(f"/api/pantry/{created['id']}", json={"running_low": False})
    cleared = [item for group in client.get(url).json() for item in group["items"]]

    assert created["running_low"] is False
    assert low.json()["running_low"] is True
    assert [(item["name"], item["running_low"]) for item in listed] == [
        ("black pepper", True)
    ]
    assert cleared == []
