"""Tests for the never-raising recorder (synthetic data only)."""

import logging
import sqlite3
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlmodel import Session, select

from miles.activity import recorder
from miles.activity.entries import add_entry
from miles.activity.recorder import record
from miles.config import Settings
from miles.db import create_db_engine
from miles.db.activity import ActivityEntry
from miles.db.migrate import migrate_to_head

AHEAD = timezone(timedelta(hours=13))
MIDNIGHT = datetime(2030, 1, 1, 11, tzinfo=UTC)  # 2 January in AHEAD.
# Put in the values that can hold text, so a leak is easy to see.
MARKER = "zq_marker"

WRITER = ("BEGIN IMMEDIATE",)
EXCLUSIVE = ("BEGIN EXCLUSIVE",)
READER = ("BEGIN", "SELECT * FROM activity_entry")


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


def _rows(engine: Engine) -> list[ActivityEntry]:
    with Session(engine) as session:
        return list(session.exec(select(ActivityEntry)))


@contextmanager
def _held(
    engine: Engine, statements: tuple[str, ...], release_after: float | None = None
) -> Iterator[None]:
    """Hold a lock from a separate connection, until the end or for a time."""
    assert engine.url.database is not None
    holder = sqlite3.connect(
        engine.url.database, isolation_level=None, check_same_thread=False
    )
    timer = None
    try:
        for statement in statements:
            holder.execute(statement).fetchall()
        if release_after is not None:
            timer = threading.Timer(release_after, holder.rollback)
            timer.start()
        yield
    finally:
        if timer is not None:
            timer.join()
        holder.close()


def _assert_takes_under(limit: float, attempt: Callable[[], float]) -> None:
    """A busy machine only adds time, so one quick attempt in three is enough."""
    times: list[float] = []
    while len(times) < 3 and (not times or min(times) >= limit):
        times.append(attempt())
    assert min(times) < limit, times


def _pooled(engine: Engine) -> tuple[Any, int, bool]:
    """The pool's connection, its lock wait, and whether a transaction is open."""
    with engine.connect() as connection:
        driver: Any = connection.connection.driver_connection
        [wait] = driver.execute("PRAGMA busy_timeout").fetchone()
        return driver, wait, driver.in_transaction


def test_a_full_entry_is_stored(db: Engine) -> None:
    entry_id = record(
        db,
        "section_opened",
        occurred_at=MIDNIGHT,
        item=("section", "home"),
        gear="synthetic gear",
        reason="no_time",
        note="Synthetic note",
        duration_seconds=90,
        subsystem_uid="synthetic-uid",
        zone=AHEAD,
    )
    [row] = _rows(db)
    assert row.model_dump(exclude={"created_at", "updated_at"}) == {
        "id": entry_id,
        "day": date(2030, 1, 2),
        "occurred_at": MIDNIGHT,
        "kind": "section_opened",
        "item_type": "section",
        "item_id": "home",
        "gear": "synthetic gear",
        "reason": "no_time",
        "note": "Synthetic note",
        "duration_seconds": 90,
        "subsystem_uid": "synthetic-uid",
    }


def test_a_minimal_entry_stores_nulls(
    db: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="miles")
    entry_id = record(db, "section_opened")
    [row] = _rows(db)
    assert entry_id is not None
    assert row.id == entry_id
    optional = {
        "item_type",
        "item_id",
        "gear",
        "reason",
        "note",
        "duration_seconds",
        "subsystem_uid",
    }
    assert set(row.model_dump(include=optional).values()) == {None}
    assert caplog.records == []


@pytest.mark.parametrize(
    "values",
    [
        {"kind": "unknown"},
        {"kind": 5},
        {"kind": None},
        {"kind": ["lapse"]},
        {"occurred_at": datetime(2030, 1, 2)},
        {"item": ("Section", "home")},
        {"gear": ""},
        {"reason": "tired"},
        {"note": "n" * 501},
        {"duration_seconds": 1.5},
        {"subsystem_uid": 5},
        {"zone": "not a zone"},
    ],
)
def test_a_bad_value_stores_nothing(db: Engine, values: dict[str, Any]) -> None:
    assert record(db, **({"kind": "section_opened"} | values)) is None
    assert _rows(db) == []


@pytest.mark.parametrize(
    "damage",
    [
        "DROP TABLE activity_entry",
        "ALTER TABLE activity_entry DROP COLUMN gear",
    ],
)
def test_a_broken_table_stores_nothing(db: Engine, damage: str) -> None:
    with db.begin() as connection:
        connection.execute(text(damage))
    assert record(db, "section_opened") is None
    with db.connect() as connection:
        tables = connection.scalars(text("SELECT name FROM sqlite_master")).all()
        if "activity_entry" in tables:
            count = connection.scalar(text("SELECT count(*) FROM activity_entry"))
            assert count == 0


def test_a_database_that_cannot_be_opened_stores_nothing(
    settings: Settings, tmp_path: Path
) -> None:
    path = tmp_path / "missing" / "miles.db"
    engine = create_db_engine(settings.model_copy(update={"db_path": path}))
    assert record(engine, "section_opened") is None
    assert not path.parent.exists()


@pytest.mark.parametrize(("lock", "limit"), [(WRITER, 1.5), (EXCLUSIVE, 2.5)])
def test_a_held_lock_delays_the_call_only_briefly(
    db: Engine, lock: tuple[str, ...], limit: float
) -> None:
    def attempt() -> float:
        start = time.monotonic()
        assert record(db, "section_opened") is None
        return time.monotonic() - start

    with _held(db, lock):
        _assert_takes_under(limit, attempt)
    assert _rows(db) == []


def test_a_failed_commit_gives_up_the_write_lock(db: Engine) -> None:
    with _held(db, READER):
        assert record(db, "section_opened") is None
        # The reader is still open. With no wait, this fails if the recorder's
        # connection went back to the pool still holding the write lock.
        assert db.url.database is not None
        other = sqlite3.connect(db.url.database, timeout=0, isolation_level=None)
        try:
            other.execute("BEGIN IMMEDIATE")
        finally:
            other.close()
    assert _rows(db) == []


def test_the_insert_and_the_commit_share_one_wait(
    db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(recorder, "LOCK_WAIT_MS", 1000)

    def attempt() -> float:
        with _held(db, READER), _held(db, WRITER, release_after=0.7):
            start = time.monotonic()
            assert record(db, "section_opened") is None
            return time.monotonic() - start

    # A wait spent twice takes about 1.7 s.
    _assert_takes_under(1.4, attempt)


@pytest.mark.parametrize("original", [None, 1234])
@pytest.mark.parametrize("lock", [None, WRITER, READER])
def test_the_connection_gets_its_own_wait_back(
    db: Engine, original: int | None, lock: tuple[str, ...] | None
) -> None:
    if original is not None:
        with db.connect() as connection:
            driver: Any = connection.connection.driver_connection
            driver.execute(f"PRAGMA busy_timeout = {original}")
    before = _pooled(db)
    if lock is None:
        assert record(db, "section_opened") is not None
    else:
        with _held(db, lock):
            assert record(db, "section_opened") is None
    assert _pooled(db) == before
    assert before[1] == (original or 5000)
    assert before[2] is False


@pytest.mark.parametrize("fails_first", [False, True])
def test_a_later_session_still_waits_the_normal_time(
    db: Engine, fails_first: bool
) -> None:
    if fails_first:
        with _held(db, WRITER):
            assert record(db, "section_opened") is None
    else:
        assert record(db, "section_opened") is not None
    with _held(db, WRITER, release_after=0.75), Session(db) as session:
        add_entry(session, "section_opened", gear="later")
        session.commit()
    assert _rows(db)[-1].gear == "later"


def test_a_failed_clean_up_keeps_the_id_and_drops_the_connection(
    db: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    def refuse_restore(
        action: int, name: str | None, value: str | None, *_: Any
    ) -> int:
        restoring = (action, name, value) == (
            sqlite3.SQLITE_PRAGMA,
            "busy_timeout",
            "5000",
        )
        return sqlite3.SQLITE_DENY if restoring else sqlite3.SQLITE_OK

    with db.connect() as connection:
        before: Any = connection.connection.driver_connection
        before.set_authorizer(refuse_restore)
    entry_id = record(db, "section_opened")
    assert entry_id is not None
    after, wait, _ = _pooled(db)
    assert after is not before
    assert wait == 5000
    assert [row.id for row in _rows(db)] == [entry_id]
    assert caplog.records == []


@pytest.mark.parametrize(
    ("values", "broken", "name"),
    [
        ({"kind": MARKER}, False, "InvalidEntry"),
        ({"gear": f"{MARKER}\x00"}, False, "InvalidEntry"),
        ({}, True, "OperationalError"),
    ],
)
def test_a_failure_logs_one_fixed_line(
    db: Engine,
    caplog: pytest.LogCaptureFixture,
    values: dict[str, Any],
    broken: bool,
    name: str,
) -> None:
    if broken:
        with db.begin() as connection:
            connection.execute(text("DROP TABLE activity_entry"))
    caplog.set_level(logging.DEBUG, logger="miles")
    arguments: dict[str, Any] = {
        "kind": "section_opened",
        "item": ("section", MARKER),
        "gear": MARKER,
        "note": MARKER,
    }
    assert record(db, **(arguments | values)) is None
    [line] = caplog.records
    assert line.name == "miles.activity.recorder"
    assert line.levelno == logging.WARNING
    assert (
        logging.Formatter().format(line) == f"An activity entry was not stored: {name}"
    )
    assert line.exc_info is None


def test_the_line_reaches_stderr_with_no_logging_set_up(tmp_path: Path) -> None:
    code = """
import sys

from sqlalchemy import URL, create_engine

from miles.activity.recorder import record

engine = create_engine(URL.create("sqlite", database=sys.argv[1]))
marker = sys.argv[2]
record(engine, marker, note=marker)
record(engine, "section_opened", item=("section", marker), gear=marker, note=marker)
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path / "empty.db"), MARKER],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert result.stdout == ""
    assert result.stderr.splitlines() == [
        "An activity entry was not stored: InvalidEntry",
        "An activity entry was not stored: OperationalError",
    ]


def test_the_callers_open_session_is_left_alone(db: Engine) -> None:
    with Session(db) as session:
        add_entry(session, "section_opened", gear="caller")
        session.flush()
        assert record(db, "section_opened", gear="recorder") is None
        session.commit()
    assert [row.gear for row in _rows(db)] == ["caller"]


@pytest.mark.parametrize("stop", [KeyboardInterrupt, SystemExit])
def test_a_request_to_stop_still_passes(
    db: Engine, monkeypatch: pytest.MonkeyPatch, stop: type[BaseException]
) -> None:
    def interrupted(session: Session, kind: str, **values: Any) -> None:
        add_entry(session, kind, **values)
        session.flush()
        raise stop

    before = _pooled(db)
    monkeypatch.setattr(recorder, "add_entry", interrupted)
    with pytest.raises(stop):
        record(db, "section_opened")
    assert _pooled(db) == before
    assert _rows(db) == []
