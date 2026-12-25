from datetime import UTC
from typing import TYPE_CHECKING

from dispensa.domain.exercise_nudges import NudgeHours, NudgePlan
from dispensa.domain.timer_alerts import PushTarget
from dispensa.storage._tables import ExerciseNudgeRow
from dispensa.storage.db import get_session

if TYPE_CHECKING:
    from datetime import datetime

    from sqlalchemy import Engine

# One row until per-user accounts exist, like user_settings.
_ROW_ID = 1


class ExerciseNudgeRepository:
    """Store for the exercise nudges: one plan, or none when they are off."""

    def __init__(self, engine: Engine) -> None:
        """Bind the repository to a database engine."""
        self._engine = engine

    def get(self) -> NudgePlan | None:
        """Return the plan, or None when nudges are off."""
        with get_session(self._engine) as session:
            row = session.get(ExerciseNudgeRow, _ROW_ID)
            if row is None:
                return None
            return NudgePlan(
                target=PushTarget(
                    endpoint=row.endpoint,
                    p256dh=row.p256dh,
                    auth=row.auth,
                ),
                time_zone=row.time_zone,
                hours=NudgeHours(first_hour=row.first_hour, last_hour=row.last_hour),
                next_at=row.next_at.replace(tzinfo=UTC),
            )

    def save(self, plan: NudgePlan) -> None:
        """Turn nudges on, or replace the current plan."""
        fresh = ExerciseNudgeRow(
            id=_ROW_ID,
            endpoint=plan.target.endpoint,
            p256dh=plan.target.p256dh,
            auth=plan.target.auth,
            time_zone=plan.time_zone,
            first_hour=plan.hours.first_hour,
            last_hour=plan.hours.last_hour,
            next_at=_naive_utc(plan.next_at),
        )
        with get_session(self._engine) as session:
            session.merge(fresh)
            session.commit()

    def reschedule(self, *, plan: NudgePlan, next_at: datetime) -> None:
        """Move the next nudge, unless the plan changed since it was read."""
        with get_session(self._engine) as session:
            row = session.get(ExerciseNudgeRow, _ROW_ID)
            if row is not None and row.next_at == _naive_utc(plan.next_at):
                row.next_at = _naive_utc(next_at)
                session.add(row)
                session.commit()

    def clear(self) -> None:
        """Turn nudges off; fine when they already are."""
        with get_session(self._engine) as session:
            row = session.get(ExerciseNudgeRow, _ROW_ID)
            if row is not None:
                session.delete(row)
                session.commit()

    def forget(self, target: PushTarget) -> None:
        """Turn nudges off if they still go to this dead subscription."""
        with get_session(self._engine) as session:
            row = session.get(ExerciseNudgeRow, _ROW_ID)
            if row is not None and row.endpoint == target.endpoint:
                session.delete(row)
                session.commit()


def _naive_utc(moment: datetime) -> datetime:
    """Return the moment as naive UTC, like every other timestamp column."""
    return moment.astimezone(UTC).replace(tzinfo=None)
