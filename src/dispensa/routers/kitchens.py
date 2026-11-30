from fastapi import APIRouter, HTTPException

from dispensa.api_models import KitchenCreate, KitchenOut, SettingsOut, SettingsUpdate
from dispensa.app.kitchens import (
    add_kitchen,
    move_to_kitchen,
    remove_kitchen,
    rename_kitchen,
    where_am_i,
)
from dispensa.deps import Deps, DepsDep
from dispensa.domain.errors import KitchenNotFoundError

router = APIRouter(prefix="/api")


def _settings_out(deps: Deps) -> SettingsOut:
    """Shape where the owner is and every kitchen into one response."""
    here = where_am_i(kitchens=deps.kitchens, settings=deps.settings)
    return SettingsOut(
        current_kitchen_id=here.id,
        kitchens=[
            KitchenOut(
                id=kitchen.id,
                name=kitchen.name,
                is_home=kitchen.is_home,
                is_current=kitchen.id == here.id,
            )
            for kitchen in deps.kitchens.list_all()
        ],
    )


@router.get("/settings")
async def get_settings(deps: DepsDep) -> SettingsOut:
    """Return where the owner is now and the kitchens they can switch to."""
    return _settings_out(deps)


@router.patch("/settings")
async def update_settings(body: SettingsUpdate, deps: DepsDep) -> SettingsOut:
    """Switch the kitchen the owner is in; 404 for an unknown kitchen."""
    if body.current_kitchen_id is not None:
        try:
            move_to_kitchen(
                body.current_kitchen_id,
                kitchens=deps.kitchens,
                settings=deps.settings,
            )
        except KitchenNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _settings_out(deps)


@router.post("/kitchens", status_code=201)
async def create_kitchen(body: KitchenCreate, deps: DepsDep) -> SettingsOut:
    """Add a kitchen; 422 for an empty or already used name."""
    try:
        add_kitchen(body.name, kitchens=deps.kitchens)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _settings_out(deps)


@router.patch("/kitchens/{kitchen_id}")
async def update_kitchen(
    kitchen_id: int, body: KitchenCreate, deps: DepsDep
) -> SettingsOut:
    """Rename a kitchen; 404 if unknown, 422 for an empty or used name."""
    try:
        rename_kitchen(kitchen_id, body.name, kitchens=deps.kitchens)
    except KitchenNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _settings_out(deps)


@router.delete("/kitchens/{kitchen_id}")
async def delete_kitchen(kitchen_id: int, deps: DepsDep) -> SettingsOut:
    """Remove a kitchen, moving its items to Home; 422 for Home itself."""
    try:
        remove_kitchen(kitchen_id, kitchens=deps.kitchens)
    except KitchenNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _settings_out(deps)
