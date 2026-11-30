import logging
from typing import Annotated, Any

from pydantic import Field

from dispensa.api_models import PantryItemCreate, PantryItemEdit
from dispensa.app.kitchens import kitchen_by_name
from dispensa.app.pantry import add_pantry_items as add_pantry_items_use_case
from dispensa.app.pantry import new_pantry_item
from dispensa.app.pantry import remove_pantry_items as remove_pantry_items_use_case
from dispensa.app.pantry import update_pantry_items as update_pantry_items_use_case
from dispensa.domain.errors import KitchenNotFoundError, PantryItemNotFoundError
from dispensa.mcp_server.runtime import get_deps, mcp
from dispensa.mcp_server.serializers import to_mcp_pantry

logger = logging.getLogger(__name__)

_KITCHEN_FIELD = Field(
    description=(
        "Which kitchen's pantry, by name (e.g. 'Home'). Leave it out to use the "
        "kitchen the user is in now, which is what they almost always mean; name "
        'one only when they do ("add it to my home pantry").'
    ),
)


def _kitchen_id(kitchen: str | None) -> int:
    """Resolve a kitchen name (or where the user is now) to its id."""
    deps = get_deps()
    try:
        return kitchen_by_name(
            kitchen, kitchens=deps.kitchens, settings=deps.settings
        ).id
    except KitchenNotFoundError as exc:
        raise ValueError(str(exc)) from exc


@mcp.tool()
def get_pantry(
    *,
    kitchen: Annotated[str | None, _KITCHEN_FIELD] = None,
) -> list[dict[str, Any]]:
    """Return everything in one kitchen's pantry, ordered by name.

    The user can keep several kitchens (home, and places they stay, such as
    their parents' house); without `kitchen` this is the one they are in now.

    Each item has an `id` (what remove_pantry_items takes), `name`, `kind`
    (staple or fresh), `food_group` (spices, pasta, grains, legumes, …), `location`
    (fridge, freezer, pantry, or unknown), a
    free-text `quantity`, `expires` (ISO date or null), and `running_low`
    (nearly gone: it is on the shopping list and does not count as on hand).
    """
    logger.info("get_pantry: kitchen=%r", kitchen)
    return to_mcp_pantry(get_deps().pantry.list_all(kitchen_id=_kitchen_id(kitchen)))


@mcp.tool()
def add_pantry_items(
    *,
    items: Annotated[
        list[PantryItemCreate],
        Field(
            description=(
                "Items to add. Each needs `name` (as the user says it, any "
                "language) and `kind`: 'staple' for long-lasting basics (oil, "
                "pasta, tins), 'fresh' for perishables. Optional: `food_group` "
                "(spices, pasta, grains, legumes, baking, oils_sauces, tins_jars, "
                "dairy_eggs, meat_fish, fruit_veg, drinks) and `location` "
                "('fridge', 'freezer', 'pantry'): leave them out and they are "
                "guessed from the name. Also free-text `quantity` ('half a jar', "
                "'500 g'), and `expires` as 'YYYY-MM-DD'."
            ),
            min_length=1,
        ),
    ],
    kitchen: Annotated[str | None, _KITCHEN_FIELD] = None,
) -> list[dict[str, Any]]:
    """Add items to a kitchen's pantry and return that pantry afterwards.

    Adding does not merge with an item of the same name; to change one, use
    update_pantry_items.
    """
    logger.info("add_pantry_items: %d item(s), kitchen=%r", len(items), kitchen)
    pantry = get_deps().pantry
    kitchen_id = _kitchen_id(kitchen)
    add_pantry_items_use_case(
        [
            new_pantry_item(
                item.name,
                kind=item.kind,
                food_group=item.food_group,
                location=item.location,
                quantity=item.quantity,
                expires=item.expires,
            )
            for item in items
        ],
        kitchen_id=kitchen_id,
        pantry=pantry,
    )
    return to_mcp_pantry(pantry.list_all(kitchen_id=kitchen_id))


@mcp.tool()
def remove_pantry_items(
    *,
    ids: Annotated[
        list[int],
        Field(
            description="The `id`s to remove, from get_pantry or get_planning_context.",
            min_length=1,
        ),
    ],
    kitchen: Annotated[str | None, _KITCHEN_FIELD] = None,
) -> list[dict[str, Any]]:
    """Remove used-up items by id and return that kitchen's pantry afterwards.

    Ids work in any kitchen; `kitchen` only picks which pantry comes back.

    All or nothing: if any id is unknown, nothing is removed and the error
    names the unknown ids.
    """
    logger.info("remove_pantry_items: ids=%s", ids)
    try:
        remaining = remove_pantry_items_use_case(
            ids,
            kitchen_id=_kitchen_id(kitchen),
            pantry=get_deps().pantry,
        )
    except PantryItemNotFoundError as exc:
        msg = f"{exc}. Call get_pantry for the current ids."
        raise ValueError(msg) from exc
    return to_mcp_pantry(remaining)


@mcp.tool()
def update_pantry_items(
    *,
    edits: Annotated[
        list[PantryItemEdit],
        Field(
            description=(
                "One entry per item: its `id` (from get_pantry) plus only the "
                "fields to change: `name`, `kind`, `food_group` (spices, pasta, "
                "grains, legumes, baking, oils_sauces, tins_jars, dairy_eggs, "
                "meat_fish, fruit_veg, drinks, unknown), `location` ('fridge', "
                "'freezer', 'pantry'), `quantity`, `expires` ('YYYY-MM-DD'), "
                "`running_low` (true puts it on the shopping list). "
                "Fields left out stay as they are; nothing is re-guessed."
            ),
            min_length=1,
        ),
    ],
    kitchen: Annotated[str | None, _KITCHEN_FIELD] = None,
) -> list[dict[str, Any]]:
    """Change items in place (regroup, move, new quantity) and return the pantry.

    Ids work in any kitchen; `kitchen` only picks which pantry comes back.

    All or nothing: if any id is unknown, nothing is changed and the error
    names the unknown ids.
    """
    logger.info("update_pantry_items: ids=%s", [edit.id for edit in edits])
    pantry = get_deps().pantry
    try:
        update_pantry_items_use_case(
            {
                edit.id: {
                    field: getattr(edit, field)
                    for field in edit.model_fields_set - {"id"}
                }
                for edit in edits
            },
            pantry=pantry,
        )
    except PantryItemNotFoundError as exc:
        msg = f"{exc}. Call get_pantry for the current ids."
        raise ValueError(msg) from exc
    return to_mcp_pantry(pantry.list_all(kitchen_id=_kitchen_id(kitchen)))
