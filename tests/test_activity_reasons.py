"""Tests for ``miles.activity.reasons`` (synthetic data only)."""

import logging
import sqlite3
import threading
import traceback
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from miles.activity.entries import LAPSE_CAUSES, REASONS, add_entry
from miles.activity.errors import AlreadyAnswered, EntryNotFound, InvalidEntry
from miles.activity.reasons import set_reason
from miles.config import Settings
from miles.db import base
from miles.db.activity import ActivityEntry
from miles.db.migrate import migrate_to_head

LOGGED = datetime(2030, 1, 10, 3, tzinfo=UTC)
ANSWERED = LOGGED + timedelta(minutes=5)
MARKER = "zq_marker"


@pytest.fixture(autouse=True)
def _database(settings: Settings) -> None:
    migrate_to_head(settings)


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[datetime]]:
    """The time is the list's one value. Entries are added at ``LOGGED``."""
    now = [LOGGED]
    monkeypatch.setattr(base, "utc_now", lambda: now[0])
    yield now


def _add(engine: Engine, kind: str = "section_opened", **values: Any) -> int:
    with Session(engine) as session:
        entry = add_entry(session, kind, **values)
        session.commit()
        assert entry.id is not None
        return entry.id


def _rows(engine: Engine) -> dict[int, dict[str, Any]]:
    with Session(engine) as session:
        return {row.id: row.model_dump() for row in session.exec(select(ActivityEntry))}


def _answer(engine: Engine, entry_id: int, **values: Any) -> None:
    with Session(engine) as session:
        set_reason(session, entry_id, **values)
        session.commit()


@pytest.mark.parametrize(
    ("sent", "stored"),
    [
        *[({"reason": reason}, (reason, None)) for reason in REASONS],
        ({"note": "Synthetic note"}, (None, "Synthetic note")),
        ({"reason": "no_time", "note": " Two\n"}, ("no_time", "Two")),
        ({"reason": "no_time", "note": " \n"}, ("no_time", None)),
        ({"note": f"  {'x' * 500}\n"}, (None, "x" * 500)),
    ],
)
def test_only_the_answer_and_updated_at_change(
    engine: Engine,
    clock: list[datetime],
    sent: dict[str, str],
    stored: tuple[str | None, str | None],
) -> None:
    _add(engine)
    entry = _add(
        engine,
        item=("section", "synthetic-item"),
        gear="synthetic gear",
        duration_seconds=90,
        subsystem_uid="synthetic-uid",
    )
    _add(engine, "lapse", day=date(2030, 1, 2), reason="tired")
    expected = _rows(engine)
    clock[0] = ANSWERED
    _answer(engine, entry, **sent)
    reason, note = stored
    expected[entry] |= {"reason": reason, "note": note, "updated_at": ANSWERED}
    assert _rows(engine) == expected
    assert expected[entry]["created_at"] == LOGGED


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"note": " \n"},
        {"reason": MARKER},
        {"reason": ""},
        *[{"reason": cause} for cause in LAPSE_CAUSES],
        {"reason": ["no_time"]},
        {"note": MARKER + "x" * 500},
        {"note": MARKER + "\x00"},
        {"note": MARKER + "\ud800"},
        {"note": 5},
        {"reason": MARKER, "note": "Synthetic note"},
        {"reason": "no_time", "note": MARKER + "\x00"},
    ],
)
def test_a_refused_value_runs_no_sql(engine: Engine, values: dict[str, Any]) -> None:
    entry = _add(engine)
    before = _rows(engine)
    with Session(engine) as session:
        with pytest.raises(InvalidEntry) as caught:
            set_reason(session, entry, **values)
        assert not session.in_transaction()
    assert MARKER not in "".join(traceback.format_exception(caught.value))
    assert _rows(engine) == before


def test_an_unknown_id(engine: Engine) -> None:
    entry = _add(engine)
    before = _rows(engine)
    with Session(engine) as session, pytest.raises(EntryNotFound):
        set_reason(session, entry + 1, reason="no_time")
    assert _rows(engine) == before


@pytest.mark.parametrize(
    "first",
    [
        {"reason": "no_time"},
        {"note": "First"},
        {"reason": "no_time", "note": "First"},
    ],
)
@pytest.mark.parametrize(
    "second",
    [
        {"reason": "no_time"},
        {"note": "First"},
        {"reason": "wrong_timing", "note": "Second"},
    ],
)
def test_an_answered_entry_keeps_its_answer(
    engine: Engine,
    clock: list[datetime],
    first: dict[str, str],
    second: dict[str, str],
) -> None:
    entry = _add(engine)
    _answer(engine, entry, **first)
    before = _rows(engine)
    clock[0] = ANSWERED
    with pytest.raises(AlreadyAnswered):
        _answer(engine, entry, **second)
    assert _rows(engine) == before


def test_the_caller_commits(engine: Engine) -> None:
    entry = _add(engine)
    before = _rows(engine)
    with Session(engine) as session:
        set_reason(session, entry, reason="no_time", note="Synthetic note")
        session.rollback()
    assert _rows(engine) == before


def test_a_copy_the_session_already_holds_is_refreshed(
    engine: Engine, clock: list[datetime]
) -> None:
    entry_id = _add(engine)
    with Session(engine) as session:
        loaded = session.get(ActivityEntry, entry_id)
        assert loaded is not None and loaded.reason is None
        clock[0] = ANSWERED
        answered = set_reason(session, entry_id, reason="no_time", note="Two")
        assert answered is loaded
        assert (loaded.reason, loaded.note) == ("no_time", "Two")
        assert loaded.updated_at == ANSWERED


def test_an_answer_stored_just_before_the_update_survives(
    engine: Engine, settings: Settings
) -> None:
    entry = _add(engine)
    raced = []

    def answer_first(_conn: Any, _cursor: Any, statement: str, *_: Any) -> None:
        if statement.startswith("UPDATE") and not raced:
            raced.append(statement)
            other = sqlite3.connect(settings.db_path)
            other.execute("UPDATE activity_entry SET note = 'First'")
            other.commit()
            other.close()

    event.listen(engine, "before_cursor_execute", answer_first)
    with pytest.raises(AlreadyAnswered):
        _answer(engine, entry, reason="no_time", note="Second")
    assert len(raced) == 1
    row = _rows(engine)[entry]
    assert (row["reason"], row["note"]) == (None, "First")


def test_only_one_of_several_racing_answers_is_stored(engine: Engine) -> None:
    entry = _add(engine)
    racers = 5  # As many as the pool keeps open.
    barrier = threading.Barrier(racers)
    outcomes: dict[int, str] = {}

    def race(number: int) -> None:
        try:
            with Session(engine) as session:
                barrier.wait(timeout=10)
                set_reason(session, entry, reason="no_time", note=f"Note {number}")
                session.commit()
            outcomes[number] = "stored"
        except Exception as error:
            outcomes[number] = type(error).__name__

    threads = [threading.Thread(target=race, args=(n,)) for n in range(racers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(outcomes.values()) == ["AlreadyAnswered"] * (racers - 1) + ["stored"]
    [winner] = [number for number, outcome in outcomes.items() if outcome == "stored"]
    row = _rows(engine)[entry]
    assert (row["reason"], row["note"]) == ("no_time", f"Note {winner}")


def test_a_failed_update_shows_no_note(
    engine: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    entry = _add(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TRIGGER refuse BEFORE UPDATE ON activity_entry "
                "BEGIN SELECT RAISE(ABORT, 'made-up refusal'); END"
            )
        )
    with pytest.raises(IntegrityError) as caught:
        _answer(engine, entry, note=MARKER)
    shown = "".join(traceback.format_exception(caught.value))
    assert "made-up refusal" in shown
    assert MARKER not in shown
    assert MARKER not in caplog.text
