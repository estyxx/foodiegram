from typing import TYPE_CHECKING

from dispensa.domain.exercise_log import ExerciseProgram
from dispensa.exercise_routine import ROUTINE, RoutineCategory
from dispensa.wrist_routine import WRIST_ROUTINE

if TYPE_CHECKING:
    from collections.abc import Callable

_ROUTINES: dict[ExerciseProgram, tuple[RoutineCategory, ...]] = {
    ExerciseProgram.BACK: ROUTINE,
    ExerciseProgram.WRIST: WRIST_ROUTINE,
}

# The prefix keeps exercise stills apart from recipe thumbnails, which share the
# Cloudinary folder and are keyed by Instagram shortcode.
_IMAGE_PREFIX = "exercise-"


def routine_for(program: ExerciseProgram) -> tuple[RoutineCategory, ...]:
    """Return the catalog one exercise page renders."""
    return _ROUTINES[program]


def image_public_id(*, program: ExerciseProgram, image: str) -> str:
    """Return the Cloudinary public_id an exercise still is uploaded under."""
    return f"{_IMAGE_PREFIX}{program.value}-{image}"


def with_image_urls(
    routine: tuple[RoutineCategory, ...],
    *,
    program: ExerciseProgram,
    url_for: Callable[[str], str] | None,
) -> list[RoutineCategory]:
    """Fill each exercise's image_url; leave it None when images are not hosted."""
    if url_for is None:
        return list(routine)
    return [
        category.model_copy(
            update={
                "exercises": tuple(
                    exercise.model_copy(
                        update={
                            "image_url": url_for(
                                image_public_id(program=program, image=exercise.image),
                            ),
                        },
                    )
                    if exercise.image
                    else exercise
                    for exercise in category.exercises
                ),
            },
        )
        for category in routine
    ]
