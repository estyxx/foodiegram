from datetime import UTC, date, datetime
from random import SystemRandom
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from dispensa.api_models import (
    ExerciseCardOut,
    NudgeHoursIn,
    NudgesIn,
    NudgesOut,
)
from dispensa.app.exercise_card import (
    CardExercise,
    days_moved,
    draw_exercise,
    find_exercise,
)
from dispensa.app.exercise_nudges import change_nudge_hours, turn_on_nudges
from dispensa.deps import DepsDep, PushClockDep, PushSenderDep, SettingsDep
from dispensa.domain.exercise_nudges import NUDGES_PER_DAY, NudgeHours, NudgePlan
from dispensa.domain.timer_alerts import PushTarget
from dispensa.exercise_catalog import image_public_id
from dispensa.images import delivery_url

router = APIRouter(prefix="/api/exercise-nudges")

_rng = SystemRandom()


def _to_out(plan: NudgePlan | None) -> NudgesOut:
    """Shape the plan; off shows the hours it would start with."""
    hours = plan.hours if plan is not None else NudgeHours()
    return NudgesOut(
        on=plan is not None,
        first_hour=hours.first_hour,
        last_hour=hours.last_hour,
        per_day=NUDGES_PER_DAY,
    )


def _image_url(card: CardExercise, *, cloud_name: str) -> str | None:
    """Return the exercise's still, or None when it has none or none is hosted."""
    if not cloud_name or card.exercise.image is None:
        return None
    return delivery_url(
        cloud_name=cloud_name,
        public_id=image_public_id(program=card.program, image=card.exercise.image),
    )


@router.get("")
async def get_nudges(deps: DepsDep) -> NudgesOut:
    """Return whether nudges are on and their hours."""
    return _to_out(deps.exercise_nudges.get())


@router.put("")
async def put_nudges(
    body: NudgesIn,
    deps: DepsDep,
    clock: PushClockDep,
    sender: PushSenderDep,
) -> NudgesOut:
    """Turn nudges on for this browser."""
    if sender is None:
        raise HTTPException(status_code=404, detail="Web Push is not configured")
    try:
        plan = turn_on_nudges(
            target=PushTarget(
                endpoint=body.subscription.endpoint,
                p256dh=body.subscription.keys.p256dh,
                auth=body.subscription.keys.auth,
            ),
            time_zone=body.time_zone,
            hours=body.hours,
            now=datetime.now(tz=UTC),
            nudges=deps.exercise_nudges,
            rng=_rng,
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_context=False)) from exc
    clock.changed()
    return _to_out(plan)


@router.put("/hours")
async def put_nudge_hours(
    body: NudgeHoursIn,
    deps: DepsDep,
    clock: PushClockDep,
) -> NudgesOut:
    """Change when nudges may arrive, from any browser."""
    plan = change_nudge_hours(
        hours=body.hours,
        now=datetime.now(tz=UTC),
        nudges=deps.exercise_nudges,
        rng=_rng,
    )
    if plan is None:
        raise HTTPException(status_code=409, detail="Nudges are off")
    clock.changed()
    return _to_out(plan)


@router.delete("", status_code=204)
async def delete_nudges(deps: DepsDep, clock: PushClockDep) -> None:
    """Turn nudges off."""
    deps.exercise_nudges.clear()
    clock.changed()


@router.get("/card")
async def get_card(
    day: date,
    deps: DepsDep,
    settings: SettingsDep,
    show: str | None = None,
    skip: Annotated[list[str] | None, Query()] = None,
) -> ExerciseCardOut:
    """Return one exercise to do now: the nudged one, or a random gentle one."""
    card = find_exercise(show) if show is not None else None
    if card is None:
        card = draw_exercise(day=day, skip=skip or (), log=deps.exercise_log, rng=_rng)
    return ExerciseCardOut(
        key=card.key,
        program=card.program,
        category=card.category,
        exercise_id=card.exercise.id,
        exercise=card.exercise.name,
        reps=card.exercise.reps,
        tip=card.exercise.tip,
        image_url=_image_url(card, cloud_name=settings.cloudinary_cloud_name),
        active_days=days_moved(day=day, log=deps.exercise_log),
    )
