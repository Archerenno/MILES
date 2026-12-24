"""``miles.systems.service`` without HTTP, on invented systems."""

import re
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from miles.config import Settings
from miles.db import base
from miles.db.systems import System
from miles.db.migrate import migrate_to_head
from miles.systems import service
from miles.systems.errors import SystemsError

WHEN = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)
LATER = datetime(2026, 1, 6, 9, 0, tzinfo=UTC)


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    migrate_to_head(settings)
    return engine


@pytest.fixture
def session(db: Engine) -> Iterator[Session]:
    with Session(db) as session:
        yield session


def _do[T](db: Engine, action: Callable[[Session], T]) -> T:
    with Session(db) as session:
        result = action(session)
        session.commit()
        return result


def test_the_service_commits_nothing_itself(db: Engine, session: Session) -> None:
    service.create_system(session, "Sample household")
    session.rollback()
    assert _do(db, service.list_systems) == []


def test_a_new_system_gets_a_uid_of_32_hex_characters(db: Engine) -> None:
    first = _do(db, lambda s: service.create_system(s, "Sample household"))
    second = _do(db, lambda s: service.create_system(s, "Sample household"))
    assert re.fullmatch(r"[0-9a-f]{32}", first.uid)
    assert first.uid != second.uid
    assert (first.version, first.is_active, first.parent_id) == (1, False, None)


def test_a_stale_session_cannot_overwrite_a_newer_change(
    db: Engine, session: Session
) -> None:
    made = _do(db, lambda s: service.create_system(s, "Sample household"))
    # This session holds the row as it was.
    assert service.get_system(session, made.id).version == 1
    _do(db, lambda s: service.update_system(s, made.id, 1, "First change", ""))
    with pytest.raises(SystemsError) as caught:
        service.update_system(session, made.id, 1, "Second change", "")
    assert (caught.value.status, caught.value.code) == (409, "stale_write")
    session.rollback()
    stored = _do(db, lambda s: service.get_system(s, made.id))
    assert (stored.name, stored.version) == ("First change", 2)


def test_a_row_the_session_already_holds_is_read_again(
    db: Engine, session: Session
) -> None:
    made = _do(db, lambda s: service.create_system(s, "Sample household"))
    held = session.get(System, made.id)
    _do(db, lambda s: service.update_system(s, made.id, 1, "Changed", ""))
    assert service.get_system(session, made.id).version == 2
    assert held is not None


def test_every_change_is_one_update_on_the_expected_version(db: Engine) -> None:
    made = _do(db, lambda s: service.create_system(s, "Sample household"))
    with db.begin() as connection:
        # Fails a change that isn't exactly one step on.
        connection.execute(
            text(
                "CREATE TRIGGER one_step BEFORE UPDATE ON system "
                "WHEN NEW.version != OLD.version + 1 "
                "BEGIN SELECT RAISE(ABORT, 'not one step'); END"
            )
        )
    _do(db, lambda s: service.update_system(s, made.id, 1, "Renamed", ""))
    _do(db, lambda s: service.archive_system(s, made.id, 2))
    _do(db, lambda s: service.unarchive_system(s, made.id, 3))
    assert _do(db, lambda s: service.get_system(s, made.id)).version == 4


def test_times_come_from_the_shared_clock(
    db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: WHEN)
    made = _do(db, lambda s: service.create_system(s, "Sample household"))
    monkeypatch.setattr(base, "utc_now", lambda: LATER)
    archived = _do(db, lambda s: service.archive_system(s, made.id, 1))
    assert (made.created_at, made.updated_at) == (WHEN, WHEN)
    assert (archived.archived_at, archived.updated_at) == (LATER, LATER)
    assert archived.created_at == WHEN


def test_no_row_is_ever_deleted_and_the_pointer_row_is_reused(db: Engine) -> None:
    with db.begin() as connection:
        for table in ("system", "active_system"):
            connection.execute(
                text(
                    f"CREATE TRIGGER keep_{table} BEFORE DELETE ON {table} "
                    "BEGIN SELECT RAISE(ABORT, 'deleted'); END"
                )
            )
    one = _do(db, lambda s: service.create_system(s, "Sample one"))
    two = _do(db, lambda s: service.create_system(s, "Sample two"))
    for target in (one.id, two.id, None, one.id, None):
        _do(db, lambda s, t=target: service.set_active_system(s, t))
    _do(db, lambda s: service.archive_system(s, one.id, 1))
    with db.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM system")) == 2
        pointers = connection.execute(text("SELECT id, system_id FROM active_system"))
        assert [tuple(row) for row in pointers] == [(1, None)]


def test_clearing_an_unset_pointer_creates_no_row(db: Engine) -> None:
    assert _do(db, lambda s: service.set_active_system(s, None)) is None
    with db.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM active_system")) == 0


@pytest.mark.parametrize(
    "action",
    [
        lambda s, i: service.create_system(s, "Child", parent_id=i),
        lambda s, i: service.set_active_system(s, i),
    ],
    ids=["sub-system", "active"],
)
def test_a_check_on_another_row_holds_the_write_lock(
    db: Engine, action: Callable[[Session, int], Any]
) -> None:
    other = _do(db, lambda s: service.create_system(s, "Sample other"))
    _do(db, lambda s: service.archive_system(s, other.id, 1))
    with Session(db) as holder:
        # Refused from what it read, so a lock held now was taken before the read.
        with pytest.raises(SystemsError):
            action(holder, other.id)
        with db.connect() as connection:
            connection.exec_driver_sql("PRAGMA busy_timeout = 0")
            with pytest.raises(OperationalError, match="database is locked"):
                connection.exec_driver_sql("BEGIN IMMEDIATE")


@pytest.mark.parametrize("bad", ["a\0b", "a\ud800b"], ids=["nul", "surrogate"])
def test_text_that_cannot_be_stored_is_refused(db: Engine, bad: str) -> None:
    for name, description in ((bad, ""), ("ok", bad)):
        with Session(db) as session, pytest.raises(SystemsError) as caught:
            service.create_system(session, name, description)
        assert caught.value.code == "validation_failed"
