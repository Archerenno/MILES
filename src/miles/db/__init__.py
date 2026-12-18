"""MILES storage core: the SQLite engine, sessions and the base model.

Conventions for every table in MILES:

- Subclass :class:`MilesModel`, which supplies ``id``, ``created_at`` and
  ``updated_at``.
- Import the module that defines the table in :mod:`miles.db.models`, so
  Alembic sees it.
- Never call ``create_all`` in production code. The schema comes from Alembic
  migrations, run by :mod:`miles.db.migrate`; only tests create tables directly.
- Datetimes are timezone-aware UTC. Use :class:`UTCDateTime` for any further
  datetime column; it rejects naive values.
- Use :class:`DecimalText` for an exact decimal; SQLite has no decimal type.
- Sessions never commit on their own. Callers commit explicitly.

Within ``miles``, this package imports only :mod:`miles.config`.
"""

from miles.db.base import (
    NAMING_CONVENTION,
    DecimalText,
    MilesModel,
    UTCDateTime,
    metadata,
    utc_now,
)
from miles.db.engine import create_db_engine
from miles.db.session import iter_session

__all__ = [
    "NAMING_CONVENTION",
    "DecimalText",
    "MilesModel",
    "UTCDateTime",
    "create_db_engine",
    "iter_session",
    "metadata",
    "utc_now",
]
