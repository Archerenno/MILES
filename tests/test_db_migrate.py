"""Tests for the migration runner (temp directories and synthetic data only)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, text

from miles.config import Settings, load_settings
from miles.db import create_db_engine, migrate
from miles.db.migrate import (
    DatabaseSetupError,
    alembic_config,
    create_migration_engine,
    current_revision,
    migrate_to_head,
)


@pytest.fixture
def nested_settings(tmp_path: Path) -> Settings:
    """Settings whose database folder doesn't exist yet."""
    return Settings(db_path=tmp_path / "nested" / "deeper" / "miles.db")


@pytest.fixture
def nested_engine(nested_settings: Settings) -> Iterator[Engine]:
    engine = create_db_engine(nested_settings)
    yield engine
    engine.dispose()


def _head(settings: Settings) -> str:
    head = ScriptDirectory.from_config(alembic_config(settings)).get_current_head()
    assert head is not None
    return head


def _tables(engine: Engine) -> list[str]:
    with engine.connect() as connection:
        query = text("SELECT name FROM sqlite_master WHERE type = 'table'")
        return list(connection.scalars(query))


def test_creates_directory_and_database_at_head(
    nested_settings: Settings, nested_engine: Engine
) -> None:
    assert not nested_settings.db_path.parent.parent.exists()
    migrate_to_head(nested_settings)
    assert nested_settings.db_path.is_file()
    assert current_revision(nested_engine) == _head(nested_settings)


def test_second_call_changes_nothing(
    nested_settings: Settings, nested_engine: Engine
) -> None:
    migrate_to_head(nested_settings)
    revision, tables = current_revision(nested_engine), _tables(nested_engine)
    assert tables == ["alembic_version"]
    migrate_to_head(nested_settings)
    assert current_revision(nested_engine) == revision
    assert _tables(nested_engine) == tables


def test_database_is_created_where_miles_db_path_points(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    elsewhere = tmp_path / "elsewhere" / "other.db"
    monkeypatch.setenv("MILES_DB_PATH", str(elsewhere))
    migrate_to_head(load_settings())
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == [elsewhere]


def test_current_revision_is_none_when_never_migrated(
    settings: Settings, engine: Engine
) -> None:
    settings.db_path.touch()
    assert current_revision(engine) is None
    # An empty file counts as a new database.
    migrate_to_head(settings)
    assert current_revision(engine) == _head(settings)


def test_no_connection_is_left_open(settings: Settings) -> None:
    migrate_to_head(settings)
    # Windows refuses to delete a file that is still open.
    settings.db_path.unlink()
    assert not settings.db_path.exists()


def _assert_setup_error(settings: Settings) -> DatabaseSetupError:
    with pytest.raises(DatabaseSetupError) as caught:
        migrate_to_head(settings)
    assert str(settings.db_path) in str(caught.value)
    assert "MILES_DB_PATH" in str(caught.value)
    return caught.value


def test_parent_path_is_a_file(tmp_path: Path) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("synthetic", encoding="utf-8")
    error = _assert_setup_error(Settings(db_path=blocker / "miles.db"))
    assert isinstance(error.__cause__, OSError)


def test_db_path_is_a_directory(tmp_path: Path) -> None:
    folder = tmp_path / "folder"
    folder.mkdir()
    _assert_setup_error(Settings(db_path=folder))
    assert list(folder.iterdir()) == []


def test_db_path_is_not_a_sqlite_database(settings: Settings) -> None:
    content = b"synthetic text, not a database\n" * 50
    settings.db_path.write_bytes(content)
    error = _assert_setup_error(settings)
    assert error.__cause__ is not None
    assert settings.db_path.read_bytes() == content


def test_database_stamped_with_an_unknown_revision(
    settings: Settings, engine: Engine
) -> None:
    migrate_to_head(settings)
    with engine.begin() as connection:
        connection.execute(text("UPDATE alembic_version SET version_num = 'made_up'"))
    error = _assert_setup_error(settings)
    assert "made_up" in str(error)
    assert error.__cause__ is not None
    assert current_revision(engine) == "made_up"


def test_foreign_keys_are_off_only_for_migrations(
    settings: Settings, engine: Engine
) -> None:
    migration_engine = create_migration_engine(settings)
    try:
        with migration_engine.connect() as connection:
            assert connection.scalar(text("PRAGMA foreign_keys")) == 0
    finally:
        migration_engine.dispose()
    with engine.connect() as connection:
        assert connection.scalar(text("PRAGMA foreign_keys")) == 1


def test_config_escapes_percent_in_the_migrations_path(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    folder = tmp_path / "100%(x)s" / "migrations"
    monkeypatch.setattr(migrate, "MIGRATIONS_DIR", folder)
    config = alembic_config(settings)
    assert config.get_main_option("script_location") == str(folder)
