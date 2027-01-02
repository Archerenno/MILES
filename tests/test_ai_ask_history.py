"""Tests for the ask channel's activity history (synthetic data only)."""

import logging
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, event, text

from miles.activity import recorder
from miles.ai.ask import (
    AnswerRefused,
    Choice,
    InvalidAnswer,
    InvalidQuestion,
    answer_question,
    pending_questions,
    questions_since,
    raise_question,
    read_question,
)
from miles.config import Settings
from miles.db import base, create_db_engine
from miles.db.migrate import migrate_to_head

START = datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC)
HOUR = timedelta(hours=1)
CHOICES = (Choice("zebra_value", "Zebra label"), Choice("none", "none"))
ASKED = "source=synthetic_plan kind=choice"


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(base, "utc_now", clock)
    return clock


@pytest.fixture
def db(settings: Settings, engine: Engine, clock: Clock) -> Engine:
    migrate_to_head(settings)
    return engine


def _ask(engine: Engine, **overrides: Any) -> int:
    values: dict[str, Any] = {
        "source": "synthetic_plan",
        "prompt": "Zebra prompt?",
        "choices": CHOICES,
    }
    question = raise_question(engine, **(values | overrides))
    assert question.id is not None
    return question.id


def _ask_timed(engine: Engine, **overrides: Any) -> int:
    return _ask(engine, **({"timeout": HOUR, "default": "none"} | overrides))


def _entries(engine: Engine) -> list[tuple[str, str, str, str, str]]:
    query = text(
        "SELECT kind, item_type, item_id, note, occurred_at FROM activity_entry"
        " ORDER BY id"
    )
    with engine.connect() as connection:
        return [tuple(row) for row in connection.execute(query)]


def _entry(
    kind: str, question_id: int, note: str, at: datetime
) -> tuple[str, str, str, str, str]:
    stored = at.replace(tzinfo=None).isoformat(sep=" ", timespec="microseconds")
    return (kind, "question", str(question_id), note, stored)


@pytest.mark.parametrize(
    ("choices", "kind"), [(CHOICES, "choice"), (None, "free_text")]
)
def test_a_raised_question_is_recorded(db: Engine, choices: Any, kind: str) -> None:
    question_id = _ask(db, choices=choices)
    note = f"source=synthetic_plan kind={kind}"
    assert _entries(db) == [_entry("question_asked", question_id, note, START)]


def test_a_refused_question_records_nothing(db: Engine) -> None:
    with pytest.raises(InvalidQuestion):
        _ask(db, prompt=" ")
    assert _entries(db) == []


@pytest.mark.parametrize(
    ("choices", "typed", "options", "note"),
    [
        (CHOICES, "1", {}, "kind=choice via=text answer=choice"),
        (CHOICES, "2", {"via": "voice"}, "kind=choice via=voice answer=choice"),
        (CHOICES, "Zebra words", {"other": True}, "kind=choice via=text answer=other"),
        (
            CHOICES,
            "zebra LABEL",
            {"other": True, "via": "text"},
            "kind=choice via=text answer=choice",
        ),
        (None, "Zebra words", {}, "kind=free_text via=text answer=free_text"),
        (
            None,
            "none",
            {"via": "voice", "other": True},
            "kind=free_text via=voice answer=free_text",
        ),
    ],
)
def test_an_answer_is_recorded(
    db: Engine,
    clock: Clock,
    choices: Any,
    typed: str,
    options: dict[str, Any],
    note: str,
) -> None:
    question_id = _ask(db, choices=choices)
    clock.now = START + timedelta(minutes=5)
    answer_question(db, question_id, typed, **options)
    assert _entries(db)[1:] == [
        _entry(
            "question_answered",
            question_id,
            f"source=synthetic_plan {note}",
            clock.now,
        )
    ]


@pytest.mark.parametrize(
    ("typed", "options", "error"),
    [
        ("zebra", {}, AnswerRefused),
        ("3", {}, AnswerRefused),
        (" ", {"other": True}, InvalidAnswer),
    ],
)
def test_a_refused_answer_records_nothing(
    db: Engine, typed: str, options: dict[str, Any], error: type[Exception]
) -> None:
    question_id = _ask(db)
    with pytest.raises(error):
        answer_question(db, question_id, typed, **options)
    assert [entry[0] for entry in _entries(db)] == ["question_asked"]


def test_a_repeated_answer_records_nothing(db: Engine) -> None:
    question_id = _ask(db)
    answer_question(db, question_id, "1")
    before = _entries(db)
    with pytest.raises(AnswerRefused):
        answer_question(db, question_id, "2", via="voice")
    assert _entries(db) == before


def test_an_answer_that_loses_the_race_records_nothing(
    settings: Settings, db: Engine
) -> None:
    question_id = _ask(db)
    other = create_db_engine(settings)
    raced = []

    def answer_first(*args: Any) -> None:
        statement = args[2]
        if statement.startswith("UPDATE question") and "answer_text" in statement:
            if not raced:
                raced.append(True)
                answer_question(other, question_id, "2", via="voice")

    event.listen(db, "before_cursor_execute", answer_first)
    try:
        with pytest.raises(AnswerRefused):
            answer_question(db, question_id, "1")
    finally:
        event.remove(db, "before_cursor_execute", answer_first)
        other.dispose()
    assert raced
    assert [entry[3] for entry in _entries(db)] == [
        ASKED,
        f"{ASKED} via=voice answer=choice",
    ]


@pytest.mark.parametrize("via", ["Voice", "", "chat", None, ["text"]])
def test_an_unknown_via_is_refused_before_anything_is_stored(
    db: Engine, clock: Clock, via: Any
) -> None:
    overdue = _ask_timed(db)
    question_id = _ask(db)
    clock.now = START + 2 * HOUR
    query = text("SELECT id, status FROM question ORDER BY id")
    before = _entries(db)
    with pytest.raises(ValueError) as caught:
        answer_question(db, question_id, "1", via=via)
    assert str(caught.value) == "via must be text or voice"
    assert _entries(db) == before
    with db.connect() as connection:
        rows = [tuple(row) for row in connection.execute(query)]
    assert rows == [(overdue, "pending"), (question_id, "pending")]


def test_a_timeout_is_recorded_once_and_dated_when_it_expired(
    db: Engine, clock: Clock
) -> None:
    question_id = _ask_timed(db)
    clock.now = START + HOUR - timedelta(microseconds=1)
    read_question(db, question_id)
    assert len(_entries(db)) == 1
    clock.now = START + 3 * HOUR
    read_question(db, question_id)
    read_question(db, question_id)
    pending_questions(db)
    assert _entries(db)[1:] == [
        _entry(
            "question_timed_out",
            question_id,
            f"{ASKED} answer=default",
            START + HOUR,
        )
    ]


@pytest.mark.parametrize(
    "look",
    [
        pending_questions,
        lambda db: questions_since(db, START),
        lambda db: read_question(db, 1),
        lambda db: pytest.raises(AnswerRefused, answer_question, db, 1, "1"),
    ],
)
def test_every_operation_records_each_timeout(
    db: Engine, clock: Clock, look: Any
) -> None:
    first = _ask_timed(db)
    second = _ask_timed(db, choices=None, default="Zebra default", timeout=HOUR / 2)
    _ask(db)
    clock.now = START + 2 * HOUR
    look(db)
    assert _entries(db)[3:] == [
        _entry("question_timed_out", first, f"{ASKED} answer=default", START + HOUR),
        _entry(
            "question_timed_out",
            second,
            "source=synthetic_plan kind=free_text answer=default",
            START + HOUR / 2,
        ),
    ]


def test_two_readers_at_once_record_one_timeout(
    settings: Settings, db: Engine, clock: Clock
) -> None:
    for _ in range(20):
        _ask_timed(db)
    clock.now = START + 2 * HOUR
    engines = [create_db_engine(settings) for _ in range(4)]
    barrier = threading.Barrier(len(engines))
    errors: list[BaseException] = []

    def look(engine: Engine) -> None:
        try:
            barrier.wait()
            pending_questions(engine)
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=look, args=[engine]) for engine in engines]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    for engine in engines:
        engine.dispose()
    assert not errors
    timed_out = [e[2] for e in _entries(db) if e[0] == "question_timed_out"]
    assert sorted(timed_out, key=int) == [str(n) for n in range(1, 21)]


def test_a_failed_history_write_changes_nothing_about_the_question(
    db: Engine,
    clock: Clock,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("synthetic")

    monkeypatch.setattr(recorder, "add_entry", fail)
    caplog.set_level(logging.DEBUG)
    answered = _ask(db)
    timed = _ask_timed(db)
    assert answer_question(db, answered, "1").status == "answered"
    clock.now = START + 2 * HOUR
    assert read_question(db, timed).status == "timed_out"
    assert read_question(db, answered).answer_value == "zebra_value"
    assert _entries(db) == []
    assert "zebra" not in caplog.text.lower()


def test_no_text_of_a_question_or_answer_is_in_a_note(db: Engine, clock: Clock) -> None:
    answer_question(db, _ask(db), "Zebra words", other=True)
    answer_question(db, _ask(db), "1")
    _ask_timed(db, choices=None, default="Zebra default")
    clock.now = START + 2 * HOUR
    pending_questions(db)
    notes = [entry[3] for entry in _entries(db)]
    assert len(notes) == 6
    assert "zebra" not in " ".join(notes).lower()
