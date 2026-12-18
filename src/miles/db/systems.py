"""Storage for ML-02: systems, their primitives, the ledger and the active system.

These are table models only. Nothing here validates: the systems service
(``miles.systems``, in later tasks) checks every value before it is written.

- Rows are never deleted. Every table uses ``AUTOINCREMENT``, so an id is never
  given out twice.
- JSON values are replaced, never changed in place: assign a new dict, because
  the ORM doesn't notice a change inside the old one.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, Column
from sqlmodel import Field

from miles.db.base import MilesModel, UTCDateTime


class System(MilesModel, table=True):
    """A system, or a sub-system when ``parent_id`` is set."""

    __tablename__ = "system"
    __table_args__ = {"sqlite_autoincrement": True}

    uid: str = Field(unique=True)
    parent_id: int | None = Field(default=None, foreign_key="system.id")
    name: str
    description: str = ""
    archived_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    version: int = 1


class SystemPrimitive(MilesModel, table=True):
    """One primitive of a system: its kind, definition and current state."""

    __tablename__ = "system_primitive"
    __table_args__ = {"sqlite_autoincrement": True}

    uid: str = Field(unique=True)
    system_id: int = Field(foreign_key="system.id", index=True)
    kind: str
    schema_version: int
    name: str
    notes: str = ""
    definition: dict[str, Any] = Field(sa_type=JSON(none_as_null=True), nullable=False)
    # sa_column, so the default stays in Python: given sa_type, SQLModel would
    # also make it a column default, and an explicit None would be stored as {}.
    state: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON(none_as_null=True), nullable=False),
    )
    definition_version: int = 1
    state_version: int = 1
    archived_at: datetime | None = Field(default=None, sa_type=UTCDateTime)


class LedgerEntry(MilesModel, table=True):
    """One change to a primitive's balance."""

    __tablename__ = "ledger_entry"
    __table_args__ = {"sqlite_autoincrement": True}

    uid: str = Field(unique=True)
    primitive_id: int = Field(foreign_key="system_primitive.id", index=True)
    amount: int
    reason: str
    rule_id: str | None = None
    occurred_at: datetime = Field(sa_type=UTCDateTime, nullable=False)


class ActiveSystem(MilesModel, table=True):
    """The pointer to the active system. The table holds at most one row."""

    __tablename__ = "active_system"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        {"sqlite_autoincrement": True},
    )

    system_id: int | None = Field(default=None, foreign_key="system.id")
