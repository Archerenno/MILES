"""Tests for the migration runner (temp directories and synthetic data only)."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import OperationalError

from conftest import head_revision, table_names, write_revision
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


def test_creates_directory_and_database_at_head(
    nested_settings: Settings, nested_engine: Engine
) -> None:
    assert not nested_settings.db_path.parent.parent.exists()
    migrate_to_head(nested_settings)
    assert nested_settings.db_path.is_file()
    assert current_revision(nested_engine) == head_revision(nested_settings)


def test_second_call_changes_nothing(
    nested_settings: Settings, nested_engine: Engine
) -> None:
    migrate_to_head(nested_settings)
    revision = current_revision(nested_engine)
    tables = sorted(table_names(nested_engine))
    assert tables == [
        "active_system",
        "activity_entry",
        "ai_call",
        "alembic_version",
        "calendar",
        "calendar_event",
        "calendar_source",
        "checklist_item",
        "checklist_occurrence",
        "checklist_occurrence_task",
        "checklist_section",
        "checklist_series",
        "checklist_template",
        "conversation",
        "day_off",
        "garmin_pull_state",
        "garmin_run",
        "garmin_run_correction",
        "ledger_entry",
        "message",
        "presession_item",
        "question",
        "sqlite_sequence",
        "system",
        "system_change",
        "system_primitive",
        "tag",
        "task",
        "task_list",
        "task_occurrence",
        "task_tag",
        "work_pause",
        "work_run",
    ]
    migrate_to_head(nested_settings)
    assert current_revision(nested_engine) == revision
    assert sorted(table_names(nested_engine)) == tables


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
    assert current_revision(engine) == head_revision(settings)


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


CREATE_PARENT_AND_CHILD = """
    op.create_table(
        "test_parent",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("label", sa.String),
    )
    op.create_table(
        "test_child",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "parent_id",
            sa.Integer,
            sa.ForeignKey("test_parent.id", ondelete="CASCADE"),
        ),
    )
    op.execute("INSERT INTO test_parent (id, label) VALUES (1, 'a'), (2, NULL)")
    op.execute("INSERT INTO test_child (id, parent_id) VALUES (10, 1), (20, 2)")
"""


@pytest.fixture
def populated_migrations(settings: Settings, migrations_copy: Path) -> Path:
    """Migrations copy, with the database at a revision that has linked rows."""
    write_revision(
        migrations_copy, "populated", head_revision(settings), CREATE_PARENT_AND_CHILD
    )
    migrate_to_head(settings)
    return migrations_copy


def _snapshot(engine: Engine) -> list[str]:
    """The whole database as SQL: schema, rows and revision stamp."""
    with engine.connect() as connection:
        driver_connection = connection.connection.driver_connection
        assert driver_connection is not None
        return list(driver_connection.iterdump())


@pytest.mark.parametrize(
    ("failing", "corrected"),
    [
        pytest.param(
            """
            op.add_column("test_parent", sa.Column("second", sa.String))
            op.execute("INSERT INTO test_missing VALUES (1)")
            """,
            """
            op.add_column("test_parent", sa.Column("second", sa.String))
            """,
            id="later step fails",
        ),
        pytest.param(
            """
            with op.batch_alter_table("test_parent") as batch:
                batch.add_column(sa.Column("second", sa.String))
                batch.alter_column("label", nullable=False)
            """,
            """
            op.execute("UPDATE test_parent SET label = 'b' WHERE label IS NULL")
            with op.batch_alter_table("test_parent") as batch:
                batch.add_column(sa.Column("second", sa.String))
                batch.alter_column("label", nullable=False)
            """,
            id="table rebuild fails",
        ),
    ],
)
def test_failed_run_changes_nothing_and_can_be_retried(
    settings: Settings,
    engine: Engine,
    populated_migrations: Path,
    failing: str,
    corrected: str,
) -> None:
    before = _snapshot(engine)
    # The run has two pending revisions. The first works, and is undone too.
    add_first = 'op.add_column("test_parent", sa.Column("first", sa.String))'
    write_revision(populated_migrations, "works", "populated", add_first)
    write_revision(populated_migrations, "fails", "works", failing)

    _assert_setup_error(settings)
    assert _snapshot(engine) == before
    assert current_revision(engine) == "populated"

    write_revision(populated_migrations, "fails", "works", corrected)
    migrate_to_head(settings)
    assert current_revision(engine) == "fails"
    columns = {column["name"] for column in inspect(engine).get_columns("test_parent")}
    assert columns == {"id", "label", "first", "second"}


def test_rebuilding_a_parent_table_keeps_its_child_rows(
    settings: Settings, engine: Engine, populated_migrations: Path
) -> None:
    rebuild = """
        with op.batch_alter_table("test_parent", recreate="always") as batch:
            batch.add_column(sa.Column("extra", sa.String))
    """
    write_revision(populated_migrations, "rebuilt", "populated", rebuild)
    migrate_to_head(settings)
    assert current_revision(engine) == "rebuilt"
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT id, parent_id FROM test_child"))
        assert sorted(map(tuple, rows)) == [(10, 1), (20, 2)]
        assert connection.execute(text("PRAGMA foreign_key_check")).all() == []


def test_errors_do_not_show_statement_parameters(
    settings: Settings, populated_migrations: Path
) -> None:
    insert = """
        op.get_bind().execute(
            sa.text("INSERT INTO test_parent (id, label) VALUES (1, :label)"),
            {"label": "synthetic-secret"},
        )
    """
    write_revision(populated_migrations, "leaky", "populated", insert)
    error = _assert_setup_error(settings)
    assert "UNIQUE constraint failed" in str(error)
    assert "synthetic-secret" not in str(error)
    assert "synthetic-secret" not in str(error.__cause__)


def test_another_database_error_shows_only_sqlite_own_message(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object) -> None:
        cause = sqlite3.OperationalError("made-up reason")
        raise OperationalError("SELECT made_up", {}, cause)

    monkeypatch.setattr(migrate.command, "upgrade", fail)
    assert str(_assert_setup_error(settings)) == (
        f"Could not set up the MILES database at {settings.db_path}: "
        "made-up reason. Check MILES_DB_PATH."
    )
