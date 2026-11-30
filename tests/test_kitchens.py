import pytest

from dispensa.domain.kitchens import (
    Kitchen,
    UserSettings,
    current_kitchen,
    find_kitchen,
    home_kitchen,
)

_HOME = Kitchen(id=1, name="Home", is_home=True)
_PARENTS = Kitchen(id=2, name="Mamma e papà")
_KITCHENS = (_HOME, _PARENTS)


def test_current_kitchen_defaults_to_home() -> None:
    """With nothing chosen, you are at home."""
    assert current_kitchen(_KITCHENS, UserSettings()) == _HOME


def test_current_kitchen_follows_the_setting() -> None:
    """A chosen kitchen is where you are until you switch back."""
    assert current_kitchen(_KITCHENS, UserSettings(current_kitchen_id=2)) == _PARENTS


def test_current_kitchen_falls_back_home_for_a_removed_kitchen() -> None:
    """A setting pointing at a kitchen that no longer exists means home."""
    assert current_kitchen(_KITCHENS, UserSettings(current_kitchen_id=99)) == _HOME


def test_find_kitchen_ignores_case_and_spaces() -> None:
    """Names match the way people type them."""
    assert find_kitchen(_KITCHENS, "  mamma E PAPÀ ") == _PARENTS
    assert find_kitchen(_KITCHENS, "office") is None


def test_home_kitchen_requires_one() -> None:
    """A list with no home kitchen is a storage bug, not a silent default."""
    assert home_kitchen(_KITCHENS) == _HOME
    with pytest.raises(ValueError, match="No home kitchen"):
        home_kitchen((_PARENTS,))
