from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict

# An alert this late is about a pot that is long off the stove; ringing now would
# only confuse, so it is dropped instead of sent.
STALE_AFTER = timedelta(minutes=10)


class PushTarget(BaseModel):
    """Where a Web Push message goes: one browser's push subscription."""

    model_config = ConfigDict(frozen=True)

    endpoint: str
    p256dh: str
    auth: str


class TimerAlert(BaseModel):
    """A "timer done" notification waiting for its moment."""

    model_config = ConfigDict(frozen=True)

    id: str
    target: PushTarget
    title: str
    body: str
    due_at: datetime


def is_stale(alert: TimerAlert, *, now: datetime) -> bool:
    """Return True when the alert is too late to be worth sending."""
    return now - alert.due_at > STALE_AFTER
