from datetime import UTC
from typing import TYPE_CHECKING

from sqlmodel import col, func, select

from dispensa.domain.timer_alerts import PushTarget, TimerAlert
from dispensa.storage._tables import TimerAlertRow
from dispensa.storage.db import get_session

if TYPE_CHECKING:
    from datetime import datetime

    from sqlalchemy import Engine


def _to_alert(row: TimerAlertRow) -> TimerAlert:
    """Map a timer-alert row to the domain model."""
    return TimerAlert(
        id=row.id,
        target=PushTarget(endpoint=row.endpoint, p256dh=row.p256dh, auth=row.auth),
        title=row.title,
        body=row.body,
        due_at=row.due_at.replace(tzinfo=UTC),
    )


class TimerAlertRepository:
    """Store for "timer done" notifications that have not been sent yet."""

    def __init__(self, engine: Engine) -> None:
        """Bind the repository to a database engine."""
        self._engine = engine

    def save(self, alert: TimerAlert) -> None:
        """Insert the alert, or move an existing one (a resumed or extended timer)."""
        fresh = TimerAlertRow(
            id=alert.id,
            endpoint=alert.target.endpoint,
            p256dh=alert.target.p256dh,
            auth=alert.target.auth,
            title=alert.title,
            body=alert.body,
            # Naive UTC, like every other timestamp column.
            due_at=alert.due_at.astimezone(UTC).replace(tzinfo=None),
        )
        with get_session(self._engine) as session:
            session.merge(fresh)
            session.commit()

    def delete(self, alert_id: str) -> None:
        """Forget an alert; a missing id is fine (it may have just been sent)."""
        with get_session(self._engine) as session:
            row = session.get(TimerAlertRow, alert_id)
            if row is not None:
                session.delete(row)
                session.commit()

    def next_due(self) -> datetime | None:
        """Return when the earliest stored alert is due, or None without any."""
        with get_session(self._engine) as session:
            earliest = session.exec(select(func.min(col(TimerAlertRow.due_at)))).one()
        return earliest.replace(tzinfo=UTC) if earliest is not None else None

    def due(self, now: datetime) -> list[TimerAlert]:
        """Return every alert whose time has come, oldest first."""
        cutoff = now.astimezone(UTC).replace(tzinfo=None)
        with get_session(self._engine) as session:
            rows = session.exec(
                select(TimerAlertRow)
                .where(col(TimerAlertRow.due_at) <= cutoff)
                .order_by(col(TimerAlertRow.due_at)),
            ).all()
            return [_to_alert(row) for row in rows]
