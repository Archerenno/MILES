"""The objects the systems service gives out, as the API sends them."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class System(BaseModel):
    """A system, or a sub-system when ``parent_id`` is set."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    id: int
    uid: str
    parent_id: int | None
    name: str
    description: str
    archived_at: datetime | None
    """The system's own archive time. A parent's isn't copied to it."""
    version: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
