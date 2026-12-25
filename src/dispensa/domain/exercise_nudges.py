from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from dispensa.domain.exercise_log import ExerciseCategory
from dispensa.domain.timer_alerts import PushTarget

if TYPE_CHECKING:
    from collections.abc import Iterable
    from random import Random

    from dispensa.domain.exercise_log import ExerciseCompletion

NUDGES_PER_DAY = 3
FIRST_HOUR = 11
LAST_HOUR = 20

# Only gentle groups: a surprise must never hand out a harder exercise than the
# level chosen on the exercise pages, where the last two groups move up by hand.
SURPRISE_CATEGORIES = frozenset({ExerciseCategory.MOBILIZE, ExerciseCategory.MOVE})

# A nudge that could not go out this long after its moment is skipped.
STALE_AFTER = timedelta(minutes=30)

# The window is cut into equal slots with one nudge each. Drawing from the first
# part of a slot only keeps two nudges from landing back to back.
_DRAW_FROM_SLOT = 2 / 3


class NudgeHours(BaseModel):
    """The local hours nudges may arrive in: from first (inclusive) until last."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    first_hour: int = Field(default=FIRST_HOUR, ge=0, le=23)
    last_hour: int = Field(default=LAST_HOUR, ge=1, le=24)

    @model_validator(mode="after")
    def _leave_room(self) -> Self:
        """Refuse a window too short to hold the day's nudges."""
        if self.last_hour - self.first_hour < NUDGES_PER_DAY:
            msg = f"The hours must span at least {NUDGES_PER_DAY} hours"
            raise ValueError(msg)
        return self


class NudgePlan(BaseModel):
    """Where and when exercise nudges go, and the moment of the next one."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    target: PushTarget
    # IANA name from the browser; the server cannot know the user's local day.
    time_zone: str
    hours: NudgeHours
    next_at: AwareDatetime

    @field_validator("time_zone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        """Refuse a name the time zone database does not have."""
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, OSError) as exc:
            msg = f"Unknown time zone: {value}"
            raise ValueError(msg) from exc
        return value


def next_nudge_at(
    *,
    after: datetime,
    time_zone: str,
    hours: NudgeHours,
    rng: Random,
) -> datetime:
    """Draw a random moment in the first slot that starts after `after`."""
    zone = ZoneInfo(time_zone)
    slot = timedelta(hours=hours.last_hour - hours.first_hour) / NUDGES_PER_DAY
    day = after.astimezone(zone).date()
    starts = (
        datetime.combine(day + timedelta(days=offset), time(hours.first_hour), zone)
        + slot * index
        # Tomorrow's first slot always starts after now.
        for offset in range(2)
        for index in range(NUDGES_PER_DAY)
    )
    start = next(start for start in starts if start > after)
    return start + slot * _DRAW_FROM_SLOT * rng.random()


def is_stale(plan: NudgePlan, *, now: datetime) -> bool:
    """Return True when the planned nudge is too late to be worth sending."""
    return now - plan.next_at > STALE_AFTER


def week_start(day: date) -> date:
    """Return the Monday of day's week."""
    return day - timedelta(days=day.weekday())


def active_days(entries: Iterable[ExerciseCompletion]) -> tuple[date, ...]:
    """Return the distinct days with at least one exercise, oldest first."""
    return tuple(sorted({entry.done_on for entry in entries}))
