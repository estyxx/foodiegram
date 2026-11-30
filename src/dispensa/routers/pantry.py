from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from dispensa.api_models import (
    PantryGuessOut,
    PantryItemCreate,
    PantryItemOut,
    PantryItemUpdate,
)
from dispensa.app.kitchens import resolve_kitchen
from dispensa.app.pantry import (
    add_pantry_items,
    new_pantry_item,
    remove_pantry_items,
    update_pantry_item,
)
from dispensa.deps import Deps, DepsDep
from dispensa.domain.errors import KitchenNotFoundError, PantryItemNotFoundError
from dispensa.domain.pantry import PantryItem

router = APIRouter(prefix="/api/pantry")


def _to_out(item: PantryItem) -> PantryItemOut:
    """Shape a domain pantry item into its API response."""
    return PantryItemOut(
        id=item.id,
        name=item.name,
        kind=item.kind,
        location=item.location.value,
        food_group=item.food_group.value,
        quantity=item.quantity,
        expires=item.expires,
        running_low=item.running_low,
    )


def _kitchen_id(kitchen_id: int | None, deps: Deps) -> int:
    """Resolve the kitchen a request means (where the owner is, by default)."""
    try:
        return resolve_kitchen(
            kitchen_id, kitchens=deps.kitchens, settings=deps.settings
        ).id
    except KitchenNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/guess")
async def guess_pantry_item(name: str) -> PantryGuessOut:
    """Suggest the group and place for a name, so the add form can prefill them."""
    item = new_pantry_item(
        name,
        kind="fresh",
        food_group=None,
        location=None,
        quantity="",
        expires=None,
    )
    return PantryGuessOut(food_group=item.food_group.value, location=item.location.value)


@router.get("")
async def list_pantry(
    deps: DepsDep, kitchen_id: int | None = None
) -> list[PantryItemOut]:
    """Return one kitchen's items by name: where the owner is, unless named."""
    return [
        _to_out(item)
        for item in deps.pantry.list_all(kitchen_id=_kitchen_id(kitchen_id, deps))
    ]


@router.post("", status_code=201)
async def create_pantry_item(
    body: PantryItemCreate,
    deps: DepsDep,
    kitchen_id: int | None = None,
) -> PantryItemOut:
    """Add an item to a kitchen (where the owner is, unless named)."""
    (item,) = add_pantry_items(
        [
            new_pantry_item(
                body.name,
                kind=body.kind,
                food_group=body.food_group,
                location=body.location,
                quantity=body.quantity,
                expires=body.expires,
            ),
        ],
        kitchen_id=_kitchen_id(kitchen_id, deps),
        pantry=deps.pantry,
    )
    return _to_out(item)


@router.patch("/{item_id}")
async def update_pantry(
    item_id: int,
    body: PantryItemUpdate,
    deps: DepsDep,
) -> PantryItemOut:
    """Apply partial edits to a pantry item (location moves it); 404 if unknown."""
    changes = {field: getattr(body, field) for field in body.model_fields_set}
    try:
        item = update_pantry_item(item_id, changes=changes, pantry=deps.pantry)
    except PantryItemNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _to_out(item)


@router.delete("/{item_id}", status_code=204)
async def delete_pantry_item(item_id: int, deps: DepsDep) -> Response:
    """Delete a pantry item; 404 if it does not exist."""
    try:
        # The id finds the item in any kitchen; the kitchen only shapes the reply.
        remove_pantry_items(
            [item_id], kitchen_id=_kitchen_id(None, deps), pantry=deps.pantry
        )
    except PantryItemNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(status_code=204)
