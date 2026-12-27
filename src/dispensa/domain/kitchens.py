from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from collections.abc import Sequence

# The kitchen every pantry starts in; it cannot be removed.
HOME_KITCHEN_NAME = "Home"


class Kitchen(BaseModel):
    """A place whose cupboards the pantry tracks: home, or somewhere you stay."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: int
    name: str = Field(min_length=1)
    is_home: bool = False


class UserSettings(BaseModel):
    """The owner's app preferences, kept on the server so every device agrees."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Where the owner is now; None means Home. Switched by hand, never by date.
    current_kitchen_id: int | None = None
    # Calories a day; None until the owner chooses a number.
    daily_kcal_target: int | None = None


def home_kitchen(kitchens: Sequence[Kitchen]) -> Kitchen:
    """Return the home kitchen; raise ValueError if the list has none."""
    for kitchen in kitchens:
        if kitchen.is_home:
            return kitchen
    msg = "No home kitchen is stored"
    raise ValueError(msg)


def current_kitchen(kitchens: Sequence[Kitchen], settings: UserSettings) -> Kitchen:
    """Return the kitchen the owner is in, falling back to Home.

    A setting that points at a kitchen since removed also means Home, so the
    pantry never opens on a place that no longer exists.
    """
    for kitchen in kitchens:
        if kitchen.id == settings.current_kitchen_id:
            return kitchen
    return home_kitchen(kitchens)


def find_kitchen(kitchens: Sequence[Kitchen], name: str) -> Kitchen | None:
    """Return the kitchen with this name, ignoring case and outer spaces."""
    wanted = name.strip().casefold()
    return next((k for k in kitchens if k.name.strip().casefold() == wanted), None)
