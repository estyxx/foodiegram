import logging
from typing import TYPE_CHECKING

from dispensa.domain.errors import KitchenNotFoundError
from dispensa.domain.kitchens import (
    Kitchen,
    current_kitchen,
    find_kitchen,
    home_kitchen,
)

if TYPE_CHECKING:
    from dispensa.domain.kitchens import UserSettings
    from dispensa.storage.kitchens_db import KitchenRepository
    from dispensa.storage.settings_db import SettingsRepository

logger = logging.getLogger(__name__)


def where_am_i(*, kitchens: KitchenRepository, settings: SettingsRepository) -> Kitchen:
    """Return the kitchen the owner is in now (Home unless switched)."""
    return current_kitchen(kitchens.list_all(), settings.get())


def home(*, kitchens: KitchenRepository) -> Kitchen:
    """Return the home kitchen."""
    return home_kitchen(kitchens.list_all())


def resolve_kitchen(
    kitchen_id: int | None,
    *,
    kitchens: KitchenRepository,
    settings: SettingsRepository,
) -> Kitchen:
    """Return the kitchen with this id, or where the owner is when id is None.

    Raises KitchenNotFoundError for an id that is not stored.
    """
    if kitchen_id is None:
        return where_am_i(kitchens=kitchens, settings=settings)
    found = next((k for k in kitchens.list_all() if k.id == kitchen_id), None)
    if found is None:
        msg = f"Kitchen id {kitchen_id} not found"
        raise KitchenNotFoundError(msg)
    return found


def kitchen_by_name(
    name: str | None,
    *,
    kitchens: KitchenRepository,
    settings: SettingsRepository,
) -> Kitchen:
    """Return the kitchen with this name, or where the owner is when name is None.

    Raises KitchenNotFoundError naming the kitchens that do exist.
    """
    if name is None:
        return where_am_i(kitchens=kitchens, settings=settings)
    stored = kitchens.list_all()
    found = find_kitchen(stored, name)
    if found is None:
        names = ", ".join(kitchen.name for kitchen in stored)
        msg = f"No kitchen named {name!r}; kitchens are: {names}"
        raise KitchenNotFoundError(msg)
    return found


def add_kitchen(name: str, *, kitchens: KitchenRepository) -> Kitchen:
    """Add a kitchen; raise ValueError for an empty or already used name."""
    clean = name.strip()
    if not clean:
        msg = "A kitchen needs a name"
        raise ValueError(msg)
    if find_kitchen(kitchens.list_all(), clean) is not None:
        msg = f"There is already a kitchen called {clean!r}"
        raise ValueError(msg)
    kitchen = kitchens.add(clean)
    logger.info("Added kitchen %d", kitchen.id)
    return kitchen


def rename_kitchen(
    kitchen_id: int, name: str, *, kitchens: KitchenRepository
) -> Kitchen:
    """Rename a kitchen; raise ValueError for an empty or already used name."""
    clean = name.strip()
    if not clean:
        msg = "A kitchen needs a name"
        raise ValueError(msg)
    clash = find_kitchen(kitchens.list_all(), clean)
    if clash is not None and clash.id != kitchen_id:
        msg = f"There is already a kitchen called {clean!r}"
        raise ValueError(msg)
    return kitchens.rename(kitchen_id, clean)


def remove_kitchen(kitchen_id: int, *, kitchens: KitchenRepository) -> Kitchen:
    """Remove a kitchen, moving everything in it to Home; return Home.

    Home itself cannot be removed (ValueError). If the owner was in the removed
    kitchen, the setting falls back to Home with it.
    """
    stored = kitchens.list_all()
    target = next((k for k in stored if k.id == kitchen_id), None)
    if target is None:
        msg = f"Kitchen id {kitchen_id} not found"
        raise KitchenNotFoundError(msg)
    if target.is_home:
        msg = "Home cannot be removed"
        raise ValueError(msg)
    home_id = home_kitchen(stored).id
    kitchens.delete_into(kitchen_id, move_to=home_id)
    logger.info("Removed kitchen %d into home", kitchen_id)
    return home_kitchen(stored)


def move_to_kitchen(
    kitchen_id: int,
    *,
    kitchens: KitchenRepository,
    settings: SettingsRepository,
) -> UserSettings:
    """Set where the owner is now; it stays until they switch back by hand."""
    target = resolve_kitchen(kitchen_id, kitchens=kitchens, settings=settings)
    saved = settings.save(
        settings.get().model_copy(update={"current_kitchen_id": target.id}),
    )
    logger.info("Now in kitchen %d", target.id)
    return saved
