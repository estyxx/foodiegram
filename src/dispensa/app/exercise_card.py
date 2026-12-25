from datetime import timedelta
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from dispensa.domain.exercise_log import ExerciseCategory, ExerciseProgram
from dispensa.domain.exercise_nudges import (
    SURPRISE_CATEGORIES,
    active_days,
    week_start,
)
from dispensa.exercise_catalog import routine_for
from dispensa.exercise_routine import RoutineExercise

if TYPE_CHECKING:
    from collections.abc import Collection
    from datetime import date
    from random import Random

    from dispensa.storage.exercise_log_db import ExerciseLogRepository


class CardExercise(BaseModel):
    """One exercise offered as a surprise, with the group it is logged under."""

    model_config = ConfigDict(frozen=True)

    program: ExerciseProgram
    category: ExerciseCategory
    exercise: RoutineExercise

    @property
    def key(self) -> str:
        """Return an id unique across programs, as used in links and queries."""
        return f"{self.program.value}:{self.exercise.id}"


def surprise_exercises() -> tuple[CardExercise, ...]:
    """Return every exercise gentle enough to be offered at random."""
    return tuple(
        CardExercise(
            program=program,
            category=ExerciseCategory(group.name),
            exercise=exercise,
        )
        for program in ExerciseProgram
        for group in routine_for(program)
        if group.name in SURPRISE_CATEGORIES
        for exercise in group.exercises
    )


def draw_exercise(
    *,
    day: date,
    skip: Collection[str],
    log: ExerciseLogRepository,
    rng: Random,
) -> CardExercise:
    """Pick a random exercise, avoiding `skip` and what was already done that day."""
    done = {
        f"{program.value}:{entry.exercise_id}"
        for program in ExerciseProgram
        for entry in log.list_for_day(day, program=program)
    }
    pool = surprise_exercises()
    # When everything is done, repeats are fine, but not the one just shown.
    fresh = [card for card in pool if card.key not in done and card.key not in skip]
    return rng.choice(fresh or [card for card in pool if card.key not in skip] or pool)


def find_exercise(key: str) -> CardExercise | None:
    """Return the surprise exercise a nudge linked to, or None if it is gone."""
    return next((card for card in surprise_exercises() if card.key == key), None)


def days_moved(*, day: date, log: ExerciseLogRepository) -> tuple[date, ...]:
    """Return the days of day's week with an exercise logged, on either program."""
    monday = week_start(day)
    return active_days(
        entry
        for program in ExerciseProgram
        for entry in log.list_between(
            start=monday,
            end=monday + timedelta(days=6),
            program=program,
        )
    )
