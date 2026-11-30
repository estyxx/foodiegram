from collections.abc import Generator
from datetime import date
from unittest.mock import patch

import pytest
from sqlalchemy import Engine

from dispensa.api_models import PantryItemCreate, PantryItemEdit
from dispensa.app.kitchens import add_kitchen, move_to_kitchen
from dispensa.domain.enums import FoodGroup, PantryLocation
from dispensa.domain.pantry import PantryItem
from dispensa.mcp_server.pantry_tools import (
    add_pantry_items,
    get_pantry,
    remove_pantry_items,
    update_pantry_items,
)
from dispensa.storage.kitchens_db import KitchenRepository
from dispensa.storage.pantry_db import PantryRepository
from dispensa.storage.settings_db import SettingsRepository


@pytest.fixture
def pantry(db_engine: Engine) -> Generator[PantryRepository]:
    """Point the pantry tools at a clean test pantry, with you at home."""
    repository = PantryRepository(db_engine)
    with patch("dispensa.mcp_server.pantry_tools.get_deps") as get_deps:
        get_deps.return_value.pantry = repository
        get_deps.return_value.kitchens = KitchenRepository(db_engine)
        get_deps.return_value.settings = SettingsRepository(db_engine)
        yield repository


def test_add_pantry_items_returns_the_whole_pantry(
    pantry: PantryRepository,
    home_id: int,
) -> None:
    """Added items come back with ids, location, quantity and expiry."""
    pantry.add(PantryItem(name="olio", kind="staple"), kitchen_id=home_id)

    result = add_pantry_items(
        items=[
            PantryItemCreate(
                name="ceci cotti",
                kind="fresh",
                location=PantryLocation.FRIDGE,
                quantity="mezzo barattolo",
                expires=date(2026, 10, 30),
            ),
            PantryItemCreate(name="pasta corta", kind="staple"),
        ],
    )

    assert [item["name"] for item in result] == ["ceci cotti", "olio", "pasta corta"]
    ceci = result[0]
    assert isinstance(ceci["id"], int)
    assert ceci["location"] == "fridge"
    assert ceci["quantity"] == "mezzo barattolo"
    assert ceci["expires"] == "2026-10-30"
    # Left out, the group comes from the name and the place from the group (D59).
    assert result[2]["food_group"] == "pasta"
    assert result[2]["location"] == "pantry"
    assert result[2]["quantity"] == ""


def test_get_pantry_lists_stored_items(pantry: PantryRepository, home_id: int) -> None:
    """get_pantry reads what is stored, ordered by name."""
    pantry.add(
        PantryItem(name="uova", kind="fresh", location=PantryLocation.FRIDGE),
        kitchen_id=home_id,
    )
    pantry.add(PantryItem(name="farina", kind="staple"), kitchen_id=home_id)

    assert [item["name"] for item in get_pantry()] == ["farina", "uova"]


def test_remove_pantry_items_by_id(pantry: PantryRepository, home_id: int) -> None:
    """Removing by id returns what is left."""
    kept = pantry.add(PantryItem(name="olio", kind="staple"), kitchen_id=home_id)
    used = pantry.add(PantryItem(name="uova", kind="fresh"), kitchen_id=home_id)
    assert used.id is not None

    result = remove_pantry_items(ids=[used.id])

    assert [item["id"] for item in result] == [kept.id]


def test_remove_pantry_items_is_all_or_nothing(
    pantry: PantryRepository,
    home_id: int,
) -> None:
    """An unknown id fails the whole call and removes nothing."""
    stored = pantry.add(PantryItem(name="olio", kind="staple"), kitchen_id=home_id)
    assert stored.id is not None

    with pytest.raises(ValueError, match=r"not found: 9999.*get_pantry"):
        remove_pantry_items(ids=[stored.id, 9999])

    assert [item.id for item in pantry.list_all(kitchen_id=home_id)] == [stored.id]


def test_tools_follow_the_kitchen_you_are_in(
    pantry: PantryRepository,
    db_engine: Engine,
    home_id: int,
) -> None:
    """Away from home, the tools read and write that kitchen; home stays untouched."""
    kitchens = KitchenRepository(db_engine)
    settings = SettingsRepository(db_engine)
    pantry.add(PantryItem(name="olio", kind="staple"), kitchen_id=home_id)
    parents = add_kitchen("Mamma e papà", kitchens=kitchens)
    move_to_kitchen(parents.id, kitchens=kitchens, settings=settings)

    added = add_pantry_items(items=[PantryItemCreate(name="caffè", kind="staple")])

    assert [item["name"] for item in added] == ["caffè"]
    assert [item["name"] for item in get_pantry()] == ["caffè"]
    assert [item.name for item in pantry.list_all(kitchen_id=home_id)] == ["olio"]


@pytest.mark.usefixtures("pantry")
def test_tools_take_a_kitchen_by_name(db_engine: Engine) -> None:
    """Naming a kitchen reaches it from anywhere; an unknown name lists the real ones."""
    kitchens = KitchenRepository(db_engine)
    settings = SettingsRepository(db_engine)
    parents = add_kitchen("Mamma e papà", kitchens=kitchens)
    move_to_kitchen(parents.id, kitchens=kitchens, settings=settings)

    add_pantry_items(
        items=[PantryItemCreate(name="olio", kind="staple")], kitchen="home"
    )

    assert [item["name"] for item in get_pantry(kitchen="Home")] == ["olio"]
    assert get_pantry() == []
    with pytest.raises(ValueError, match="kitchens are: Home, Mamma e papà"):
        get_pantry(kitchen="Office")


def test_update_pantry_items_sets_group_and_keeps_the_rest(
    pantry: PantryRepository,
    home_id: int,
) -> None:
    """Only the fields named change; the group is set, not re-guessed."""
    stored = pantry.add(
        PantryItem(name="za'atar", kind="staple", quantity="1 barattolo"),
        kitchen_id=home_id,
    )
    assert stored.id is not None

    result = update_pantry_items(
        edits=[
            PantryItemEdit(
                id=stored.id,
                food_group=FoodGroup.SPICES,
                location=PantryLocation.PANTRY,
            )
        ],
    )

    assert result[0]["food_group"] == "spices"
    assert result[0]["location"] == "pantry"
    assert result[0]["quantity"] == "1 barattolo"
    assert result[0]["name"] == "za'atar"


def test_update_pantry_items_is_all_or_nothing(
    pantry: PantryRepository,
    home_id: int,
) -> None:
    """An unknown id fails the whole call and changes nothing."""
    stored = pantry.add(PantryItem(name="olio", kind="staple"), kitchen_id=home_id)
    assert stored.id is not None

    with pytest.raises(ValueError, match=r"not found: 9999.*get_pantry"):
        update_pantry_items(
            edits=[
                PantryItemEdit(id=stored.id, quantity="poco"),
                PantryItemEdit(id=9999, quantity="tanto"),
            ],
        )

    assert pantry.list_all(kitchen_id=home_id)[0].quantity == ""
