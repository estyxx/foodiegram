import threading
from datetime import timedelta
from typing import TYPE_CHECKING

from dispensa.app.timer_alerts import SendReport, send_due_alerts

if TYPE_CHECKING:
    from datetime import datetime

    from dispensa.app.timer_alerts import PushSender
    from dispensa.storage.timer_alerts_db import TimerAlertRepository

# How long to trust "nothing is due" without asking the database again. Only a
# write made by another server process can make it wrong.
_RECHECK_AFTER = timedelta(hours=3)


class PushClock:
    """Remembers when the next push is due, so an idle ping leaves Neon asleep.

    A ping arrives every minute. If each one queried the database, Neon could
    never suspend, and a month awake costs more compute than its free plan has.
    """

    def __init__(self) -> None:
        """Start knowing nothing, so the first pass looks."""
        self._lock = threading.Lock()
        self._check_at: datetime | None = None
        self._writes = 0

    def changed(self) -> None:
        """Forget the next due time: what is scheduled has just changed."""
        self._writes += 1
        self._check_at = None

    def run(
        self,
        *,
        now: datetime,
        alerts: TimerAlertRepository,
        sender: PushSender,
    ) -> SendReport:
        """Send what is due, or return at once when nothing can be."""
        # One pass at a time: a ping and a timer's own wake-up can coincide, and
        # both would send the same alert.
        with self._lock:
            if self._check_at is not None and now < self._check_at:
                return SendReport()
            writes = self._writes
            report = send_due_alerts(now=now, alerts=alerts, sender=sender)
            upcoming = [now + _RECHECK_AFTER]
            next_alert = alerts.next_due()
            if next_alert is not None:
                upcoming.append(next_alert)
            # A write during the pass may be earlier than anything seen here.
            if writes == self._writes:
                self._check_at = min(upcoming)
            return report
