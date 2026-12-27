import functools
import logging
from collections.abc import Callable
from typing import Annotated, cast

from fastapi import Depends
from openai import OpenAI
from pydantic import BaseModel, ConfigDict
from starlette.requests import Request

from dispensa.ai.repair import build_extraction_agent, extract_recipe
from dispensa.api_session import MIN_SECRET_LENGTH, OWNER_STATE, LoginConfig
from dispensa.app.ingest import ThumbnailUploader
from dispensa.app.push_pass import PushClock
from dispensa.app.timer_alerts import PushSender
from dispensa.domain.errors import ConfigurationError
from dispensa.domain.models import ExtractedRecipe
from dispensa.images import configure, upload_thumbnail
from dispensa.instagram import CaptionFetch, fetch_public_caption
from dispensa.notify import WebPushSender
from dispensa.settings import Settings
from dispensa.storage.batches_db import BatchRepository
from dispensa.storage.db import create_db_engine, init_db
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

logger = logging.getLogger(__name__)


class Deps(BaseModel):
    """Repositories wired to one engine, shared across a running app."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    recipes: RecipeRepository
    extractions: ExtractionRepository
    user_state: UserStateRepository
    plans: PlanRepository
    pantry: PantryRepository
    kitchens: KitchenRepository
    settings: SettingsRepository
    targets: TargetRepository
    exercise_log: ExerciseLogRepository
    exercise_nudges: ExerciseNudgeRepository
    food_log: FoodLogRepository
    pending: PendingLinkRepository
    batches: BatchRepository
    timer_alerts: TimerAlertRepository


class AuthConfig(BaseModel):
    """HTTP Basic credentials and the capture token; empty values switch each off."""

    model_config = ConfigDict(frozen=True)

    username: str = ""
    password: str = ""
    capture_token: str = ""
    push_cron_token: str = ""


def build_deps(database_url: str) -> Deps:
    """Create an engine, initialise the schema, and wire every repository."""
    engine = create_db_engine(database_url)
    init_db(engine)
    return Deps(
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
    )


def auth_from_settings(settings: Settings) -> AuthConfig:
    """Read Basic-auth credentials and the capture token off the settings object.

    Raises ConfigurationError for a token too short to resist guessing.
    """
    tokens = {
        "CAPTURE_TOKEN": settings.capture_token,
        "PUSH_CRON_TOKEN": settings.push_cron_token,
    }
    for name, token in tokens.items():
        if token and len(token) < MIN_SECRET_LENGTH:
            msg = f"{name} must be at least {MIN_SECRET_LENGTH} characters"
            raise ConfigurationError(msg)
    return AuthConfig(
        username=settings.basic_auth_username,
        password=settings.basic_auth_password,
        capture_token=settings.capture_token,
        push_cron_token=settings.push_cron_token,
    )


def login_from_settings(settings: Settings) -> LoginConfig | None:
    """Return the web-login config, or None when the login is not configured.

    Raises ConfigurationError for a half-configured login, so a typo in one
    variable can never silently fall back to a weaker setup.
    """
    required = {
        "WORKOS_CLIENT_ID": settings.workos_client_id,
        "WORKOS_API_KEY": settings.workos_api_key,
        "WORKOS_REDIRECT_URI": settings.workos_redirect_uri,
        "SESSION_SECRET": settings.session_secret,
    }
    if not any(required.values()):
        return None
    missing = [name for name, value in required.items() if not value]
    if not settings.mcp_oauth_allowed_subjects.split():
        missing.append("MCP_OAUTH_ALLOWED_SUBJECTS")
    if missing:
        msg = f"{', '.join(missing)} required to enable the web login"
        raise ConfigurationError(msg)
    if len(settings.session_secret) < MIN_SECRET_LENGTH:
        msg = f"SESSION_SECRET must be at least {MIN_SECRET_LENGTH} characters"
        raise ConfigurationError(msg)
    return LoginConfig(
        client_id=settings.workos_client_id,
        api_key=settings.workos_api_key,
        redirect_uri=settings.workos_redirect_uri,
        session_secret=settings.session_secret,
        allowed_subjects=frozenset(settings.mcp_oauth_allowed_subjects.split()),
    )


def get_deps(request: Request) -> Deps:
    """Return the Deps bound to the running app (set in create_app)."""
    return cast("Deps", request.app.state.deps)


DepsDep = Annotated[Deps, Depends(get_deps)]


def is_owner(request: Request) -> bool:
    """Return True when the auth layer recognised the owner on this request.

    Fails closed: a request the auth layer never marked is not the owner's.
    """
    return getattr(request.state, OWNER_STATE, False) is True


OwnerDep = Annotated[bool, Depends(is_owner)]


@functools.cache
def get_openai_client() -> OpenAI:
    """Create one OpenAI client per process, for endpoints that embed a query."""
    return OpenAI(api_key=Settings().require_openai_api_key())


OpenAIClientDep = Annotated[OpenAI, Depends(get_openai_client)]


@functools.cache
def get_settings() -> Settings:
    """Return the app settings, for endpoints that reach OpenAI (batch extraction)."""
    return Settings()


SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_caption_fetcher() -> Callable[[str], CaptionFetch]:
    """Return the public caption reader; tests override this with a fake."""
    return fetch_public_caption


CaptionFetcherDep = Annotated[
    Callable[[str], CaptionFetch],
    Depends(get_caption_fetcher),
]


@functools.cache
def get_recipe_extractor() -> Callable[[str], ExtractedRecipe]:
    """Return a one-recipe extractor for re-extractions; tests override this."""
    agent = build_extraction_agent(api_key=Settings().require_openai_api_key())

    def extract(caption: str) -> ExtractedRecipe:
        return extract_recipe(agent, caption)

    return extract


RecipeExtractorDep = Annotated[
    Callable[[str], ExtractedRecipe],
    Depends(get_recipe_extractor),
]


@functools.cache
def get_thumbnail_uploader() -> ThumbnailUploader | None:
    """Return the Cloudinary uploader, or None when Cloudinary is not configured.

    Without it imported recipes simply have no picture yet; the import itself
    still works, and the next import with Cloudinary set catches up.
    """
    try:
        config = Settings().require_cloudinary()
    except ConfigurationError:
        logger.warning("Cloudinary is not configured: imported recipes get no image")
        return None
    configure(config=config)
    return upload_thumbnail


ThumbnailUploaderDep = Annotated[
    ThumbnailUploader | None,
    Depends(get_thumbnail_uploader),
]


@functools.cache
def get_push_sender() -> WebPushSender | None:
    """Return the Web Push sender, or None when VAPID is not configured."""
    settings = Settings()
    if not settings.vapid_private_key or not settings.vapid_subject:
        return None
    return WebPushSender(
        private_key=settings.vapid_private_key,
        subject=settings.vapid_subject,
    )


def get_push_clock(request: Request) -> PushClock:
    """Return the running app's push clock (set in create_app)."""
    return cast("PushClock", request.app.state.push_clock)


PushClockDep = Annotated[PushClock, Depends(get_push_clock)]
PushSenderDep = Annotated[PushSender | None, Depends(get_push_sender)]
