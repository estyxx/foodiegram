import logging
import re
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import ValidationError

from dispensa.api_models import (
    RecipeCounts,
    RecipeCreate,
    RecipeDetail,
    RecipeIndex,
    RecipeIndexEntry,
    RecipeSummary,
    RecipeUpdate,
    ScaledIngredient,
    ScaleResult,
)
from dispensa.app.revert_field import revert_recipe_field
from dispensa.app.save_custom_recipe import save_custom_recipe
from dispensa.app.search_recipes import search_recipes_semantic
from dispensa.app.update_recipe import RecipeEdit
from dispensa.app.update_recipe import update_recipe as update_recipe_use_case
from dispensa.deps import DepsDep, OpenAIClientDep, OwnerDep
from dispensa.domain.enums import (
    CuisineType,
    Difficulty,
    DishType,
    MealType,
    MedCategory,
    RecipeSource,
)
from dispensa.domain.errors import ExtractionError, RecipeNotFoundError, StorageError
from dispensa.domain.models import Recipe
from dispensa.domain.synonyms import SYNONYM_GROUPS

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

_NUMBER_RE = re.compile(r"\d+\.?\d*")


def _scale_text(raw: str, factor: float) -> str:
    """Replace every number in raw with its value multiplied by factor, 2 dp."""

    def _replace(match: re.Match[str]) -> str:
        return str(round(float(match.group()) * factor, 2))

    return _NUMBER_RE.sub(_replace, raw)


def _first_number(text: str) -> float | None:
    """Return the first numeric value in text, or None."""
    match = _NUMBER_RE.search(text)
    return float(match.group()) if match else None


def _to_enum[T](cls: type[T], value: str) -> T | None:
    """Coerce value to cls; return None if the value is not a valid member."""
    try:
        return cls(value.lower())  # type: ignore[call-arg]  # reason: StrEnum callable
    except ValueError:
        return None


def _protein_categories(values: list[str] | None) -> list[MedCategory] | None:
    """Coerce protein_category values, dropping unknown ones; None if none left."""
    if not values:
        return None
    categories = [
        category
        for value in values
        if (category := _to_enum(MedCategory, value)) is not None
    ]
    return categories or None


def _search_terms(values: list[str] | None) -> list[str] | None:
    """Trim ingredient chip values, dropping blanks; None if nothing is left."""
    if not values:
        return None
    terms = [term for raw in values if (term := raw.strip())]
    return terms or None


def _detail(recipe: Recipe, *, deps: DepsDep) -> RecipeDetail:
    """Build a RecipeDetail, resolving favourite/notes from user_state."""
    state = deps.user_state.get(recipe.code)
    return RecipeDetail.model_validate(
        {
            **recipe.model_dump(),
            "is_favorite": state.is_favorite if state else False,
            "user_notes": state.user_notes if state else None,
        },
    )


def _filtered(
    *,
    deps: DepsDep,
    favourites: set[str],
    cuisine: str | None,
    meal_type: str | None,
    dish_type: str | None,
    difficulty: str | None,
    dietary_tag: str | None,
    protein: str | None,
    protein_category: list[str] | None,
    ingredient: list[str] | None,
    q: str | None,
    is_recipe: bool | None,
    complete: bool | None,
    is_favorite: bool | None,
) -> list[Recipe]:
    """Resolve raw query parameters into the recipes they match."""
    recipes = deps.recipes.find(
        cuisine=_to_enum(CuisineType, cuisine) if cuisine else None,
        meal_type=_to_enum(MealType, meal_type) if meal_type else None,
        dish_type=_to_enum(DishType, dish_type) if dish_type else None,
        difficulty=_to_enum(Difficulty, difficulty) if difficulty else None,
        is_recipe=is_recipe,
        complete=complete,
        protein_categories=_protein_categories(protein_category),
        dietary_tags=[dietary_tag] if dietary_tag else None,
        proteins=[protein] if protein else None,
        ingredients=_search_terms(ingredient),
        q=q,
    )
    if is_favorite is None:
        return recipes
    return [r for r in recipes if (r.code in favourites) == is_favorite]


@router.get("/recipes")
async def list_recipes(
    deps: DepsDep,
    cuisine: Annotated[str | None, Query()] = None,
    meal_type: Annotated[str | None, Query()] = None,
    dish_type: Annotated[str | None, Query()] = None,
    difficulty: Annotated[str | None, Query()] = None,
    dietary_tag: Annotated[str | None, Query()] = None,
    protein: Annotated[str | None, Query()] = None,
    protein_category: Annotated[list[str] | None, Query()] = None,
    ingredient: Annotated[list[str] | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
    is_recipe: Annotated[bool | None, Query()] = None,
    complete: Annotated[bool | None, Query()] = None,
    is_favorite: Annotated[bool | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[RecipeSummary]:
    """Return a filtered, paginated list of recipe summaries."""
    favourites = set(deps.user_state.all_favorites())
    recipes = _filtered(
        deps=deps,
        favourites=favourites,
        cuisine=cuisine,
        meal_type=meal_type,
        dish_type=dish_type,
        difficulty=difficulty,
        dietary_tag=dietary_tag,
        protein=protein,
        protein_category=protein_category,
        ingredient=ingredient,
        q=q,
        is_recipe=is_recipe,
        complete=complete,
        is_favorite=is_favorite,
    )
    page = recipes[offset : offset + limit]
    return [
        RecipeSummary.from_recipe(recipe, is_favorite=recipe.code in favourites)
        for recipe in page
    ]


@router.post("/recipes", status_code=201)
async def create_recipe(body: RecipeCreate, deps: DepsDep) -> RecipeDetail:
    """Save a hand-authored draft as a MANUAL recipe and return the stored recipe."""
    try:
        recipe = save_custom_recipe(body.model_dump(), recipes=deps.recipes)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except StorageError as exc:
        logger.exception("Failed to save custom recipe %r", body.title)
        msg = "Could not persist the custom recipe"
        raise HTTPException(status_code=500, detail=msg) from exc
    return _detail(recipe, deps=deps)


@router.get("/recipes/index")
async def recipe_index(deps: DepsDep) -> RecipeIndex:
    """Return every recipe's slim index entry plus the synonym groups (D27).

    Browse fetches this once per session and does lexical search, facet
    counts and favourites locally; semantic search stays server-side.
    """
    favourites = set(deps.user_state.all_favorites())
    # Browse shows the index in order: newest first, so a fresh import is on top.
    position = {code: i for i, code in enumerate(deps.recipes.codes_newest_first())}
    newest_first = sorted(
        deps.recipes.list_all(),
        key=lambda recipe: position.get(recipe.code, len(position)),
    )
    return RecipeIndex(
        recipes=[
            RecipeIndexEntry.from_recipe_for_index(
                recipe,
                is_favorite=recipe.code in favourites,
            )
            for recipe in newest_first
            if not recipe.archived
        ],
        synonyms=[sorted(term.lower() for term in group) for group in SYNONYM_GROUPS],
    )


@router.get("/recipes/count")
async def count_recipes(
    deps: DepsDep,
    cuisine: Annotated[str | None, Query()] = None,
    meal_type: Annotated[str | None, Query()] = None,
    dish_type: Annotated[str | None, Query()] = None,
    difficulty: Annotated[str | None, Query()] = None,
    dietary_tag: Annotated[str | None, Query()] = None,
    protein: Annotated[str | None, Query()] = None,
    protein_category: Annotated[list[str] | None, Query()] = None,
    ingredient: Annotated[list[str] | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
    is_favorite: Annotated[bool | None, Query()] = None,
) -> RecipeCounts:
    """Return all three segment totals under the given facets."""
    matched = _filtered(
        deps=deps,
        favourites=set(deps.user_state.all_favorites()),
        cuisine=cuisine,
        meal_type=meal_type,
        dish_type=dish_type,
        difficulty=difficulty,
        dietary_tag=dietary_tag,
        protein=protein,
        protein_category=protein_category,
        ingredient=ingredient,
        q=q,
        is_recipe=None,
        complete=None,
        is_favorite=is_favorite,
    )
    # The segments nest, so the widest query answers all three in one pass.
    recipes = [recipe for recipe in matched if recipe.is_recipe]
    return RecipeCounts(
        complete=sum(1 for recipe in recipes if recipe.is_complete),
        recipes=len(recipes),
        all_saves=len(matched),
    )


@router.get("/recipes/semantic")
async def search_recipes_semantic_endpoint(
    deps: DepsDep,
    openai_client: OpenAIClientDep,
    q: Annotated[str, Query()] = "",
    cuisine: Annotated[str | None, Query()] = None,
    meal_type: Annotated[str | None, Query()] = None,
    dish_type: Annotated[str | None, Query()] = None,
    difficulty: Annotated[str | None, Query()] = None,
    dietary_tag: Annotated[str | None, Query()] = None,
    protein: Annotated[str | None, Query()] = None,
    protein_category: Annotated[list[str] | None, Query()] = None,
    ingredient: Annotated[list[str] | None, Query()] = None,
    is_recipe: Annotated[bool | None, Query()] = None,
    complete: Annotated[bool | None, Query()] = None,
    is_favorite: Annotated[bool | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[RecipeSummary]:
    """Rank recipes by meaning against q, under the same facets as /recipes."""
    favourites = set(deps.user_state.all_favorites())
    matches = search_recipes_semantic(
        recipes=deps.recipes,
        client=openai_client,
        query=q,
        cuisine=_to_enum(CuisineType, cuisine) if cuisine else None,
        meal_type=_to_enum(MealType, meal_type) if meal_type else None,
        dish_type=_to_enum(DishType, dish_type) if dish_type else None,
        difficulty=_to_enum(Difficulty, difficulty) if difficulty else None,
        is_recipe=is_recipe,
        complete=complete,
        protein_categories=_protein_categories(protein_category),
        dietary_tags=[dietary_tag] if dietary_tag else None,
        proteins=[protein] if protein else None,
        ingredients=_search_terms(ingredient),
        limit=limit,
    )
    if is_favorite is not None:
        matches = [
            (recipe, score)
            for recipe, score in matches
            if (recipe.code in favourites) == is_favorite
        ]
    return [
        RecipeSummary.from_recipe(
            recipe,
            is_favorite=recipe.code in favourites,
            score=score,
        )
        for recipe, score in matches
    ]


@router.get("/recipes/{code}")
async def get_recipe(code: str, deps: DepsDep, owner: OwnerDep) -> RecipeDetail:
    """Return the full recipe for code, or 404.

    A shared link read by anyone but the owner gets the recipe alone: no notes,
    no favourite.
    """
    recipe = deps.recipes.get(code)
    if recipe is None:
        msg = f"Recipe {code!r} not found"
        raise HTTPException(status_code=404, detail=msg)
    if not owner:
        return RecipeDetail.model_validate(recipe.model_dump())
    return _detail(recipe, deps=deps)


@router.patch("/recipes/{code}")
async def update_recipe(code: str, body: RecipeUpdate, deps: DepsDep) -> RecipeDetail:
    """Apply partial user edits: recipe fields to the recipe, app state to user_state.

    base_servings maps to a Recipe field (added to edited_fields); is_favorite and
    user_notes are per-user app state and are written to user_state instead.
    """
    edit = RecipeEdit.model_validate(body.model_dump(exclude_unset=True))
    try:
        recipe = update_recipe_use_case(
            code,
            edit=edit,
            recipes=deps.recipes,
            user_state=deps.user_state,
        )
    except RecipeNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except StorageError as exc:
        logger.exception("Failed to save recipe %s", code)
        msg = f"Could not persist recipe {code!r}"
        raise HTTPException(status_code=500, detail=msg) from exc
    return _detail(recipe, deps=deps)


@router.delete("/recipes/{code}/edits/{field}")
async def revert_recipe_edit(code: str, field: str, deps: DepsDep) -> RecipeDetail:
    """Revert one hand-edited field to its latest extracted value (D42, 16.3).

    Drops field from edited_fields and restores the extracted value, so promote
    and sync push own it again. 422 if field is not a revertable (extraction)
    field, 404 for an unknown recipe, 409 if there is no extraction to revert to.
    """
    try:
        recipe = revert_recipe_field(
            code,
            field=field,
            recipes=deps.recipes,
            extractions=deps.extractions,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RecipeNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ExtractionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _detail(recipe, deps=deps)


@router.get("/recipes/{code}/scale")
async def scale_recipe(
    code: str,
    deps: DepsDep,
    servings: Annotated[float | None, Query()] = None,
    ingredient: Annotated[str | None, Query()] = None,
    amount: Annotated[float | None, Query()] = None,
) -> ScaleResult:
    """Scale recipe ingredients by target serving count or a reference ingredient."""
    recipe = deps.recipes.get(code)
    if recipe is None:
        msg = f"Recipe {code!r} not found"
        raise HTTPException(status_code=404, detail=msg)

    factor: float
    scaled_servings: float | None

    if servings is not None:
        if recipe.base_servings is None:
            msg = "Recipe has no base_servings; cannot scale by servings"
            raise HTTPException(status_code=422, detail=msg)
        factor = servings / recipe.base_servings
        scaled_servings = servings

    elif ingredient is not None and amount is not None:
        needle = ingredient.lower()
        match = next(
            (ing for ing in recipe.ingredients if needle in ing.lower()),
            None,
        )
        if match is None:
            msg = f"No ingredient matching {ingredient!r} found"
            raise HTTPException(status_code=422, detail=msg)
        qty = _first_number(match)
        if qty is None:
            msg = f"Could not extract a quantity from {match!r}"
            raise HTTPException(status_code=422, detail=msg)
        factor = amount / qty
        scaled_servings = (
            recipe.base_servings * factor if recipe.base_servings is not None else None
        )

    else:
        msg = "Provide either 'servings' or both 'ingredient' and 'amount'"
        raise HTTPException(status_code=422, detail=msg)

    scaled = [
        ScaledIngredient(
            raw_text=ing,
            scaled_text=_scale_text(ing, factor),
            factor=round(factor, 4),
        )
        for ing in recipe.ingredients
    ]

    return ScaleResult(
        code=code,
        factor=round(factor, 4),
        base_servings=recipe.base_servings,
        scaled_servings=(
            round(scaled_servings, 2) if scaled_servings is not None else None
        ),
        ingredients=scaled,
    )


@router.delete("/recipes/{code}", status_code=204)
async def delete_recipe(code: str, deps: DepsDep) -> Response:
    """Delete a manual recipe; an Instagram save is archived, not deleted (D15)."""
    recipe = deps.recipes.get(code)
    if recipe is None:
        raise HTTPException(status_code=404, detail=f"Recipe {code!r} not found")
    if recipe.source is not RecipeSource.MANUAL:
        msg = "Only manual recipes can be deleted; archive an Instagram save instead."
        raise HTTPException(status_code=409, detail=msg)
    deps.recipes.delete(code)
    return Response(status_code=204)
