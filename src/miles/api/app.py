"""The app factory."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from miles import __version__
from miles.ai.client import ClaudeClient
from miles.ai.conversation import sweep_pending_messages
from miles.ai.service import build_ai_service, sweep_started_calls
from miles.api import ui
from miles.api.errors import install_error_handlers
from miles.api.host_check import HostCheckMiddleware
from miles.api.router import api_router
from miles.api.startup import QuietStartupMiddleware
from miles.calendar import scheduler
from miles.calendar.model import CalendarProvider
from miles.calendar.service import build_calendar_service
from miles.config import Settings
from miles.db import create_db_engine
from miles.db.migrate import migrate_to_head
from miles.feedback.github import GitHub


def create_app(
    settings: Settings,
    *,
    ui_dir: Path | None = None,
    claude_client: ClaudeClient | None = None,
    calendar_providers: Sequence[CalendarProvider] | None = None,
    calendar_auto_pull: bool = True,
    gh_command: Sequence[str] | None = None,
) -> FastAPI:
    """Build the MILES HTTP app. Nothing is opened until the app starts.

    ``ui_dir`` is the folder the built UI is served from. Leave it out for
    ``frontend/dist`` in the repo root; tests pass a temporary folder.

    ``claude_client`` is for tests only, which pass a fake. Leave it out and the
    real client is built at start if a usable key is set. With no key there is
    none, and the app runs without it.

    ``calendar_providers`` is for tests only, which pass fakes. Leave it out and
    the providers of the configured calendar sources are built at start.

    While a calendar source is configured, a task pulls each source when it is
    due (:mod:`miles.calendar.scheduler`). ``calendar_auto_pull`` is for tests
    only, which switch that off. When the app stops, the task is cancelled, and
    then a calendar pull gets a moment to end before the engine is disposed.

    ``gh_command`` is for tests only, which pass a fake ``gh``. Leave it out and
    the real GitHub CLI is run, and only when the owner sends a feedback note.

    A request for any host but this computer is refused before any route runs
    (:mod:`miles.api.host_check`).

    An error that stops startup is raised and also left on
    ``app.state.startup_error``, and its traceback isn't sent to the server
    (:mod:`miles.api.startup`).

    ``settings`` is on ``app.state`` as soon as the app is built, for routes
    that take :data:`miles.api.deps.SettingsDep`. A request that fails
    validation gets the MILES error body (:mod:`miles.api.errors`). FastAPI's
    ``/docs`` and ``/redoc`` pages are off, because they load outside scripts.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.startup_error = None
        started = False
        try:
            # Any error here stops startup: never serve on a database that isn't
            # at the latest revision.
            migrate_to_head(settings)
            engine = create_db_engine(settings)
            app.state.engine = engine
            try:
                sweep_started_calls(engine)
                sweep_pending_messages(engine)
                app.state.ai_service = build_ai_service(settings, engine, claude_client)
                calendar = build_calendar_service(settings, engine, calendar_providers)
                app.state.calendar = calendar
                task = None
                if calendar_auto_pull and calendar.has_configured_source:
                    task = asyncio.create_task(scheduler.run(calendar, engine))
                try:
                    started = True
                    yield
                finally:
                    if task is not None:
                        task.cancel()
                        await asyncio.wait([task])
                    calendar.stop()
            finally:
                engine.dispose()
        except Exception as error:
            if not started:
                app.state.startup_error = error
            raise

    app = FastAPI(
        title="MILES",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.github = GitHub(gh_command)
    app.state.startup_error = None
    install_error_handlers(app)
    app.add_middleware(QuietStartupMiddleware)
    # Keep this the outermost middleware: add any other middleware above this
    # line, because the last one added runs first.
    app.add_middleware(HostCheckMiddleware)
    app.include_router(api_router)
    # Last, so every API route and FastAPI's own /openapi.json are matched first.
    ui.add_ui_route(app, ui.default_ui_dir() if ui_dir is None else ui_dir)
    return app
