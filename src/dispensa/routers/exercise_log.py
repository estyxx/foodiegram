from collections.abc import Callable
from datetime import date

from fastapi import APIRouter, HTTPException

from dispensa.api_models import ExerciseLogCreate, ExerciseLogOut
from dispensa.deps import DepsDep, SettingsDep
from dispensa.domain.exercise_log import ExerciseCompletion, ExerciseProgram
from dispensa.exercise_catalog import routine_for, with_image_urls
from dispensa.exercise_routine import RoutineCategory
from dispensa.images import delivery_url

router = APIRouter(prefix="/api/exercise-log")

# A week view needs 7 days; the cap only keeps a typo from reading the whole table.
_MAX_RANGE_DAYS = 31
_BAD_RANGE = f"end must not precede start, and span at most {_MAX_RANGE_DAYS} days"


def _to_out(entry: ExerciseCompletion) -> ExerciseLogOut:
    """Shape a domain completion into its API response."""
    return ExerciseLogOut(
        id=entry.id,
        client_id=entry.client_id,
        exercise_id=entry.exercise_id,
        exercise=entry.exercise,
        program=entry.program.value,
        category=entry.category.value,
        done_on=entry.done_on,
        completed_at=entry.completed_at,
    )


@router.get("/routine")
async def get_routine(
    settings: SettingsDep,
    program: ExerciseProgram = ExerciseProgram.BACK,
) -> list[RoutineCategory]:
    """Return one exercise page's routine (the catalog the page renders)."""
    cloud_name = settings.cloudinary_cloud_name
    url_for: Callable[[str], str] | None = None
    if cloud_name:

        def url_for(public_id: str) -> str:
            return delivery_url(cloud_name=cloud_name, public_id=public_id)

    return with_image_urls(routine_for(program), program=program, url_for=url_for)


@router.get("")
async def list_exercise_log(
    day: date,
    deps: DepsDep,
    program: ExerciseProgram = ExerciseProgram.BACK,
) -> list[ExerciseLogOut]:
    """Return one program's completions logged for one local day, oldest first."""
    entries = deps.exercise_log.list_for_day(day, program=program)
    return [_to_out(entry) for entry in entries]


@router.get("/range")
async def list_exercise_log_range(
    start: date,
    end: date,
    deps: DepsDep,
    program: ExerciseProgram = ExerciseProgram.BACK,
) -> list[ExerciseLogOut]:
    """Return one program's completions from start to end inclusive, oldest first."""
    if end < start or (end - start).days >= _MAX_RANGE_DAYS:
        raise HTTPException(status_code=422, detail=_BAD_RANGE)
    entries = deps.exercise_log.list_between(start=start, end=end, program=program)
    return [_to_out(entry) for entry in entries]


@router.post("", status_code=201)
async def log_exercise(body: ExerciseLogCreate, deps: DepsDep) -> ExerciseLogOut:
    """Log a completed exercise; re-sending the same client_id is a no-op."""
    entry = deps.exercise_log.add(
        ExerciseCompletion(
            client_id=body.client_id,
            exercise_id=body.exercise_id,
            exercise=body.exercise,
            program=body.program,
            category=body.category,
            done_on=body.done_on,
            completed_at=body.completed_at,
        ),
    )
    return _to_out(entry)
