"""Tests for one pull of one calendar source (invented data only)."""

import logging
import sqlite3
import traceback
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import Engine, event, text
from sqlmodel import Session, select

from fake_calendar import FakeCalendarProvider
from miles.calendar.model import ProviderError, PulledCalendar, PulledEvent, Window
from miles.calendar.store import PullResult, pull_source
from miles.config import Settings
from miles.db import base
from miles.db.calendar import Calendar, CalendarEvent, CalendarSource
from miles.db.migrate import migrate_to_head

ZONE = ZoneInfo("Pacific/Auckland")
WINDOW = Window(date(2031, 3, 1), date(2031, 10, 1))
LATER_WINDOW = Window(date(2031, 3, 2), date(2031, 10, 2))
FIRST_NOW = datetime(2031, 4, 1, 8, 0, tzinfo=UTC)
SECOND_NOW = FIRST_NOW + timedelta(hours=1)
MARKER = "ZZ-MARKER-7f3a"


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    """The time MILES reads: set ``clock[0]`` to move it."""
    now = [FIRST_NOW]
    monkeypatch.setattr(base, "utc_now", lambda: now[0])
    return now


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    migrate_to_head(settings)
    return engine


def at(month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    """A 2031 time on the owner's wall clock."""
    return datetime(2031, month, day, hour, minute, tzinfo=ZONE)


def timed(
    key: str,
    starts: datetime | None = None,
    ends: datetime | None = None,
    **changes: Any,
) -> PulledEvent:
    starts = starts or at(4, 10, 9)
    values: dict[str, Any] = {
        "external_key": key,
        "title": f"Title {key}",
        "all_day": False,
        "starts_at": starts,
        "ends_at": ends if ends is not None else starts + timedelta(hours=1),
        "shows_as": "busy",
        "response": "none",
    }
    return PulledEvent(**(values | changes))


def whole_day(key: str, start: date, end: date) -> PulledEvent:
    return PulledEvent(
        external_key=key,
        title=f"Title {key}",
        all_day=True,
        start_date=start,
        end_date=end,
        shows_as="free",
        response="none",
    )


def cal(
    external_id: str,
    *events: PulledEvent,
    name: str | None = None,
    complete: bool = True,
) -> PulledCalendar:
    return PulledCalendar(
        external_id=external_id,
        name=name or f"Name {external_id}",
        complete=complete,
        events=events,
    )


def pull(
    engine: Engine,
    *answer: PulledCalendar,
    source: str = "google",
    window: Window = WINDOW,
) -> PullResult:
    fake = FakeCalendarProvider(source, [list(answer)])
    return pull_source(engine, fake, window, ZONE)


def fail(engine: Engine, window: Window = WINDOW) -> PullResult:
    error = ProviderError("needs_sign_in", "RefreshError")
    fake = FakeCalendarProvider(answers=[error])
    return pull_source(engine, fake, window, ZONE)


def events(engine: Engine) -> dict[str, CalendarEvent]:
    with Session(engine) as session:
        return {row.external_key: row for row in session.exec(select(CalendarEvent))}


def calendars(engine: Engine) -> dict[str, Calendar]:
    with Session(engine) as session:
        return {row.external_id: row for row in session.exec(select(Calendar))}


def status(engine: Engine, source: str = "google") -> CalendarSource:
    with Session(engine) as session:
        query = select(CalendarSource).where(CalendarSource.source == source)
        return session.exec(query).one()


def snapshot(engine: Engine) -> list[list[tuple[Any, ...]]]:
    """Every calendar and event row, whole."""
    with engine.connect() as connection:
        return [
            [
                tuple(row)
                for row in connection.execute(
                    text(f"SELECT * FROM {table} ORDER BY id")
                )
            ]
            for table in ("calendar", "calendar_event")
        ]


def test_a_first_pull_stores_every_field_and_reports_ok(db: Engine) -> None:
    full = timed(
        "full",
        series_key="series",
        ical_uid="uid",
        location="Room 1",
        description="Notes",
        shows_as="free",
        response="tentative",
    )
    day = whole_day("day", date(2031, 4, 2), date(2031, 4, 4))

    result = pull(db, cal("home", full, day))

    assert result == PullResult("ok")
    row = events(db)["full"]
    assert (row.series_key, row.ical_uid, row.title) == ("series", "uid", "Title full")
    assert (row.location, row.description) == ("Room 1", "Notes")
    assert (row.shows_as, row.response, row.all_day) == ("free", "tentative", False)
    assert (row.starts_at, row.ends_at) == (at(4, 10, 9), at(4, 10, 10))
    assert (row.start_date, row.end_date) == (None, None)
    stored_day = events(db)["day"]
    assert (stored_day.start_date, stored_day.end_date) == (
        date(2031, 4, 2),
        date(2031, 4, 4),
    )
    assert stored_day.starts_at is None
    home = calendars(db)["home"]
    assert (home.source, home.name, home.last_success_at) == (
        "google",
        "Name home",
        FIRST_NOW,
    )
    assert row.calendar_id == home.id
    source = status(db)
    assert source.last_attempt_at == source.last_success_at == FIRST_NOW
    assert source.last_outcome == "ok"
    assert (source.covered_start, source.covered_end) == (WINDOW.start, WINDOW.end)


@pytest.mark.parametrize(
    ("source", "workspace"), [("google", "work"), ("icloud", "personal")]
)
def test_the_workspace_comes_from_the_source(
    db: Engine, source: str, workspace: str
) -> None:
    pull(db, cal("home"), source=source)
    assert calendars(db)["home"].workspace == workspace
    assert status(db, source).last_outcome == "ok"


def test_a_second_pull_updates_in_place_adds_and_removes(
    db: Engine, clock: list[datetime]
) -> None:
    pull(db, cal("home", timed("kept"), timed("left")))
    before = events(db)["kept"]
    home_id = calendars(db)["home"].id
    clock[0] = SECOND_NOW

    changed = whole_day("kept", date(2031, 5, 1), date(2031, 5, 2))
    pull(db, cal("home", changed, timed("new"), name="Renamed"), window=LATER_WINDOW)

    rows = events(db)
    assert set(rows) == {"kept", "new"}
    assert rows["kept"].id == before.id
    assert rows["kept"].all_day
    assert (rows["kept"].starts_at, rows["kept"].ends_at) == (None, None)
    assert rows["kept"].start_date == date(2031, 5, 1)
    assert rows["kept"].created_at == FIRST_NOW
    assert rows["kept"].updated_at == SECOND_NOW
    home = calendars(db)["home"]
    assert (home.id, home.name, home.last_success_at) == (
        home_id,
        "Renamed",
        SECOND_NOW,
    )
    source = status(db)
    assert source.last_success_at == SECOND_NOW
    assert (source.covered_start, source.covered_end) == (
        LATER_WINDOW.start,
        LATER_WINDOW.end,
    )


def test_an_empty_answer_removes_only_events_that_overlap_the_window(
    db: Engine,
) -> None:
    inside = [
        timed("straddles-start", at(2, 28, 23), at(3, 1, 0, 1)),
        timed("no-length-at-start", at(3, 1), at(3, 1)),
        timed("last-minute", at(9, 30, 23, 59), at(10, 1, 1)),
        # Past UTC midnight, but still the day before the window locally.
        timed("early-first-day", at(3, 1, 1), at(3, 1, 2)),
        whole_day("day-first", date(2031, 3, 1), date(2031, 3, 2)),
        whole_day("day-straddles", date(2031, 2, 27), date(2031, 3, 2)),
        whole_day("day-last", date(2031, 9, 30), date(2031, 10, 1)),
    ]
    outside = [
        timed("ends-at-start", at(2, 28, 23), at(3, 1)),
        timed("long-before", at(1, 5, 9)),
        timed("starts-at-end", at(10, 1), at(10, 1, 1)),
        whole_day("day-before", date(2031, 2, 28), date(2031, 3, 1)),
        whole_day("day-after", date(2031, 10, 1), date(2031, 10, 2)),
    ]
    pull(db, cal("home", *inside, *outside))
    before = events(db)

    assert pull(db, cal("home")).outcome == "ok"

    after = events(db)
    assert set(after) == {item.external_key for item in outside}
    assert all(after[key] == before[key] for key in after)


def test_a_missing_calendar_is_deleted_with_all_its_events(db: Engine) -> None:
    old = timed("old", at(1, 5, 9))
    pull(db, cal("gone", old, timed("recent")), cal("stays", timed("other")))
    pull(db, cal("apple", timed("apple-event")), source="icloud")

    pull(db, cal("stays", timed("other")))

    assert set(calendars(db)) == {"stays", "apple"}
    assert set(events(db)) == {"other", "apple-event"}


@pytest.mark.parametrize(
    "category", ["needs_sign_in", "auth_failed", "unreachable", "rejected"]
)
def test_a_provider_error_changes_only_the_attempt_and_outcome(
    db: Engine, clock: list[datetime], category: str
) -> None:
    pull(db, cal("home", timed("kept")))
    rows = snapshot(db)
    clock[0] = SECOND_NOW
    fake = FakeCalendarProvider(answers=[ProviderError(category, "SomeError")])

    result = pull_source(db, fake, LATER_WINDOW, ZONE)

    assert result == PullResult(category, "SomeError")
    assert snapshot(db) == rows
    source = status(db)
    assert source.last_outcome == category
    assert source.last_attempt_at == SECOND_NOW
    assert source.last_success_at == FIRST_NOW
    assert (source.covered_start, source.covered_end) == (WINDOW.start, WINDOW.end)


def test_a_first_attempt_that_fails_creates_the_status_row(db: Engine) -> None:
    fail(db)
    source = status(db)
    assert source.last_outcome == "needs_sign_in"
    assert source.last_attempt_at == FIRST_NOW
    assert source.last_success_at is None
    assert (source.covered_start, source.covered_end) == (None, None)


def test_an_incomplete_calendar_is_untouched_and_the_pull_is_partial(
    db: Engine, clock: list[datetime]
) -> None:
    pull(db, cal("good", timed("a")), cal("bad", timed("b")))
    bad_before = calendars(db)["bad"]
    event_before = events(db)["b"]
    clock[0] = SECOND_NOW

    result = pull(
        db,
        cal("good", timed("c")),
        cal("bad", name="Renamed", complete=False),
        cal("never-read", complete=False),
        window=LATER_WINDOW,
    )

    assert result == PullResult("partial")
    assert set(calendars(db)) == {"good", "bad"}
    assert calendars(db)["bad"] == bad_before
    assert events(db)["b"] == event_before
    assert set(events(db)) == {"b", "c"}
    assert calendars(db)["good"].last_success_at == SECOND_NOW
    source = status(db)
    assert source.last_outcome == "partial"
    assert source.last_attempt_at == SECOND_NOW
    assert source.last_success_at == FIRST_NOW
    assert (source.covered_start, source.covered_end) == (WINDOW.start, WINDOW.end)


def test_the_same_uid_in_two_calendars_gives_two_rows(db: Engine) -> None:
    shared = timed("shared", ical_uid="uid-1")
    pull(db, cal("home", shared), cal("work", shared))
    with Session(db) as session:
        rows = list(session.exec(select(CalendarEvent)))
    assert [row.ical_uid for row in rows] == ["uid-1", "uid-1"]
    assert len({row.calendar_id for row in rows}) == 2


def test_no_transaction_is_open_while_the_provider_is_asked(
    db: Engine, settings: Settings
) -> None:
    pull(db, cal("home", timed("a")))

    class Probe(FakeCalendarProvider):
        def pull(self, window: Window) -> list[PulledCalendar]:
            assert db.pool.checkedout() == 0
            other = sqlite3.connect(settings.db_path, timeout=0)
            other.execute("BEGIN EXCLUSIVE")
            other.rollback()
            other.close()
            return super().pull(window)

    assert pull_source(db, Probe(), WINDOW, ZONE).outcome == "ok"


@pytest.fixture
def impatient(db: Engine) -> Engine:
    """The engine, waiting a moment rather than 5 seconds for a lock."""

    @event.listens_for(db, "connect")
    def set_timeout(connection: Any, record: Any) -> None:
        connection.execute("PRAGMA busy_timeout = 50")

    db.dispose()
    return db


@pytest.fixture
def locker(settings: Settings, db: Engine) -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(settings.db_path)
    yield connection
    connection.close()


def marked(key: str) -> PulledCalendar:
    event = timed(key, title=MARKER, location=MARKER, description=MARKER)
    return cal("home", event, name=MARKER)


@pytest.mark.parametrize("lock", ["BEGIN IMMEDIATE", "BEGIN EXCLUSIVE"])
def test_a_locked_database_gives_storage_failed_without_event_text(
    impatient: Engine,
    locker: sqlite3.Connection,
    caplog: pytest.LogCaptureFixture,
    lock: str,
) -> None:
    pull(impatient, marked("first"))
    rows = snapshot(impatient)
    source = status(impatient)
    caplog.set_level(logging.DEBUG)
    locker.execute(lock)

    result = pull(impatient, marked("second"))

    locker.rollback()
    assert result == PullResult("storage_failed", "OperationalError")
    assert snapshot(impatient) == rows
    assert status(impatient) == source
    assert "OperationalError" in caplog.text
    assert MARKER not in caplog.text


def test_a_failed_write_is_rolled_back_whole_and_recorded(
    db: Engine, clock: list[datetime], caplog: pytest.LogCaptureFixture
) -> None:
    pull(db, cal("home", timed("a")), cal("gone", timed("b")))
    rows = snapshot(db)
    clock[0] = SECOND_NOW
    with db.begin() as connection:
        connection.execute(
            text(
                "CREATE TRIGGER refuse BEFORE INSERT ON calendar_event"
                " WHEN new.external_key = 'refused'"
                " BEGIN SELECT RAISE(ABORT, 'refused'); END"
            )
        )
    caplog.set_level(logging.DEBUG)

    result = pull(
        db,
        cal("new", timed("c", title=MARKER)),
        cal("home", timed("refused", title=MARKER), name=MARKER),
        window=LATER_WINDOW,
    )

    assert result == PullResult("storage_failed", "IntegrityError")
    assert snapshot(db) == rows
    source = status(db)
    assert source.last_outcome == "storage_failed"
    assert source.last_attempt_at == SECOND_NOW
    assert source.last_success_at == FIRST_NOW
    assert (source.covered_start, source.covered_end) == (WINDOW.start, WINDOW.end)
    assert "IntegrityError" in caplog.text
    assert MARKER not in caplog.text
    assert all(record.exc_info is None for record in caplog.records)


def test_a_value_the_database_refuses_raises_nothing(db: Engine) -> None:
    naive = timed("naive", datetime(2031, 4, 1, 9), title=MARKER)
    try:
        result = pull(db, cal("home", naive))
    except Exception:
        pytest.fail(f"pull raised: {traceback.format_exc()}")
    assert result.outcome == "storage_failed"
    assert snapshot(db) == [[], []]
