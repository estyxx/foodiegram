from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from dispensa.api import create_app
from dispensa.app.timer_alerts import (
    cancel_timer_alert,
    schedule_timer_alert,
    send_due_alerts,
)
from dispensa.deps import AuthConfig, Deps, get_push_sender
from dispensa.domain.errors import PushSendError, PushTargetGoneError
from dispensa.domain.timer_alerts import PushTarget
from dispensa.notify import WebPushSender, generate_vapid_key
from dispensa.storage.batches_db import BatchRepository
from dispensa.storage.exercise_log_db import ExerciseLogRepository
from dispensa.storage.extractions_db import ExtractionRepository
from dispensa.storage.kitchens_db import KitchenRepository
from dispensa.storage.pantry_db import PantryRepository
from dispensa.storage.pending_db import PendingLinkRepository
from dispensa.storage.plans_db import PlanRepository
from dispensa.storage.recipes_db import RecipeRepository
from dispensa.storage.settings_db import SettingsRepository
from dispensa.storage.targets_db import TargetRepository
from dispensa.storage.timer_alerts_db import TimerAlertRepository
from dispensa.storage.user_state_db import UserStateRepository

_NOW = datetime(2026, 12, 14, 19, 0, tzinfo=UTC)
_TARGET = PushTarget(endpoint="https://push.example/abc", p256dh="key", auth="secret")
_CRON = "c" * 40
_SUBSCRIPTION = {
    "endpoint": "https://push.example/abc",
    "expirationTime": None,
    "keys": {"p256dh": "key", "auth": "secret"},
}


@dataclass
class FakeSender:
    """Records each push; raises the queued errors first, one per send."""

    public_key: str = "PUBLIC"
    sent: list[str] = field(default_factory=list)
    errors: list[Exception] = field(default_factory=list)

    def send(self, target: PushTarget, *, title: str, body: str, tag: str) -> None:
        """Record or fail one push."""
        del target, body
        if self.errors:
            raise self.errors.pop(0)
        self.sent.append(f"{tag}|{title}")


def _schedule(alerts: TimerAlertRepository, alert_id: str, seconds: float) -> None:
    schedule_timer_alert(
        alert_id=alert_id,
        target=_TARGET,
        label="Pasta",
        seconds=seconds,
        now=_NOW,
        alerts=alerts,
    )


def test_only_due_alerts_are_sent_then_forgotten(db_engine: Engine) -> None:
    """An alert goes out once its time comes, and never twice."""
    alerts = TimerAlertRepository(db_engine)
    sender = FakeSender()
    _schedule(alerts, "soon", 60)
    _schedule(alerts, "later", 600)

    report = send_due_alerts(
        now=_NOW + timedelta(seconds=61), alerts=alerts, sender=sender
    )
    again = send_due_alerts(
        now=_NOW + timedelta(seconds=62), alerts=alerts, sender=sender
    )

    assert sender.sent == ["soon|Pasta: time's up"]
    assert report.sent == 1
    assert again.sent == 0
    assert [a.id for a in alerts.due(_NOW + timedelta(hours=1))] == ["later"]


def test_rescheduling_moves_and_cancelling_forgets(db_engine: Engine) -> None:
    """A resumed or extended timer moves its alert; a paused one has none."""
    alerts = TimerAlertRepository(db_engine)
    _schedule(alerts, "t", 60)
    _schedule(alerts, "t", 120)

    assert alerts.due(_NOW + timedelta(seconds=90)) == []
    cancel_timer_alert(alert_id="t", alerts=alerts)
    assert alerts.due(_NOW + timedelta(hours=1)) == []


def test_a_failed_push_is_retried_and_a_gone_one_dropped(db_engine: Engine) -> None:
    """Passing failures stay for the next pass; a dead subscription does not."""
    alerts = TimerAlertRepository(db_engine)
    _schedule(alerts, "flaky", 60)
    _schedule(alerts, "gone", 61)
    sender = FakeSender(errors=[PushSendError("503"), PushTargetGoneError("410")])
    due = _NOW + timedelta(seconds=70)

    first = send_due_alerts(now=due, alerts=alerts, sender=sender)
    second = send_due_alerts(now=due, alerts=alerts, sender=sender)

    assert (first.retrying, first.dropped) == (1, 1)
    assert second.sent == 1
    assert sender.sent == ["flaky|Pasta: time's up"]


def test_a_stale_alert_is_dropped_not_sent(db_engine: Engine) -> None:
    """Ringing half an hour late would only confuse."""
    alerts = TimerAlertRepository(db_engine)
    _schedule(alerts, "old", 60)
    sender = FakeSender()

    report = send_due_alerts(
        now=_NOW + timedelta(minutes=30), alerts=alerts, sender=sender
    )

    assert report.dropped == 1
    assert sender.sent == []


@pytest.fixture
def sender() -> FakeSender:
    """Return a push sender that only records."""
    return FakeSender()


@pytest.fixture
def client(db_engine: Engine, sender: FakeSender) -> TestClient:
    """Build a password-protected app with Web Push on and a cron token."""
    app = create_app(
        deps=Deps(
            recipes=RecipeRepository(db_engine),
            extractions=ExtractionRepository(db_engine),
            user_state=UserStateRepository(db_engine),
            plans=PlanRepository(db_engine),
            pantry=PantryRepository(db_engine),
            kitchens=KitchenRepository(db_engine),
            settings=SettingsRepository(db_engine),
            targets=TargetRepository(db_engine),
            exercise_log=ExerciseLogRepository(db_engine),
            pending=PendingLinkRepository(db_engine),
            batches=BatchRepository(db_engine),
            timer_alerts=TimerAlertRepository(db_engine),
        ),
        auth=AuthConfig(username="user", password="pass", push_cron_token=_CRON),
    )
    app.dependency_overrides[get_push_sender] = lambda: sender
    return TestClient(app)


def test_the_app_schedules_and_cancels_a_timer_alert(client: TestClient) -> None:
    """PUT stores the alert, DELETE forgets it; both need the login."""
    body = {"subscription": _SUBSCRIPTION, "label": "Pasta", "seconds": 600}

    assert client.put("/api/push/alerts/a1", json=body).status_code == (
        HTTPStatus.UNAUTHORIZED
    )
    put = client.put("/api/push/alerts/a1", json=body, auth=("user", "pass"))
    gone = client.delete("/api/push/alerts/a1", auth=("user", "pass"))

    assert put.status_code == HTTPStatus.NO_CONTENT
    assert gone.status_code == HTTPStatus.NO_CONTENT


def test_the_key_is_served_to_a_signed_in_browser(client: TestClient) -> None:
    """The browser subscribes with the VAPID public key."""
    response = client.get("/api/push/key", auth=("user", "pass"))

    assert response.json() == {"public_key": "PUBLIC"}


def test_the_cron_token_only_sends_due_alerts(
    client: TestClient,
    sender: FakeSender,
) -> None:
    """The minute ping may send due alerts and do nothing else."""
    headers = {"Authorization": f"Bearer {_CRON}"}
    body = {"subscription": _SUBSCRIPTION, "label": "Pasta", "seconds": 600}

    ping = client.post("/api/push/send-due", headers=headers)
    other = client.put("/api/push/alerts/a2", json=body, headers=headers)

    assert ping.status_code == HTTPStatus.OK
    assert ping.json() == {"sent": 0, "dropped": 0, "retrying": 0}
    assert other.status_code == HTTPStatus.UNAUTHORIZED
    assert sender.sent == []


def test_push_answers_404_when_not_configured(client: TestClient) -> None:
    """Without VAPID keys the app says so instead of failing later."""
    app = client.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[get_push_sender] = lambda: None

    response = client.get("/api/push/key", auth=("user", "pass"))

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_unusable_subscription_keys_count_as_gone() -> None:
    """Keys that cannot encrypt anything never will, so the alert is dropped."""
    sender = WebPushSender(private_key=generate_vapid_key(), subject="mailto:t@x.org")
    target = PushTarget(endpoint="https://push.example/x", p256dh="k", auth="a")

    with pytest.raises(PushTargetGoneError):
        sender.send(target, title="t", body="b", tag="x")
