"""The app factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from miles import __version__
from miles.api import ui
from miles.api.errors import install_error_handlers
from miles.api.host_check import HostCheckMiddleware
from miles.api.router import api_router
from miles.config import Settings
from miles.db import create_db_engine
from miles.db.migrate import migrate_to_head


def create_app(settings: Settings, *, ui_dir: Path | None = None) -> FastAPI:
    """Build the MILES HTTP app. Nothing is opened until the app starts.

    ``ui_dir`` is the folder the built UI is served from. Leave it out for
    ``frontend/dist`` in the repo root; tests pass a temporary folder.

    A request for any host but this computer is refused before any route runs
    (:mod:`miles.api.host_check`).

    ``settings`` is on ``app.state`` as soon as the app is built, for routes
    that take :data:`miles.api.deps.SettingsDep`. A request that fails
    validation gets the MILES error body (:mod:`miles.api.errors`). FastAPI's
    ``/docs`` and ``/redoc`` pages are off, because they load outside scripts.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Any error here stops startup: never serve on a database that isn't
        # at the latest revision.
        migrate_to_head(settings)
        engine = create_db_engine(settings)
        app.state.engine = engine
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="MILES",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    app.state.settings = settings
    install_error_handlers(app)
    # Keep this the outermost middleware: add any other middleware above this
    # line, because the last one added runs first.
    app.add_middleware(HostCheckMiddleware)
    app.include_router(api_router)
    # Last, so every API route and FastAPI's own /openapi.json are matched first.
    ui.add_ui_route(app, ui.default_ui_dir() if ui_dir is None else ui_dir)
    return app
