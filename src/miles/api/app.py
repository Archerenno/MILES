"""The app factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from miles import __version__
from miles.api.router import api_router
from miles.config import Settings
from miles.db import create_db_engine
from miles.db.migrate import migrate_to_head


def create_app(settings: Settings) -> FastAPI:
    """Build the MILES HTTP app. Nothing is opened until the app starts."""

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

    app = FastAPI(title="MILES", version=__version__, lifespan=lifespan)
    app.include_router(api_router)
    return app
