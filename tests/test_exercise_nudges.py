import itertools
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from http import HTTPStatus
from random import SystemRandom
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import Engine

from dispensa.api import create_app
from dispensa.app.exercise_card import (
    days_moved,
    draw_exercise,
    find_exercise,
    surprise_exercises,
)
from dispensa.app.exercise_nudges import send_due_nudge, turn_on_nudges
from dispensa.app.push_pass import PushClock, PushStores
from dispensa.deps import Deps, get_push_sender
from dispensa.domain.errors import PushSendError, PushTargetGoneError
from dispensa.domain.exercise_log import (
    ExerciseCategory,
    ExerciseCompletion,
    ExerciseProgram,
)
from dispensa.domain.exercise_nudges import (
    NUDGES_PER_DAY,
    NudgeHours,
    NudgePlan,
    next_nudge_at,
)
from dispensa.domain.timer_alerts import PushTarget
from dispensa.storage.batches_db import BatchRepository
from dispensa.storage.exercise_log_db import ExerciseLogRepository
from dispensa.storage.exercise_nudges_db import ExerciseNudgeRepository
from dispensa.storage.extractions_db import ExtractionRepository
from dispensa.storage.food_log_db import FoodLogRepository
from dispensa.storage.kitchens_db import KitchenRepository
from dispensa.storage.pantry_db import PantryRepository
from dispensa.storage.pending_db import PendingLinkRepository
from dispensa.storage.plans_db import PlanRepository
from dispensa.storage.recipes_db import RecipeRepository
from dispensa.storage.settings_db import SettingsRepository
from dispensa.storage.targets_db import TargetRepository
from dispensa.storage.timer_alerts_db import TimerAlertRepository
from dispensa.storage.user_state_db import UserStateRepository

_RNG = SystemRandom()
_ZONE = "Europe/Rome"
_ROME = ZoneInfo(_ZONE)
_MONDAY = date(2026, 12, 21)
_HOURS = NudgeHours()
_TARGET = PushTarget(endpoint="https://push.example/abc", p256dh="key", auth="secret")
_SUBSCRIPTION = {
    "endpoint": "https://push.example/abc",
    "keys": {"p256dh": "key", "auth": "secret"},
}
_GENTLE = 30
_DRAWS = 50


@dataclass
class FakeSender:
    """Records each push's link; raises the queued errors first."""

    public_key: str = "PUBLIC"
    urls: list[str | None] = field(default_factory=list)
    errors: list[Exception] = field(default_factory=list)

    def send(
        self,
        target: PushTarget,
        *,
        title: str,
        body: str,
        tag: str,
        url: str | None = None,
    ) -> None:
        """Record or fail one push."""
        del target, title, body, tag
        if self.errors:
            raise self.errors.pop(0)
        self.urls.append(url)


def _rome(day: date, hour: int, minute: int = 0) -> datetime:
    """Return a Rome wall-clock moment."""
    return datetime.combine(day, time(hour, minute), _ROME)


def _moments(start: datetime, *, count: int) -> Iterator[datetime]:
    """Yield the next nudges, each drawn right after the one before."""
    moment = start
    for _ in range(count):
        moment = next_nudge_at(after=moment, time_zone=_ZONE, hours=_HOURS, rng=_RNG)
        yield moment.astimezone(_ROME)


def _done(
    exercise_id: str,
    *,
    program: ExerciseProgram = ExerciseProgram.BACK,
    day: date = _MONDAY,
) -> ExerciseCompletion:
    """Build one logged exercise."""
    return ExerciseCompletion(
        client_id=f"{program}-{exercise_id}-{day}",
        exercise_id=exercise_id,
        exercise=exercise_id,
        program=program,
        category=ExerciseCategory.MOBILIZE,
        done_on=day,
        completed_at=datetime.combine(day, time(12), UTC),
    )


def _turn_on(engine: Engine, *, now: datetime) -> NudgePlan:
    """Turn nudges on with the default hours."""
    return turn_on_nudges(
        target=_TARGET,
        time_zone=_ZONE,
        hours=_HOURS,
        now=now,
        nudges=ExerciseNudgeRepository(engine),
        rng=_RNG,
    )


@pytest.fixture
def client(engine: Engine) -> TestClient:
    """Return a client over an auth-disabled app with a fake push service."""
    app = create_app(
        deps=Deps(
            recipes=RecipeRepository(engine),
            extractions=ExtractionRepository(engine),
            user_state=UserStateRepository(engine),
            plans=PlanRepository(engine),
            pantry=PantryRepository(engine),
            kitchens=KitchenRepository(engine),
            settings=SettingsRepository(engine),
            targets=TargetRepository(engine),
            exercise_log=ExerciseLogRepository(engine),
            exercise_nudges=ExerciseNudgeRepository(engine),
            food_log=FoodLogRepository(engine),
            pending=PendingLinkRepository(engine),
            batches=BatchRepository(engine),
            timer_alerts=TimerAlertRepository(engine),
        ),
    )
    sender = FakeSender()
    app.dependency_overrides[get_push_sender] = lambda: sender
    return TestClient(app)


def test_each_day_gets_its_nudges_inside_the_hours_and_apart() -> None:
    """Three a day, never before 11 or after 20, never less than an hour apart."""
    for _ in range(_DRAWS):
        moments = list(_moments(_rome(_MONDAY, 7), count=NUDGES_PER_DAY * 2))
        assert [m.date() for m in moments] == (
            [_MONDAY] * NUDGES_PER_DAY + [_MONDAY + timedelta(days=1)] * NUDGES_PER_DAY
        )
        assert all(time(11) <= m.time() < time(20) for m in moments)
        gaps = [b - a for a, b in itertools.pairwise(moments)]
        assert min(gaps) >= timedelta(hours=1)


def test_turning_on_in_the_evening_waits_for_tomorrow() -> None:
    """No nudge arrives once the last slot has begun."""
    (moment,) = _moments(_rome(_MONDAY, 19), count=1)

    assert moment.date() == _MONDAY + timedelta(days=1)


def test_nudges_follow_local_time_across_the_clock_change() -> None:
    """11:00 stays 11:00 on the wall when summer time starts."""
    (moment,) = _moments(_rome(date(2027, 3, 27), 21), count=1)

    assert moment.date() == date(2027, 3, 28)
    assert time(11) <= moment.time() < time(13)


def test_hours_too_short_for_the_nudges_are_refused() -> None:
    """The window must hold one hour per nudge."""
    with pytest.raises(ValidationError):
        NudgeHours(first_hour=11, last_hour=13)


def test_only_gentle_exercises_are_offered() -> None:
    """Strengthen and Activate move up by hand, so a surprise never uses them."""
    cards = surprise_exercises()

    assert len(cards) == _GENTLE
    assert {card.category for card in cards} == {
        ExerciseCategory.MOBILIZE,
        ExerciseCategory.MOVE,
    }


def test_the_draw_avoids_what_was_done_today_and_what_was_skipped(
    engine: Engine,
) -> None:
    """With one exercise left it is always that one."""
    log = ExerciseLogRepository(engine)
    *done, skipped, left = surprise_exercises()
    for card in done:
        log.add(_done(card.exercise.id, program=card.program))

    card = draw_exercise(day=_MONDAY, skip=[skipped.key], log=log, rng=_RNG)

    assert card == left


def test_the_draw_repeats_once_everything_is_done(engine: Engine) -> None:
    """A keen day never runs out of cards."""
    log = ExerciseLogRepository(engine)
    for card in surprise_exercises():
        log.add(_done(card.exercise.id, program=card.program))

    assert draw_exercise(day=_MONDAY, skip=(), log=log, rng=_RNG)


def test_a_week_counts_each_day_once_across_programs(engine: Engine) -> None:
    """Two exercises on one day are one day; last week does not count."""
    log = ExerciseLogRepository(engine)
    log.add(_done("pelvic-lift"))
    log.add(_done("fist", program=ExerciseProgram.WRIST))
    log.add(_done("pelvic-lift", day=_MONDAY + timedelta(days=2)))
    log.add(_done("pelvic-lift", day=_MONDAY - timedelta(days=1)))

    days = days_moved(day=_MONDAY + timedelta(days=6), log=log)

    assert days == (_MONDAY, _MONDAY + timedelta(days=2))


def test_a_due_nudge_links_to_its_exercise_and_plans_the_next(engine: Engine) -> None:
    """Sent once, with the exercise to open, and the next moment is later."""
    nudges = ExerciseNudgeRepository(engine)
    sender = FakeSender()
    plan = _turn_on(engine, now=_rome(_MONDAY, 7))

    for _ in range(2):
        send_due_nudge(
            now=plan.next_at,
            nudges=nudges,
            log=ExerciseLogRepository(engine),
            sender=sender,
            rng=_RNG,
        )

    (url,) = sender.urls
    assert url is not None
    assert find_exercise(url.removeprefix("/#move/")) is not None
    after = nudges.get()
    assert after is not None
    assert after.next_at > plan.next_at


@pytest.mark.parametrize(
    ("late", "error", "still_on"),
    [
        (timedelta(hours=1), None, True),
        (timedelta(), PushSendError("503"), True),
        (timedelta(), PushTargetGoneError("410"), False),
    ],
)
def test_a_missed_nudge_is_skipped_and_a_dead_phone_turns_them_off(
    engine: Engine,
    late: timedelta,
    error: Exception | None,
    *,
    still_on: bool,
) -> None:
    """Late and failed nudges never pile up; only a gone subscription stops them."""
    nudges = ExerciseNudgeRepository(engine)
    sender = FakeSender(errors=[error] if error is not None else [])
    plan = _turn_on(engine, now=_rome(_MONDAY, 7))
    now = plan.next_at + late

    report = send_due_nudge(
        now=now,
        nudges=nudges,
        log=ExerciseLogRepository(engine),
        sender=sender,
        rng=_RNG,
    )

    assert (report.sent, report.dropped) == (0, 1)
    assert sender.urls == []
    after = nudges.get()
    assert (after is not None) is still_on
    assert after is None or after.next_at > now


def test_the_minute_ping_sends_the_nudge_when_its_moment_comes(engine: Engine) -> None:
    """The ping's clock sleeps until the nudge, not past it."""
    sender = FakeSender()
    clock = PushClock()
    stores = PushStores(
        alerts=TimerAlertRepository(engine),
        nudges=ExerciseNudgeRepository(engine),
        log=ExerciseLogRepository(engine),
    )
    plan = _turn_on(engine, now=_rome(_MONDAY, 10))

    early = plan.next_at - timedelta(minutes=1)
    clock.run(now=early, stores=stores, sender=sender, rng=_RNG)
    assert sender.urls == []
    report = clock.run(now=plan.next_at, stores=stores, sender=sender, rng=_RNG)

    assert report.sent == len(sender.urls) == 1


def test_nudges_turn_on_change_hours_and_turn_off(client: TestClient) -> None:
    """The page's whole conversation with the server."""
    path = "/api/exercise-nudges"
    off = {"on": False, "first_hour": 11, "last_hour": 20, "per_day": NUDGES_PER_DAY}
    later = {"hours": {"first_hour": 14, "last_hour": 22}}
    assert client.get(path).json() == off
    assert client.put(f"{path}/hours", json=later).status_code == HTTPStatus.CONFLICT

    body = {"subscription": _SUBSCRIPTION, "time_zone": _ZONE}
    assert client.put(path, json=body).json() == off | {"on": True}
    assert client.put(f"{path}/hours", json=later).json() == (
        off | {"on": True, "first_hour": 14, "last_hour": 22}
    )

    assert client.delete(path).status_code == HTTPStatus.NO_CONTENT
    assert client.get(path).json() == off


def test_an_unknown_time_zone_is_refused(client: TestClient) -> None:
    """A made-up zone is the request's mistake, not a crash."""
    response = client.put(
        "/api/exercise-nudges",
        json={"subscription": _SUBSCRIPTION, "time_zone": "Mars/Olympus"},
    )

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_the_card_shows_the_nudged_exercise_and_the_week(client: TestClient) -> None:
    """A nudge's link opens its own exercise; an unknown one still gets a card."""
    client.post(
        "/api/exercise-log",
        json={
            "client_id": "a",
            "exercise_id": "squat",
            "exercise": "Squat",
            "category": "Strengthen",
            "done_on": "2026-12-22",
            "completed_at": "2026-12-22T10:00:00+00:00",
        },
    )
    path = "/api/exercise-nudges/card"
    params = {"day": "2026-12-25", "show": "back:pelvic-lift"}

    card = client.get(path, params=params).json()

    assert card["exercise"] == "Pelvic Lift"
    assert card["category"] == "Mobilize"
    assert card["active_days"] == ["2026-12-22"]
    unknown = client.get(path, params=params | {"show": "back:gone"})
    assert unknown.status_code == HTTPStatus.OK
