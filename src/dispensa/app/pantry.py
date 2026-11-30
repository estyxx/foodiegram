import logging
from typing import TYPE_CHECKING

from dispensa.domain.errors import PantryItemNotFoundError
from dispensa.domain.food_groups import guess_food_group, usual_location
from dispensa.domain.pantry import PantryItem

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from datetime import date
    from typing import Literal

    from dispensa.domain.enums import FoodGroup, PantryLocation
    from dispensa.storage.pantry_db import PantryRepository

logger = logging.getLogger(__name__)


def new_pantry_item(
    name: str,
    *,
    kind: Literal["staple", "fresh"],
    food_group: FoodGroup | None,
    location: PantryLocation | None,
    quantity: str,
    expires: date | None,
) -> PantryItem:
    """Build an item, guessing its group from the name and its place from the group.

    Whatever the person chose wins; only what they left out is guessed (D59).
    """
    group = food_group if food_group is not None else guess_food_group(name)
    return PantryItem(
        name=name,
        kind=kind,
        food_group=group,
        location=location if location is not None else usual_location(group),
        quantity=quantity,
        expires=expires,
    )


def update_pantry_item(
    item_id: int,
    *,
    changes: Mapping[str, object],
    pantry: PantryRepository,
) -> PantryItem:
    """Apply partial changes to one pantry item; return the stored item.

    Moving an item between sections is a location change. Raises
    PantryItemNotFoundError for an unknown id, before anything is written.
    """
    existing = pantry.get(item_id)
    if existing is None:
        msg = f"Pantry item id {item_id} not found"
        raise PantryItemNotFoundError(msg)
    updated = pantry.update(existing.model_copy(update=dict(changes)))
    if updated is None:
        msg = f"Pantry item id {item_id} not found"
        raise PantryItemNotFoundError(msg)
    logger.info("Updated pantry item %d: %s", item_id, sorted(changes))
    return updated


def update_pantry_items(
    changes_by_id: Mapping[int, Mapping[str, object]],
    *,
    pantry: PantryRepository,
) -> list[PantryItem]:
    """Apply partial changes to several items, all or nothing; return them stored.

    Raises PantryItemNotFoundError naming every unknown id before anything is
    written, like remove_pantry_items.
    """
    unknown = sorted(set(changes_by_id) - pantry.ids_everywhere())
    if unknown:
        msg = f"Pantry item id(s) not found: {', '.join(map(str, unknown))}"
        raise PantryItemNotFoundError(msg)
    return [
        update_pantry_item(item_id, changes=changes, pantry=pantry)
        for item_id, changes in changes_by_id.items()
    ]


def add_pantry_items(
    items: Sequence[PantryItem],
    *,
    kitchen_id: int,
    pantry: PantryRepository,
) -> list[PantryItem]:
    """Store each item in a kitchen and return them with their assigned ids."""
    saved = [pantry.add(item, kitchen_id=kitchen_id) for item in items]
    logger.info("Added %d pantry item(s) to kitchen %d", len(saved), kitchen_id)
    return saved


def remove_pantry_items(
    item_ids: Sequence[int],
    *,
    kitchen_id: int,
    pantry: PantryRepository,
) -> list[PantryItem]:
    """Delete the items by id, all or nothing; return that kitchen afterwards.

    Ids are found in any kitchen. Raises PantryItemNotFoundError naming every
    unknown id before anything is deleted, so a half-applied removal never has
    to be untangled.
    """
    stored = pantry.ids_everywhere()
    unknown = sorted(set(item_ids) - stored)
    if unknown:
        msg = f"Pantry item id(s) not found: {', '.join(map(str, unknown))}"
        raise PantryItemNotFoundError(msg)
    for item_id in dict.fromkeys(item_ids):
        pantry.delete(item_id)
    logger.info("Removed %d pantry item(s)", len(set(item_ids)))
    return pantry.list_all(kitchen_id=kitchen_id)
