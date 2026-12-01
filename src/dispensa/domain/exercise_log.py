from datetime import date
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict


# No UNKNOWN member: like the category below, the program is validated at the API
# edge, so a value outside the known pages is rejected rather than stored.
class ExerciseProgram(StrEnum):
    """Which exercise page a completion belongs to; each keeps its own progress."""

    BACK = "back"
    WRIST = "wrist"


# No UNKNOWN member: the category is validated at the API edge, so a value outside
# the page's four groups is rejected rather than stored.
class ExerciseCategory(StrEnum):
    """The four exercise groups every exercise page rotates through."""

    MOBILIZE = "Mobilize"
    MOVE = "Move"
    STRENGTHEN = "Strengthen"
    ACTIVATE = "Activate"


class ExerciseCompletion(BaseModel):
    """One tap on 'Fatto': an exercise completed at a moment, on a local day."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Storage identity; None until persisted.
    id: int | None = None
    # Minted by the page per tap, so a retried POST is idempotent while two real
    # repeats of the same exercise stay two rows.
    client_id: str
    # Stable catalog id (exercise_routine). The display name can change; this does
    # not, so a completion keeps its history when an exercise is renamed.
    exercise_id: str
    # The exercise's display name at the time it was logged.
    exercise: str
    # Exercise ids are unique only within a program (both pages have a
    # "shoulder-blade-squeeze"), so the program is part of an entry's identity.
    program: ExerciseProgram
    category: ExerciseCategory
    # The user's local calendar day; the server cannot derive it from a UTC instant.
    done_on: date
    completed_at: AwareDatetime
