import logging
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from dispensa.app.exercise_card import draw_exercise
from dispensa.app.timer_alerts import SendReport
from dispensa.domain.errors import PushSendError, PushTargetGoneError
from dispensa.domain.exercise_nudges import NudgePlan, is_stale, next_nudge_at

if TYPE_CHECKING:
    from datetime import datetime
    from random import Random

    from dispensa.app.timer_alerts import PushSender
    from dispensa.domain.exercise_nudges import NudgeHours
    from dispensa.domain.timer_alerts import PushTarget
    from dispensa.storage.exercise_log_db import ExerciseLogRepository
    from dispensa.storage.exercise_nudges_db import ExerciseNudgeRepository

logger = logging.getLogger(__name__)

# One tag, so an unanswered nudge is replaced instead of piling up.
_TAG = "exercise-nudge"
_TITLES = (
    "Psst, one tiny exercise?",
    "Your body called. It wants one minute.",
    "Plot twist: time to move.",
    "Just this one, then back to it.",
    "Surprise exercise!",
)


def turn_on_nudges(
    *,
    target: PushTarget,
    time_zone: str,
    hours: NudgeHours,
    now: datetime,
    nudges: ExerciseNudgeRepository,
    rng: Random,
) -> NudgePlan:
    """Start nudging this phone; turning it on elsewhere moves the nudges there."""
    plan = NudgePlan(target=target, time_zone=time_zone, hours=hours, next_at=now)
    plan = _with_next(plan, now=now, rng=rng)
    nudges.save(plan)
    return plan


def change_nudge_hours(
    *,
    hours: NudgeHours,
    now: datetime,
    nudges: ExerciseNudgeRepository,
    rng: Random,
) -> NudgePlan | None:
    """Move the nudges to new hours; None when they are off."""
    plan = nudges.get()
    if plan is None:
        return None
    plan = _with_next(plan.model_copy(update={"hours": hours}), now=now, rng=rng)
    nudges.save(plan)
    return plan


def send_due_nudge(
    *,
    now: datetime,
    nudges: ExerciseNudgeRepository,
    log: ExerciseLogRepository,
    sender: PushSender,
    rng: Random,
) -> SendReport:
    """Send the nudge if its moment has come, and draw the next moment.

    A late or failed nudge is skipped, never retried: another one is coming.
    """
    plan = nudges.get()
    if plan is None or plan.next_at > now:
        return SendReport()
    # Moved on before sending, so a crash cannot repeat the same nudge every minute.
    nudges.reschedule(plan=plan, next_at=_with_next(plan, now=now, rng=rng).next_at)
    if is_stale(plan, now=now):
        return SendReport(dropped=1)
    today = now.astimezone(ZoneInfo(plan.time_zone)).date()
    card = draw_exercise(day=today, skip=(), log=log, rng=rng)
    try:
        sender.send(
            plan.target,
            title=rng.choice(_TITLES),
            body=f"{card.exercise.name}, {card.exercise.reps}",
            tag=_TAG,
            url=f"/#move/{card.key}",
        )
    except PushTargetGoneError:
        logger.info("Exercise nudges: subscription gone, turned off")
        nudges.forget(plan.target)
        return SendReport(dropped=1)
    except PushSendError:
        return SendReport(dropped=1)
    return SendReport(sent=1)


def _with_next(plan: NudgePlan, *, now: datetime, rng: Random) -> NudgePlan:
    """Return the plan with a freshly drawn next moment."""
    next_at = next_nudge_at(
        after=now,
        time_zone=plan.time_zone,
        hours=plan.hours,
        rng=rng,
    )
    return plan.model_copy(update={"next_at": next_at})
