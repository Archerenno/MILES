"""The base model, the shared metadata and the custom column types.

Constraint names come from :data:`NAMING_CONVENTION`, because SQLite
constraints can only be altered later (in Alembic's batch mode) if they are
named. A ``CheckConstraint`` must be given an explicit name; an unnamed one
raises as soon as the model class is defined.
"""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, String
from sqlalchemy.types import TypeDecorator
from sqlmodel import Field, SQLModel

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# Must be set before any table model is defined. It always is, because every
# table model imports MilesModel from this module first.
metadata = SQLModel.metadata
metadata.naming_convention = NAMING_CONVENTION


def utc_now() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def _now() -> datetime:
    # Looks utc_now up on each call, so tests can patch it to control the clock.
    return utc_now()


class UTCDateTime(TypeDecorator[datetime]):
    """A datetime column that is timezone-aware UTC on both sides.

    SQLite drops timezone information. This type stores the UTC value and
    re-attaches UTC on read. Binding a naive datetime raises ``ValueError``.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(
        self, value: datetime | None, dialect: Any
    ) -> datetime | None:
        if value is None:
            return None
        if value.utcoffset() is None:
            raise ValueError(
                f"naive datetime {value!r} rejected: use a timezone-aware datetime"
            )
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(
        self, value: datetime | None, dialect: Any
    ) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


class DecimalText(TypeDecorator[Decimal]):
    """An exact decimal column, stored as the decimal's text.

    SQLite has no decimal type. This type stores ``str(value)`` and reads it
    back as a :class:`~decimal.Decimal` with the same digits. Binding anything
    that isn't a finite ``Decimal`` raises ``ValueError``.
    """

    impl = String
    cache_ok = True

    def process_bind_param(self, value: Decimal | None, dialect: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, Decimal):
            raise ValueError(
                f"{type(value).__name__} {value!r} rejected: use a Decimal"
            )
        if not value.is_finite():
            raise ValueError(f"Decimal {value!r} rejected: use a finite Decimal")
        return str(value)

    def process_result_value(self, value: str | None, dialect: Any) -> Decimal | None:
        return None if value is None else Decimal(value)


class MilesModel(SQLModel):
    """Base class for every MILES table model (not a table itself).

    ``created_at`` is set on insert; ``updated_at`` on insert and on every
    update that changes a column. Both are set here, never by the database.
    """

    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(
        default_factory=_now, sa_type=UTCDateTime, nullable=False
    )
    updated_at: datetime = Field(
        default_factory=_now,
        sa_type=UTCDateTime,
        nullable=False,
        sa_column_kwargs={"onupdate": _now},
    )
