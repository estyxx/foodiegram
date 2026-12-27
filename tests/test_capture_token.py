from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from dispensa.api import create_app
from dispensa.deps import AuthConfig, Deps, auth_from_settings
from dispensa.domain.errors import ConfigurationError
from dispensa.settings import Settings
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

_TOKEN = "t" * 40
_BEARER = {"Authorization": f"Bearer {_TOKEN}"}
# A caption in the body skips the Instagram lookup, so no test touches the network.
_LINK = {"url": "https://www.instagram.com/p/CAP123/", "caption": "Pasta e ceci"}


@pytest.fixture
def client(db_engine: Engine) -> TestClient:
    """Build a password-protected client that also accepts the capture token."""
    deps = Deps(
        recipes=RecipeRepository(db_engine),
        extractions=ExtractionRepository(db_engine),
        user_state=UserStateRepository(db_engine),
        plans=PlanRepository(db_engine),
        pantry=PantryRepository(db_engine),
        kitchens=KitchenRepository(db_engine),
        settings=SettingsRepository(db_engine),
        targets=TargetRepository(db_engine),
        exercise_log=ExerciseLogRepository(db_engine),
        exercise_nudges=ExerciseNudgeRepository(db_engine),
        food_log=FoodLogRepository(db_engine),
        pending=PendingLinkRepository(db_engine),
        batches=BatchRepository(db_engine),
        timer_alerts=TimerAlertRepository(db_engine),
    )
    auth = AuthConfig(username="user", password="pass", capture_token=_TOKEN)
    return TestClient(create_app(deps=deps, auth=auth))


def test_capture_token_queues_a_link(client: TestClient) -> None:
    """The Shortcut's token adds a link without the app password."""
    response = client.post("/api/instagram/queue", json=_LINK, headers=_BEARER)

    assert response.status_code == HTTPStatus.CREATED
    assert response.json()["code"] == "CAP123"


def test_capture_token_sets_no_session_cookie(client: TestClient) -> None:
    """A queue add with the token never turns into a login for later requests."""
    client.post("/api/instagram/queue", json=_LINK, headers=_BEARER)

    assert not client.cookies
    assert client.get("/api/instagram/queue").status_code == HTTPStatus.UNAUTHORIZED


def test_capture_token_opens_no_other_endpoint(client: TestClient) -> None:
    """Reading the queue or any other route still needs the real login."""
    assert (
        client.get("/api/instagram/queue", headers=_BEARER).status_code
        == HTTPStatus.UNAUTHORIZED
    )
    assert client.get("/api/targets", headers=_BEARER).status_code == (
        HTTPStatus.UNAUTHORIZED
    )
    assert (
        client.post("/api/instagram/queue/extract", headers=_BEARER).status_code
        == HTTPStatus.UNAUTHORIZED
    )


def test_a_wrong_capture_token_is_refused(client: TestClient) -> None:
    """Only the exact token passes."""
    response = client.post(
        "/api/instagram/queue",
        json=_LINK,
        headers={"Authorization": f"Bearer {'x' * 40}"},
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED


def test_capture_token_setting_must_be_long() -> None:
    """An empty token is off; a short one refuses to boot."""
    base = Settings(_env_file=None)

    assert auth_from_settings(base).capture_token == ""
    assert auth_from_settings(
        base.model_copy(update={"capture_token": _TOKEN})
    ).capture_token == (_TOKEN)
    with pytest.raises(ConfigurationError):
        auth_from_settings(base.model_copy(update={"capture_token": "short"}))
