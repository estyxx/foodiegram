import asyncio
import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from fastapi import APIRouter, HTTPException
from starlette.concurrency import run_in_threadpool

from dispensa.api_models import PushKeyOut, SendDueOut, TimerAlertIn
from dispensa.app.timer_alerts import cancel_timer_alert, schedule_timer_alert
from dispensa.deps import DepsDep, PushClockDep, PushSenderDep
from dispensa.domain.timer_alerts import PushTarget

if TYPE_CHECKING:
    from dispensa.app.push_pass import PushClock
    from dispensa.app.timer_alerts import PushSender
    from dispensa.storage.timer_alerts_db import TimerAlertRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/push")

# A little after the due time, so the alert is due by the time the pass runs.
_WAKE_SLACK_SECONDS = 0.5
# Wake-up tasks in flight; asyncio keeps only weak references to tasks.
_wakes: set[asyncio.Task[None]] = set()


def _require(sender: PushSender | None) -> PushSender:
    """Return the sender, or answer 404 when Web Push is not configured."""
    if sender is None:
        raise HTTPException(status_code=404, detail="Web Push is not configured")
    return sender


async def _send_due(
    *,
    clock: PushClock,
    alerts: TimerAlertRepository,
    sender: PushSender,
) -> None:
    """Send whatever is due now; the minute ping retries anything left over."""
    report = await run_in_threadpool(
        clock.run,
        now=datetime.now(tz=UTC),
        alerts=alerts,
        sender=sender,
    )
    if report.sent or report.dropped or report.retrying:
        logger.info(
            "Timer alerts: %s sent, %s dropped, %s retrying",
            report.sent,
            report.dropped,
            report.retrying,
        )


def _wake_at(
    seconds: float,
    *,
    clock: PushClock,
    alerts: TimerAlertRepository,
    sender: PushSender,
) -> None:
    """Send due alerts after `seconds`, if this server is still awake then."""

    def spawn() -> None:
        task = asyncio.create_task(_send_due(clock=clock, alerts=alerts, sender=sender))
        _wakes.add(task)
        task.add_done_callback(_finished)

    asyncio.get_running_loop().call_later(seconds + _WAKE_SLACK_SECONDS, spawn)


def _finished(task: asyncio.Task[None]) -> None:
    """Forget a finished wake-up, logging it if it failed (the ping retries)."""
    _wakes.discard(task)
    if not task.cancelled() and task.exception() is not None:
        logger.error("Timer alert wake-up failed", exc_info=task.exception())


@router.get("/key")
async def push_key(sender: PushSenderDep) -> PushKeyOut:
    """Return the VAPID public key, or 404 when Web Push is off."""
    return PushKeyOut(public_key=_require(sender).public_key)


@router.put("/alerts/{alert_id}", status_code=204)
async def put_timer_alert(
    alert_id: str,
    body: TimerAlertIn,
    deps: DepsDep,
    clock: PushClockDep,
    sender: PushSenderDep,
) -> None:
    """Ring this browser when the timer ends; a second PUT moves the time."""
    push = _require(sender)
    schedule_timer_alert(
        alert_id=alert_id,
        target=PushTarget(
            endpoint=body.subscription.endpoint,
            p256dh=body.subscription.keys.p256dh,
            auth=body.subscription.keys.auth,
        ),
        label=body.label,
        seconds=body.seconds,
        now=datetime.now(tz=UTC),
        alerts=deps.timer_alerts,
    )
    clock.changed()
    _wake_at(body.seconds, clock=clock, alerts=deps.timer_alerts, sender=push)


@router.delete("/alerts/{alert_id}", status_code=204)
async def delete_timer_alert(alert_id: str, deps: DepsDep) -> None:
    """Cancel a timer's alert: paused, removed or dismissed in the app."""
    cancel_timer_alert(alert_id=alert_id, alerts=deps.timer_alerts)


@router.post("/send-due")
async def send_due(
    deps: DepsDep,
    clock: PushClockDep,
    sender: PushSenderDep,
) -> SendDueOut:
    """Send every due alert; called each minute by the outside scheduler."""
    report = await run_in_threadpool(
        clock.run,
        now=datetime.now(tz=UTC),
        alerts=deps.timer_alerts,
        sender=_require(sender),
    )
    return SendDueOut(
        sent=report.sent,
        dropped=report.dropped,
        retrying=report.retrying,
    )
