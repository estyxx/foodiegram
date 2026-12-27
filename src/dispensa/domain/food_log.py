from datetime import date
from enum import StrEnum
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from collections.abc import Sequence

# Below this, a daily target needs a doctor or dietitian, so it is not stored.
MIN_DAILY_KCAL = 1200
# Only here to catch a typo such as an extra zero.
MAX_DAILY_KCAL = 6000
MAX_KCAL_PER_PORTION = 5000


# No UNKNOWN member: the meal is validated at the edge, so a value outside these
# four is rejected rather than stored.
class FoodMeal(StrEnum):
    """When in the day something was eaten."""

    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    DINNER = "dinner"
    SNACK = "snack"


class FoodEntry(BaseModel):
    """Something eaten on a local day, with the calories of one portion."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Storage identity; None until persisted.
    id: int | None = None
    # The user's local calendar day; the server cannot derive it.
    day: date
    meal: FoodMeal
    name: str = Field(min_length=1)
    portions: float = Field(gt=0)
    kcal_per_portion: int = Field(ge=0, le=MAX_KCAL_PER_PORTION)
    # False only for a number read off a label or given by the user.
    is_estimate: bool = True
    recipe_code: str | None = None

    @property
    def kcal(self) -> int:
        """Return the calories of everything eaten, to the nearest whole one."""
        return round(self.portions * self.kcal_per_portion)


class CalorieDay(BaseModel):
    """One day's food with its total, against the daily target if there is one."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    day: date
    entries: tuple[FoodEntry, ...] = ()
    target: int | None = None

    @property
    def total(self) -> int:
        """Return the calories eaten that day."""
        return sum(entry.kcal for entry in self.entries)

    @property
    def left(self) -> int | None:
        """Return target minus total (negative when past it), None without a target."""
        return None if self.target is None else self.target - self.total


def logged_days(
    entries: Sequence[FoodEntry],
    *,
    target: int | None,
) -> list[CalorieDay]:
    """Group entries by day, oldest first; a day with nothing logged is left out."""
    return [
        CalorieDay(
            day=day,
            entries=tuple(entry for entry in entries if entry.day == day),
            target=target,
        )
        for day in sorted({entry.day for entry in entries})
    ]


def average_kcal(days: Sequence[CalorieDay]) -> int | None:
    """Return the mean total over days, or None when there are none."""
    return round(sum(day.total for day in days) / len(days)) if days else None


def check_daily_target(kcal: int) -> None:
    """Reject a daily target that is unsafe without a doctor, or a typo."""
    if kcal < MIN_DAILY_KCAL:
        msg = (
            f"{kcal} kcal a day is below {MIN_DAILY_KCAL}, which should only be "
            "done with a doctor or dietitian, so it is not saved"
        )
        raise ValueError(msg)
    if kcal > MAX_DAILY_KCAL:
        msg = f"{kcal} kcal a day is above {MAX_DAILY_KCAL}; is it a typo?"
        raise ValueError(msg)
