"""The objects the systems service gives out, as the API sends them."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from miles.systems.kinds import AnyDefinition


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


class Primitive(BaseModel):
    """One primitive of a system: its definition, state and computed values."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    id: int
    uid: str
    system_id: int
    kind: str
    name: str
    notes: str
    definition: AnyDefinition
    state: dict[str, Any]
    """``{}`` for a kind without state."""
    derived: dict[str, Any]
    """Computed on each read, such as a rotation's ``next_item_id``."""
    definition_version: int
    state_version: int
    archived_at: datetime | None
    """The primitive's own archive time. A system's isn't copied to it."""
    created_at: datetime
    updated_at: datetime
