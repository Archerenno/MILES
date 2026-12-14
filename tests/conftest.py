"""Suite-wide test isolation.

Every test runs with no inherited ``MILES_*`` environment variables,
``MILES_DB_PATH`` pointing into the test's own ``tmp_path``, and the default
``.env`` lookup disabled. So no test, and no code under test that calls
``load_settings()`` itself, can read the real ``.env`` or touch the real
``private/`` folder, which holds personal data.
"""

import os
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine

from miles import config
from miles.config import Settings, load_settings
from miles.db import create_db_engine, migrate


@pytest.fixture(autouse=True)
def _isolate_miles(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for key in list(os.environ):
        if key.upper().startswith("MILES_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("MILES_DB_PATH", str(tmp_path / "miles.db"))
    monkeypatch.setenv("MILES_PRIVATE_DIR", str(tmp_path / "private"))
    monkeypatch.setattr(config, "default_env_file", lambda: None)


@pytest.fixture
def settings() -> Settings:
    """Isolated settings: ``db_path`` inside ``tmp_path``, default port."""
    return load_settings()


@pytest.fixture
def engine(settings: Settings) -> Iterator[Engine]:
    """Engine on the isolated database, disposed before ``tmp_path`` is cleaned up.

    Windows can't delete a database file that still has an open connection.
    """
    engine = create_db_engine(settings)
    yield engine
    engine.dispose()


@pytest.fixture
def migrations_copy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A temporary copy of the migrations folder, used by ``migrate_to_head``.

    Tests add revisions here, never to the real folder.
    """
    copy = tmp_path / "migrations"
    shutil.copytree(
        migrate.MIGRATIONS_DIR, copy, ignore=shutil.ignore_patterns("__pycache__")
    )
    monkeypatch.setattr(migrate, "MIGRATIONS_DIR", copy)
    return copy
