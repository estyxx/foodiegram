import functools
import logging
import mimetypes
import time
from pathlib import Path
from typing import TYPE_CHECKING

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from dispensa.api_auth import BasicAuthMiddleware
from dispensa.api_headers import SecurityHeadersMiddleware
from dispensa.api_login import CodeExchanger, WorkOSCodeExchanger, build_login_router
from dispensa.app.push_pass import PushClock
from dispensa.app.version import log_runtime_probe
from dispensa.deps import (
    AuthConfig,
    Deps,
    auth_from_settings,
    build_deps,
    login_from_settings,
)
from dispensa.routers import (
    exercise_log,
    exercise_nudges,
    food_log,
    instagram,
    kitchens,
    meta,
    pantry,
    plans,
    push,
    recipes,
    targets,
)
from dispensa.settings import Settings

if TYPE_CHECKING:
    import os
    from collections.abc import Callable

    from starlette.responses import Response
    from starlette.types import Scope

    from dispensa.api_session import LoginConfig

logger = logging.getLogger(__name__)

# Python's mimetypes does not know .webmanifest; register it so StaticFiles
# serves the web app manifest with the correct media type.
mimetypes.add_type("application/manifest+json", ".webmanifest")

_FRONTEND = Path(__file__).parent.parent.parent / "frontend"

# Static files are not fingerprinted, so a deploy replaces them in place. "no-cache"
# lets the browser keep a copy but check its ETag on every use (a cheap 304, and a
# public request, so it never triggers a login). With no header at all browsers
# guess freshness from Last-Modified and can show a stale page for days.
_REVALIDATE = "no-cache"


class _RevalidatingStaticFiles(StaticFiles):
    """Static files the browser may store but must revalidate on every use."""

    def file_response(
        self,
        full_path: str | os.PathLike[str],
        stat_result: os.stat_result,
        scope: Scope,
        status_code: int = 200,
    ) -> Response:
        """Serve the file with Cache-Control: no-cache (also kept on a 304)."""
        response = super().file_response(full_path, stat_result, scope, status_code)
        response.headers["Cache-Control"] = _REVALIDATE
        return response


def create_app(
    *,
    deps: Deps,
    auth: AuthConfig | None = None,
    login: LoginConfig | None = None,
    exchanger: CodeExchanger | None = None,
    cors_origins: list[str] | None = None,
    frontend_dir: Path | None = None,
    git_sha: str = "",
    deployment_id: str = "",
    clock: Callable[[], float] = time.time,
) -> FastAPI:
    """Build a FastAPI app wired to deps, behind the web login and/or Basic auth.

    login turns on the WorkOS sign-in; exchanger is injectable for tests.
    """
    auth = auth or AuthConfig()
    frontend = frontend_dir or _FRONTEND
    # No /docs, /redoc or /openapi.json: they are public pages (only /api/ is
    # guarded) that would map every private endpoint for a visitor.
    app = FastAPI(title="Dispensa API", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.deps = deps
    app.state.push_clock = PushClock()
    app.state.git_sha = git_sha
    app.state.deployment_id = deployment_id

    app.add_middleware(
        BasicAuthMiddleware,
        username=auth.username,
        password=auth.password,
        capture_token=auth.capture_token,
        push_cron_token=auth.push_cron_token,
        login=login,
        clock=clock,
    )
    # The all-recipes list is a large JSON payload; compress it (and the JS/CSS)
    # so transfer time doesn't dominate load on slower connections.
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    # The SPA is served same-origin, so CORS stays off unless an explicit
    # allowlist is configured; never pair credentials with a wildcard origin.
    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # Added last, so it runs first: the 401 from the auth layer gets the
    # headers too.
    app.add_middleware(SecurityHeadersMiddleware)

    app.include_router(recipes.router)
    app.include_router(plans.router)
    app.include_router(pantry.router)
    app.include_router(kitchens.router)
    app.include_router(targets.router)
    app.include_router(meta.router)
    app.include_router(exercise_log.router)
    app.include_router(exercise_nudges.router)
    app.include_router(food_log.router)
    app.include_router(instagram.router)
    app.include_router(push.router)
    if login is not None:
        app.include_router(
            build_login_router(
                config=login,
                exchanger=exchanger
                or WorkOSCodeExchanger(
                    client_id=login.client_id,
                    api_key=login.api_key,
                ),
                clock=clock,
            ),
        )

    @app.get("/")
    async def serve_index() -> FileResponse:
        """Serve the frontend SPA."""
        return FileResponse(
            frontend / "index.html",
            headers={"Cache-Control": _REVALIDATE},
        )

    app.mount("/", _RevalidatingStaticFiles(directory=frontend), name="static")
    return app


@functools.cache
def _default_app() -> FastAPI:
    """Build the production app from environment settings, once per process."""
    settings = Settings()
    log_runtime_probe()
    return create_app(
        deps=build_deps(settings.database_url),
        auth=auth_from_settings(settings),
        login=login_from_settings(settings),
        cors_origins=settings.cors_origins(),
        frontend_dir=settings.frontend_dir,
        git_sha=settings.git_sha,
        deployment_id=settings.fastapicloud_deployment_id,
    )


def __getattr__(name: str) -> object:
    """Expose a lazily-built `app` for uvicorn without import-time side effects."""
    if name == "app":
        return _default_app()
    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)


def main() -> None:
    """Start the API server using host/port from Settings."""
    settings = Settings()
    uvicorn.run(
        "dispensa.api:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
    )
