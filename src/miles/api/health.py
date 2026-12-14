"""``GET /api/health``: which MILES is running, on which database revision."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from miles import __version__
from miles.api.deps import EngineDep
from miles.db.migrate import current_revision

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    name: str
    version: str
    db_revision: str


@router.get("/health")
def get_health(engine: EngineDep) -> HealthResponse:
    revision = current_revision(engine)
    if revision is None:
        raise HTTPException(status_code=503, detail="The database is not migrated.")
    return HealthResponse(
        status="ok", name="MILES", version=__version__, db_revision=revision
    )
