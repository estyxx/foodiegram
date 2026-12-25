import logging
from datetime import timedelta
from typing import TYPE_CHECKING, Protocol

from pydantic import BaseModel, ConfigDict

from dispensa.domain.errors import PushSendError, PushTargetGoneError
from dispensa.domain.timer_alerts import PushTarget, TimerAlert, is_stale

if TYPE_CHECKING:
    from datetime import datetime

    from dispensa.storage.timer_alerts_db import TimerAlertRepository

logger = logging.getLogger(__name__)


class PushSender(Protocol):
    """Anything that can deliver one Web Push notification."""

    @property
    def public_key(self) -> str:
        """The VAPID public key browsers subscribe with."""
        ...

    def send(
        self,
        target: PushTarget,
        *,
        title: str,
        body: str,
        tag: str,
        url: str | None = None,
    ) -> None:
        """Deliver it (a tap opens url), or raise PushTargetGoneError / PushSendError."""
        ...


class SendReport(BaseModel):
    """What one pass over the due alerts did."""

    model_config = ConfigDict(frozen=True)

    sent: int = 0
    dropped: int = 0
    retrying: int = 0


def schedule_timer_alert(
    *,
    alert_id: str,
    target: PushTarget,
    label: str,
    seconds: float,
    now: datetime,
    alerts: TimerAlertRepository,
) -> TimerAlert:
    """Store a "timer done" push due `seconds` from now; re-scheduling moves it."""
    alert = TimerAlert(
        id=alert_id,
        target=target,
        title=f"{label}: time's up",
        body="Your Dispensa timer has finished.",
        due_at=now + timedelta(seconds=seconds),
    )
    alerts.save(alert)
    return alert


def cancel_timer_alert(*, alert_id: str, alerts: TimerAlertRepository) -> None:
    """Forget a timer's push (paused, removed or dismissed in the app)."""
    alerts.delete(alert_id)


def send_due_alerts(
    *,
    now: datetime,
    alerts: TimerAlertRepository,
    sender: PushSender,
) -> SendReport:
    """Send every alert whose time has come.

    Sent, stale and gone alerts are deleted; one that failed for a passing
    reason stays for the next pass, until it goes stale.
    """
    sent = dropped = retrying = 0
    for alert in alerts.due(now):
        if is_stale(alert, now=now):
            alerts.delete(alert.id)
            dropped += 1
            continue
        try:
            sender.send(alert.target, title=alert.title, body=alert.body, tag=alert.id)
        except PushTargetGoneError:
            logger.info("Timer alert %s: subscription gone, dropped", alert.id)
            alerts.delete(alert.id)
            dropped += 1
            continue
        except PushSendError:
            retrying += 1
            continue
        alerts.delete(alert.id)
        sent += 1
    return SendReport(sent=sent, dropped=dropped, retrying=retrying)
