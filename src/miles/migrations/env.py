"""Alembic environment, run by both ``miles.db.migrate`` and the CLI.

The database comes from MILES settings, never from ``alembic.ini``.
"""

from alembic import context
from alembic.util import CommandError

import miles.db.models  # noqa: F401  (registers every table on the metadata)
from miles.config import load_settings
from miles.db import metadata
from miles.db.migrate import create_migration_engine, ensure_database_dir


def run_migrations() -> None:
    if context.is_offline_mode():
        raise CommandError("MILES migrations run online only (no --sql mode).")

    settings = context.config.attributes.get("settings") or load_settings()
    ensure_database_dir(settings)
    engine = create_migration_engine(settings)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=metadata,
                # SQLite can't alter most things in place; batch mode rebuilds.
                render_as_batch=True,
                # Alembic assumes SQLite can't roll back schema changes. The
                # migration engine makes sure it can, so a run is all or nothing.
                transactional_ddl=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()
