"""Tests for the ask channel (synthetic data only)."""

import logging
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import NoResultFound, OperationalError
from sqlmodel import Session

from miles.ai import ask
from miles.ai.ask import (
    AnswerRefused,
    Choice,
    InvalidAnswer,
    InvalidQuestion,
    QuestionNotFound,
    answer_question,
    mark_announced,
    own_words,
    pending_questions,
    questions_since,
    raise_question,
    read_question,
    unannounced_questions,
)
from miles.ai.conversation import delete_conversation
from miles.config import Settings
from miles.db import base, create_db_engine
from miles.db.conversation import Conversation
from miles.db.migrate import migrate_to_head
from miles.db.question import Question

START = datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC)
HOUR = timedelta(hours=1)
TICK = timedelta(microseconds=1)

BREAK = (Choice("2h", "2h"), Choice("1h", "1h"), Choice("none", "none"))

LONE_SURROGATE = chr(0xD83D)
"""Half of an emoji, which can't be stored."""

# The same word in two Unicode forms.
CAFE_COMPOSED = "caf\N{LATIN SMALL LETTER E WITH ACUTE}"
CAFE_DECOMPOSED = "cafe\N{COMBINING ACUTE ACCENT}"


class Clock:
    """The patched clock. A thread can have a time of its own."""

    def __init__(self) -> None:
        self.now = START
        self.own = threading.local()

    def __call__(self) -> datetime:
        return getattr(self.own, "now", self.now)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(base, "utc_now", clock)
    return clock


@pytest.fixture
def db(settings: Settings, engine: Engine, clock: Clock) -> Engine:
    """The isolated database at head, with the clock at START."""
    migrate_to_head(settings)
    return engine


@pytest.fixture
def other(settings: Settings, db: Engine) -> Iterator[Engine]:
    """A second engine, so a second connection, on the same database."""
    engine = create_db_engine(settings)
    yield engine
    engine.dispose()


def _ask(engine: Engine, **overrides: Any) -> int:
    """Raise the "2h / 1h / none" question and return its id."""
    values: dict[str, Any] = {
        "source": "synthetic_plan",
        "prompt": "How long is the break?",
        "choices": BREAK,
    }
    question = raise_question(engine, **(values | overrides))
    assert question.id is not None
    return question.id


def _ask_timed(engine: Engine, **overrides: Any) -> int:
    return _ask(engine, **({"timeout": HOUR, "default": "none"} | overrides))


def _row(engine: Engine, question_id: int) -> dict[str, Any]:
    """The stored row by plain SQL, so reading it resolves nothing."""
    with engine.connect() as connection:
        query = text("SELECT * FROM question WHERE id = :id")
        return dict(connection.execute(query, {"id": question_id}).mappings().one())


def _refused(engine: Engine, question_id: int, typed: Any, code: str) -> None:
    with pytest.raises(AnswerRefused) as caught:
        answer_question(engine, question_id, typed)
    assert (caught.value.code, caught.value.question_id) == (code, question_id)


def _assert_timed_out(question: Question) -> None:
    assert question.status == "timed_out"
    assert question.answer_value == question.default_value == "none"
    assert question.answer_text is None
    assert question.answered_by == "default"
    assert question.resolved_at == question.expires_at == START + HOUR


# The issue's criteria


def test_answering_by_number_stores_the_second_value(db: Engine) -> None:
    question_id = _ask(db)
    answered = answer_question(db, question_id, "2")
    stored = read_question(db, question_id)
    for question in (answered, stored):
        assert question.status == "answered"
        assert question.answer_value == "1h"
        assert question.answer_text == "2"
        assert question.answered_by == "owner"
        assert question.resolved_at == START


def test_past_its_timeout_a_question_takes_the_default(
    db: Engine, clock: Clock
) -> None:
    question_id = _ask_timed(db)
    clock.now = START + 2 * HOUR
    _assert_timed_out(read_question(db, question_id))
    before = _row(db, question_id)
    _refused(db, question_id, "2", "already_resolved")
    assert _row(db, question_id) == before


def test_a_question_survives_deleting_a_conversation(db: Engine) -> None:
    with Session(db) as session:
        conversation = Conversation()
        session.add(conversation)
        session.commit()
        conversation_id = conversation.id
    assert conversation_id is not None
    question_id = _ask(db)
    delete_conversation(db, conversation_id)
    assert read_question(db, question_id).status == "pending"


def test_an_answer_reads_back_after_a_restart(settings: Settings, db: Engine) -> None:
    question_id = _ask(db)
    answer_question(db, question_id, "1h")
    db.dispose()
    restarted = create_db_engine(settings)
    try:
        question = read_question(restarted, question_id)
    finally:
        restarted.dispose()
    assert (question.answer_value, question.answered_by) == ("1h", "owner")


def test_importing_ask_loads_nothing_that_calls_claude() -> None:
    code = (
        "import sys, miles.ai.ask\n"
        "banned = {'anthropic', 'miles.ai.client', 'miles.ai.service',\n"
        "          'miles.ai.conversation'}\n"
        "assert not banned & set(sys.modules), banned & set(sys.modules)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


# Raising


def test_a_raised_question_is_stored_as_given(db: Engine) -> None:
    question = raise_question(
        db,
        source="synthetic_plan",
        prompt="  How long?\n",
        choices=[Choice("long", "Two hours"), Choice("Café", "ＳＨＯＲＴ")],
        timeout=HOUR,
        default="Café",
    )
    assert question.id is not None
    assert question.prompt == "  How long?\n"
    assert question.kind == "choice"
    assert question.choices == [
        {"value": "long", "label": "Two hours"},
        {"value": "Café", "label": "ＳＨＯＲＴ"},
    ]
    assert question.default_value == "Café"
    assert question.created_at == START
    assert question.expires_at == START + HOUR
    assert question.status == "pending"
    assert read_question(db, question.id).model_dump() == question.model_dump()


def test_a_free_text_question_has_no_choices(db: Engine) -> None:
    question = read_question(db, _ask(db, choices=None))
    assert (question.kind, question.choices) == ("free_text", None)
    assert (question.expires_at, question.default_value) == (None, None)


def _numbered(count: int) -> list[Choice]:
    return [Choice(f"value {n}", f"label {n}") for n in range(count)]


@pytest.mark.parametrize(
    ("reason", "overrides"),
    [
        ("source", {"source": ""}),
        ("source", {"source": "Plan"}),
        ("source", {"source": "daily-plan"}),
        ("source", {"source": "plan1"}),
        ("source", {"source": "plan\n"}),
        ("source", {"source": "a" * 51}),
        ("source", {"source": None}),
        ("prompt_empty", {"prompt": ""}),
        ("prompt_empty", {"prompt": " \n"}),
        ("prompt_empty", {"prompt": LONE_SURROGATE}),
        ("prompt_empty", {"prompt": None}),
        ("prompt_too_long", {"prompt": "a" * 2001}),
        ("choices_count", {"choices": []}),
        ("choices_count", {"choices": _numbered(1)}),
        ("choices_count", {"choices": _numbered(7)}),
        ("choice_text", {"choices": [Choice("", "a"), Choice("b", "b")]}),
        ("choice_text", {"choices": [Choice("a", ""), Choice("b", "b")]}),
        ("choice_text", {"choices": [Choice(" a", "a"), Choice("b", "b")]}),
        ("choice_text", {"choices": [Choice("a", "a "), Choice("b", "b")]}),
        ("choice_text", {"choices": [Choice("a" * 101, "a"), Choice("b", "b")]}),
        ("choice_text", {"choices": [Choice("a", "a" * 101), Choice("b", "b")]}),
        ("choice_text", {"choices": [Choice("a", LONE_SURROGATE), Choice("b", "b")]}),
        ("duplicate_values", {"choices": [Choice("a", "x"), Choice("a", "y")]}),
        ("timeout", {"timeout": timedelta(0), "default": "none"}),
        ("timeout", {"timeout": -HOUR, "default": "none"}),
        ("timeout", {"timeout": timedelta.max, "default": "none"}),
        ("timeout", {"timeout": 60, "default": "none"}),
        ("timeout_without_default", {"timeout": HOUR}),
        ("default_without_timeout", {"default": "none"}),
        ("default_not_a_choice", {"timeout": HOUR, "default": "3h"}),
        ("default_not_a_choice", {"timeout": HOUR, "default": "None"}),
        ("default_not_a_choice", {"timeout": HOUR, "default": "3"}),
        ("default_text", {"choices": None, "timeout": HOUR, "default": ""}),
        ("default_text", {"choices": None, "timeout": HOUR, "default": "a "}),
        ("default_text", {"choices": None, "timeout": HOUR, "default": "a" * 4001}),
        (
            "default_text",
            {"choices": None, "timeout": HOUR, "default": LONE_SURROGATE},
        ),
    ],
)
def test_an_invalid_question_is_refused(
    db: Engine, reason: str, overrides: dict[str, Any]
) -> None:
    with pytest.raises(InvalidQuestion) as caught:
        _ask(db, **overrides)
    assert caught.value.reason == reason
    assert str(caught.value) == f"the question is not valid: {reason}"
    assert questions_since(db, START) == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"source": "a" * 50},
        {"prompt": "a" * 2000},
        {"choices": _numbered(2)},
        {"choices": _numbered(6)},
        {"choices": [Choice("a" * 100, "b" * 100), Choice("c", "d")]},
        {"timeout": TICK, "default": "none"},
        {"choices": None, "timeout": HOUR, "default": "a" * 4000},
    ],
)
def test_sizes_at_the_limit_are_accepted(db: Engine, overrides: dict[str, Any]) -> None:
    assert _ask(db, **overrides)


@pytest.mark.parametrize(
    "choices",
    [
        [Choice("a", "2"), Choice("b", "２")],
        [Choice("a", "Yes"), Choice("b", "yes")],
        [Choice("YES", "x"), Choice("yes", "y")],
        [Choice("a", "Straße"), Choice("b", "STRASSE")],
        [Choice("a", CAFE_COMPOSED), Choice("b", CAFE_DECOMPOSED)],
        [Choice("a", "ＡＢ"), Choice("b", "ab")],
        [Choice("a", "\N{TELEPHONE SIGN}"), Choice("b", "tel")],
        [Choice("a", "soon"), Choice("Soon", "x")],
        [Choice("later", "x"), Choice("b", "LATER")],
        # The shared text is in the first and last of three.
        [Choice("a", "x"), Choice("b", "y"), Choice("c", "X")],
    ],
)
def test_choices_that_could_be_confused_are_refused(
    db: Engine, choices: list[Choice]
) -> None:
    with pytest.raises(InvalidQuestion) as caught:
        _ask(db, choices=choices)
    assert caught.value.reason == "ambiguous_choices"
    assert questions_since(db, START) == []


@pytest.mark.parametrize(
    ("choices", "typed", "value"),
    [
        (BREAK, "2H", "2h"),
        ([Choice("a", "x"), Choice("b", "y"), Choice("c", "3")], "3", "c"),
        ([Choice("a", "7"), Choice("b", "x"), Choice("c", "y")], "7", "a"),
        ([Choice("a", "7"), Choice("b", "x"), Choice("c", "y")], "1", "a"),
    ],
)
def test_one_choice_may_repeat_its_own_text(
    db: Engine, choices: list[Choice], typed: str, value: str
) -> None:
    question_id = _ask(db, choices=choices)
    assert answer_question(db, question_id, typed).answer_value == value


# Matching


NUMBERS = [Choice("2", "2"), Choice("4", "4"), Choice("6", "6")]


@pytest.mark.parametrize(
    ("typed", "value"),
    [("1", "2"), ("2", "4"), ("３", "6"), ("6", "6")],
)
def test_a_typed_number_is_a_position_before_it_is_a_label(
    db: Engine, typed: str, value: str
) -> None:
    question = answer_question(db, _ask(db, choices=NUMBERS), typed)
    assert question.answer_value == value


@pytest.mark.parametrize(
    "choices",
    [
        [Choice("a", "2"), Choice("b", "x")],
        [Choice("2", "x"), Choice("b", "y")],
        [Choice("a", "x"), Choice("b", "1")],
    ],
)
def test_a_text_that_is_another_choices_number_is_allowed(
    db: Engine, choices: list[Choice]
) -> None:
    assert _ask(db, choices=choices)


PLACES = [
    Choice("home", "At home"),
    Choice("out", f"The {CAFE_COMPOSED}"),
    Choice("x9", "9 km"),
]


@pytest.mark.parametrize(
    ("typed", "value"),
    [
        ("1", "home"),
        ("2", "out"),
        ("3", "x9"),
        (" 2\n", "out"),
        ("２", "out"),
        ("home", "home"),
        ("HOME", "home"),
        ("  Out ", "out"),
        ("ｏｕｔ", "out"),
        ("at HOME", "home"),
        (f"the {CAFE_COMPOSED}", "out"),
        (f"THE {CAFE_DECOMPOSED.upper()}", "out"),
        ("X９", "x9"),
        ("9 KM", "x9"),
    ],
)
def test_a_choice_is_named_by_number_label_or_value(
    db: Engine, typed: str, value: str
) -> None:
    question = answer_question(db, _ask(db, choices=PLACES), typed)
    assert (question.answer_value, question.answer_text) == (value, typed)


@pytest.mark.parametrize(
    "typed",
    [
        "02",
        "2.",
        "#2",
        "+2",
        "two",
        "\N{ARABIC-INDIC DIGIT TWO}",
        "",
        "  ",
        "0",
        "5",
        "othr",
        "another",
        "-1",
        "1 2",
        "the cafe",
        "at  home",
        "2" + " " * 4000,
        LONE_SURROGATE,
        None,
        2,
    ],
)
def test_text_that_names_no_choice_leaves_the_question_open(
    db: Engine, typed: Any
) -> None:
    question_id = _ask(db, choices=PLACES)
    before = _row(db, question_id)
    _refused(db, question_id, typed, "no_matching_choice")
    assert _row(db, question_id) == before
    assert answer_question(db, question_id, "1").answer_value == "home"


def test_text_matching_two_stored_choices_picks_neither(db: Engine) -> None:
    # raise_question refuses this, so the row is stored some other way.
    with Session(db) as session:
        question = Question(
            source="synthetic_plan",
            prompt="How many?",
            kind="choice",
            choices=[
                {"value": "a", "label": "2"},
                {"value": "b", "label": "Same"},
                {"value": "same", "label": "c"},
            ],
            status="pending",
        )
        session.add(question)
        session.commit()
        question_id = question.id
    assert question_id is not None
    _refused(db, question_id, "SAME", "no_matching_choice")
    assert _row(db, question_id)["status"] == "pending"
    # "2" is also the first choice's label: the position wins.
    assert answer_question(db, question_id, "2").answer_value == "b"


# Other


def _own(engine: Engine, question_id: int, typed: str) -> Question:
    return answer_question(engine, question_id, typed, other=True)


@pytest.mark.parametrize("count", [2, 6])
def test_every_choice_question_offers_other_after_its_choices(
    db: Engine, count: int
) -> None:
    question_id = _ask(db, choices=_numbered(count))
    _refused(db, question_id, str(count + 1), "other_needs_text")
    _refused(db, question_id, "other", "other_needs_text")
    _refused(db, question_id, str(count + 2), "no_matching_choice")


@pytest.mark.parametrize("typed", ["4", "４", "other", "OTHER", " Other\n"])
def test_picking_other_stores_nothing(db: Engine, typed: str) -> None:
    question_id = _ask(db, choices=NUMBERS)
    before = _row(db, question_id)
    _refused(db, question_id, typed, "other_needs_text")
    assert _row(db, question_id) == before


def test_other_is_offered_on_a_question_stored_without_it(db: Engine) -> None:
    with Session(db) as session:
        question = Question(
            source="synthetic_plan",
            prompt="How many?",
            kind="choice",
            choices=[{"value": "3", "label": "a"}, {"value": "b", "label": "c"}],
            status="pending",
        )
        session.add(question)
        session.commit()
        question_id = question.id
    assert question_id is not None
    # The position of "Other" comes before a value that is that number.
    _refused(db, question_id, "3", "other_needs_text")
    assert _own(db, question_id, "Neither").answer_value == "Neither"


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        (" Twenty minutes \n", "Twenty minutes"),
        ("2", "2"),
        ("1", "1"),
        ("Other", "Other"),
        ("a" * 4000, "a" * 4000),
    ],
)
def test_an_other_answer_is_taken_as_words(db: Engine, typed: str, stored: str) -> None:
    question_id = _ask(db)
    answered = _own(db, question_id, typed)
    assert (answered.status, answered.answered_by) == ("answered", "owner")
    assert (answered.answer_value, answered.answer_text) == (stored, typed)
    assert own_words(read_question(db, question_id)) == stored


@pytest.mark.parametrize(
    ("typed", "value"), [("ONE... ", None), (" 1H ", "1h"), ("None", "none")]
)
def test_own_words_equal_to_a_listed_choice_are_that_choice(
    db: Engine, typed: str, value: str | None
) -> None:
    answered = _own(db, _ask(db), typed)
    assert answered.answer_value == (value or typed.strip())
    assert own_words(answered) == (None if value else typed.strip())


def test_a_number_written_for_other_is_a_value_and_not_a_position(db: Engine) -> None:
    # "2" is the first choice's value; typed as a position it would be the second.
    answered = _own(db, _ask(db, choices=NUMBERS), "2")
    assert answered.answer_value == "2"
    assert own_words(answered) is None


def test_own_words_is_none_without_an_own_answer(db: Engine, clock: Clock) -> None:
    picked = answer_question(db, _ask(db), "1")
    free = answer_question(db, _ask(db, choices=None), "Anything")
    pending = read_question(db, _ask(db))
    timed = _ask_timed(db)
    clock.now = START + HOUR
    for question in (picked, free, pending, read_question(db, timed)):
        assert own_words(question) is None


def test_other_changes_nothing_on_a_free_text_question(db: Engine) -> None:
    answered = _own(db, _ask(db, choices=None), " 2 ")
    assert answered.answer_value == "2"


@pytest.mark.parametrize(
    ("reason", "typed"),
    [
        ("empty", " \n"),
        ("too_long", "a" * 4001),
        ("not_text", LONE_SURROGATE),
    ],
)
def test_an_other_answer_that_cannot_be_stored_leaves_the_question_open(
    db: Engine, reason: str, typed: str
) -> None:
    question_id = _ask(db)
    before = _row(db, question_id)
    with pytest.raises(InvalidAnswer) as caught:
        _own(db, question_id, typed)
    assert caught.value.reason == reason
    assert _row(db, question_id) == before


def test_a_question_times_out_while_other_is_being_written(
    db: Engine, clock: Clock
) -> None:
    question_id = _ask_timed(db)
    _refused(db, question_id, "4", "other_needs_text")
    clock.now = START + HOUR
    with pytest.raises(AnswerRefused) as caught:
        _own(db, question_id, "Later")
    assert caught.value.code == "already_resolved"
    _assert_timed_out(read_question(db, question_id))


@pytest.mark.parametrize(
    "choice",
    [
        Choice("Other", "Something else"),
        Choice("x", "other"),
        Choice("x", "ＯＴＨＥＲ"),
    ],
)
def test_a_callers_choice_called_other_is_refused(db: Engine, choice: Choice) -> None:
    with pytest.raises(InvalidQuestion) as caught:
        _ask(db, choices=[Choice("a", "b"), choice])
    assert caught.value.reason == "ambiguous_choices"
    with pytest.raises(InvalidQuestion):
        _ask(db, timeout=HOUR, default="Other")


# Free text


def test_free_text_is_trimmed_and_otherwise_unchanged(db: Engine) -> None:
    typed = f"  Ｔwo HOURS, {CAFE_DECOMPOSED} \n"
    question = answer_question(db, _ask(db, choices=None), typed)
    assert question.answer_value == f"Ｔwo HOURS, {CAFE_DECOMPOSED}"
    assert question.answer_text == typed
    assert question.answered_by == "owner"


@pytest.mark.parametrize(
    ("typed", "reason"),
    [
        ("", "empty"),
        (" \n", "empty"),
        ("a" * 4001, "too_long"),
        ("a" + " " * 4000, "too_long"),
        (LONE_SURROGATE, "not_text"),
        (None, "not_text"),
    ],
)
def test_invalid_free_text_leaves_the_question_open(
    db: Engine, typed: Any, reason: str
) -> None:
    question_id = _ask(db, choices=None)
    with pytest.raises(InvalidAnswer) as caught:
        answer_question(db, question_id, typed)
    assert caught.value.reason == reason
    assert _row(db, question_id)["status"] == "pending"
    assert answer_question(db, question_id, "a" * 4000).status == "answered"


# Timeouts


def test_just_before_expiry_an_answer_is_accepted(db: Engine, clock: Clock) -> None:
    question_id = _ask_timed(db)
    clock.now = START + HOUR - TICK
    question = answer_question(db, question_id, "2")
    assert (question.answer_value, question.answered_by) == ("1h", "owner")


@pytest.mark.parametrize("late", [timedelta(0), TICK], ids=["exactly", "after"])
def test_from_expiry_on_an_answer_is_refused(
    db: Engine, clock: Clock, late: timedelta
) -> None:
    question_id = _ask_timed(db)
    clock.now = START + HOUR + late
    _refused(db, question_id, "2", "already_resolved")
    assert _row(db, question_id)["status"] == "timed_out"
    _assert_timed_out(read_question(db, question_id))


def test_the_two_updates_split_time_exactly_at_expiry(db: Engine) -> None:
    # Each alone, with nothing resolved first, so each guard is tested itself.
    expiry = START + HOUR
    question_id = _ask_timed(db)
    assert not ask._store_answer(db, question_id, "1h", "2", expiry)
    ask._resolve_overdue(db, expiry - TICK)
    assert _row(db, question_id)["status"] == "pending"
    ask._resolve_overdue(db, expiry)
    assert _row(db, question_id)["status"] == "timed_out"

    second = _ask_timed(db)
    assert ask._store_answer(db, second, "1h", "2", expiry - TICK)


def test_without_a_timeout_a_question_waits_for_ever(db: Engine, clock: Clock) -> None:
    question_id = _ask(db)
    clock.now = datetime.max.replace(tzinfo=UTC)
    assert read_question(db, question_id).status == "pending"
    assert answer_question(db, question_id, "1").answer_value == "2h"


@pytest.mark.parametrize(
    "operation",
    [
        lambda db, overdue, waiting: read_question(db, overdue),
        lambda db, overdue, waiting: pending_questions(db),
        lambda db, overdue, waiting: questions_since(db, START + 5 * HOUR),
        lambda db, overdue, waiting: answer_question(db, waiting, "1"),
        lambda db, overdue, waiting: unannounced_questions(db),
    ],
    ids=["read", "pending", "since", "answer", "unannounced"],
)
def test_every_operation_resolves_what_is_overdue(
    db: Engine, clock: Clock, operation: Callable[[Engine, int, int], object]
) -> None:
    overdue = _ask_timed(db)
    waiting = _ask(db)
    clock.now = START + 2 * HOUR
    assert _row(db, overdue)["status"] == "pending"
    operation(db, overdue, waiting)
    row = _row(db, overdue)
    assert (row["status"], row["answer_value"]) == ("timed_out", "none")
    assert row["answered_by"] == "default"
    assert row["resolved_at"] == row["expires_at"]


def test_a_list_resolves_only_the_overdue_questions(db: Engine, clock: Clock) -> None:
    first = _ask_timed(db)
    answered = _ask_timed(db)
    answer_question(db, answered, "1")
    later = _ask_timed(db, timeout=3 * HOUR)
    second = _ask_timed(db, choices=None, default="Nothing")
    clock.now = START + 2 * HOUR
    assert [question.id for question in pending_questions(db)] == [later]
    found = {q.id: (q.status, q.answer_value) for q in questions_since(db, START)}
    assert found == {
        first: ("timed_out", "none"),
        answered: ("answered", "2h"),
        later: ("pending", None),
        second: ("timed_out", "Nothing"),
    }


def test_a_stored_timeout_stays_when_the_clock_moves_back(
    db: Engine, clock: Clock
) -> None:
    question_id = _ask_timed(db)
    clock.now = START + HOUR
    read_question(db, question_id)
    clock.now = START
    _refused(db, question_id, "2", "already_resolved")
    _assert_timed_out(read_question(db, question_id))


def test_a_stored_answer_stays_when_the_clock_passes_expiry(
    db: Engine, clock: Clock
) -> None:
    question_id = _ask_timed(db)
    answer_question(db, question_id, "2")
    before = _row(db, question_id)
    clock.now = START + 2 * HOUR
    assert read_question(db, question_id).answer_value == "1h"
    _refused(db, question_id, "2", "already_resolved")
    assert _row(db, question_id) == before


def test_an_unread_overdue_question_reopens_when_the_clock_moves_back(
    db: Engine, clock: Clock
) -> None:
    question_id = _ask_timed(db)
    clock.now = START + 2 * HOUR
    assert _row(db, question_id)["status"] == "pending"
    clock.now = START + HOUR / 2
    assert answer_question(db, question_id, "2").answer_value == "1h"


def test_an_answer_before_the_question_was_raised_is_stored(
    db: Engine, clock: Clock
) -> None:
    question_id = _ask_timed(db)
    clock.now = START - HOUR
    question = answer_question(db, question_id, "2")
    assert question.resolved_at == START - HOUR < question.created_at


# Two at once


def _before_storing(monkeypatch: pytest.MonkeyPatch, act: Callable[[], object]) -> None:
    """Run ``act`` once, after the next answer is matched and before it is stored."""
    match = ask._match
    waiting = [act]

    def matched(choices: list[dict[str, str]], typed: str) -> str | None:
        value = match(choices, typed)
        if waiting:
            waiting.pop()()
        return value

    monkeypatch.setattr(ask, "_match", matched)


def test_a_timeout_that_commits_first_beats_the_answer(
    db: Engine, other: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    question_id = _ask_timed(db)
    _before_storing(monkeypatch, lambda: ask._resolve_overdue(other, START + HOUR))
    _refused(db, question_id, "2", "already_resolved")
    _assert_timed_out(read_question(db, question_id))


def test_an_answer_that_commits_first_beats_the_timeout(
    db: Engine, other: Engine
) -> None:
    question_id = _ask_timed(db)
    answer_question(db, question_id, "2")
    before = _row(db, question_id)
    ask._resolve_overdue(other, START + 2 * HOUR)
    assert _row(db, question_id) == before


def test_the_first_of_two_answers_stays(
    db: Engine, other: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    question_id = _ask_timed(db)
    _before_storing(monkeypatch, lambda: answer_question(other, question_id, "1"))
    _refused(db, question_id, "2", "already_resolved")
    question = read_question(db, question_id)
    assert (question.answer_value, question.answer_text) == ("2h", "1")


def test_a_question_deleted_during_an_answer_is_not_found(
    db: Engine, other: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    question_id = _ask(db)

    def remove() -> None:
        with other.begin() as connection:
            connection.execute(text("DELETE FROM question"))

    _before_storing(monkeypatch, remove)
    with pytest.raises(QuestionNotFound):
        answer_question(db, question_id, "2")


def test_an_answer_and_a_timeout_on_two_threads_never_both_win(
    db: Engine, other: Engine, clock: Clock
) -> None:
    def race(question_id: int) -> dict[str, object]:
        """What each thread got: an outcome, a refusal code or an error."""
        barrier = threading.Barrier(2)
        seen: dict[str, object] = {}

        def run(name: str, now: datetime, act: Callable[[], Question]) -> None:
            clock.own.now = now
            barrier.wait(timeout=10)
            try:
                question = act()
                seen[name] = (question.status, question.answer_value)
            except AnswerRefused as refusal:
                seen[name] = refusal.code
            except Exception as error:
                seen[name] = error

        before, after = START + HOUR - TICK, START + HOUR + TICK
        threads = [
            threading.Thread(target=run, args=args)
            for args in (
                ("answer", before, lambda: answer_question(db, question_id, "2")),
                ("read", after, lambda: read_question(other, question_id)),
            )
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
            assert not thread.is_alive()
        return seen

    for _ in range(20):
        question_id = _ask_timed(db)
        seen = race(question_id)
        row = _row(db, question_id)
        outcome = (row["status"], row["answer_value"])
        if row["status"] == "answered":
            assert outcome == ("answered", "1h")
            assert (row["answer_text"], row["answered_by"]) == ("2", "owner")
            assert seen == {"answer": outcome, "read": outcome}
        else:
            assert outcome == ("timed_out", "none")
            assert (row["answer_text"], row["answered_by"]) == (None, "default")
            assert seen == {"answer": "already_resolved", "read": outcome}


# Lists


def test_lists_are_empty_at_first(db: Engine) -> None:
    assert pending_questions(db) == []
    assert questions_since(db, START) == []


def test_pending_questions_are_oldest_first(db: Engine, clock: Clock) -> None:
    first = _ask(db)
    answered = _ask(db)
    clock.now = START - HOUR  # Ordered by id, so a clock set back changes nothing.
    last = _ask(db)
    answer_question(db, answered, "1")
    assert [question.id for question in pending_questions(db)] == [first, last]


def test_questions_since_includes_the_exact_time(db: Engine, clock: Clock) -> None:
    _ask(db)
    clock.now = START + HOUR
    answered = _ask(db)
    answer_question(db, answered, "1")
    timed = _ask_timed(db, timeout=TICK)
    clock.now = START + 2 * HOUR
    waiting = _ask(db)
    found = questions_since(db, START + HOUR)
    assert [(question.id, question.status) for question in found] == [
        (answered, "answered"),
        (timed, "timed_out"),
        (waiting, "pending"),
    ]
    assert [q.id for q in questions_since(db, START + HOUR + TICK)] == [waiting]


def test_questions_since_needs_a_time_zone(db: Engine) -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        questions_since(db, START.replace(tzinfo=None))


def test_questions_since_with_a_limit_keeps_the_newest(db: Engine) -> None:
    ids = [_ask(db) for _ in range(4)]

    def found(**limit: Any) -> list[int | None]:
        return [question.id for question in questions_since(db, START, **limit)]

    assert found() == found(limit=None) == found(limit=4) == found(limit=9) == ids
    assert found(limit=3) == ids[1:]
    assert found(limit=1) == ids[3:]


@pytest.mark.parametrize("limit", [0, -1, 1.0, "1", True])
def test_questions_since_refuses_a_bad_limit(db: Engine, limit: Any) -> None:
    with pytest.raises(ValueError, match="limit must be"):
        questions_since(db, START, limit=limit)


@pytest.mark.parametrize("question_id", [99, 0, -1, 2**63 - 1, 2**63, "1", None])
def test_an_unknown_id_is_not_found(db: Engine, question_id: Any) -> None:
    _ask(db)
    with pytest.raises(QuestionNotFound) as caught:
        read_question(db, question_id)
    assert caught.value.question_id == question_id
    with pytest.raises(QuestionNotFound):
        answer_question(db, question_id, "1")


def test_returned_questions_need_no_session(db: Engine) -> None:
    raised = raise_question(db, source="synthetic_plan", prompt="Why?")
    assert raised.id is not None
    results = [
        raised,
        read_question(db, raised.id),
        *pending_questions(db),
        *questions_since(db, START),
        answer_question(db, raised.id, "Because"),
    ]
    assert len(results) == 5
    for question in results:
        for name in Question.model_fields:
            getattr(question, name)


# The announced mark


def _unannounced(engine: Engine) -> list[int | None]:
    return [question.id for question in unannounced_questions(engine)]


def test_unannounced_questions_are_the_pending_unmarked_ones_oldest_first(
    db: Engine, clock: Clock
) -> None:
    first = _ask(db)
    marked = _ask(db)
    answered = _ask(db)
    clock.now = START - HOUR  # Order goes by id, not by time.
    last = _ask(db)
    assert _unannounced(db) == [first, marked, answered, last]
    mark_announced(db, marked)
    answer_question(db, answered, "1")
    assert _unannounced(db) == [first, last]
    # The mark takes nothing off the pending list.
    assert [q.id for q in pending_questions(db)] == [first, marked, last]


def test_an_expired_question_is_never_listed_as_unannounced(
    db: Engine, clock: Clock
) -> None:
    expired = _ask_timed(db)
    clock.now = START + HOUR
    assert _unannounced(db) == []
    assert _row(db, expired)["status"] == "timed_out"
    assert _row(db, expired)["announced_at"] is None


def test_the_first_mark_stays_and_survives_a_restart(
    settings: Settings, db: Engine, clock: Clock
) -> None:
    question_id = _ask(db)
    other_id = _ask(db)
    assert read_question(db, question_id).announced_at is None
    clock.now = START + HOUR
    mark_announced(db, question_id)
    first = _row(db, question_id)
    clock.now = START + 2 * HOUR
    mark_announced(db, question_id)
    assert _row(db, question_id) == first

    restarted = create_db_engine(settings)
    try:
        question = read_question(restarted, question_id)
        assert question.announced_at == START + HOUR
        assert question.updated_at == START + HOUR
        assert _unannounced(restarted) == [other_id]
    finally:
        restarted.dispose()


@pytest.mark.parametrize("state", ["pending", "overdue", "answered", "timed_out"])
def test_marking_changes_neither_status_nor_answer(
    db: Engine, clock: Clock, state: str
) -> None:
    question_id = _ask_timed(db)
    if state == "answered":
        answer_question(db, question_id, "1")
    clock.now = START + 2 * HOUR
    if state == "timed_out":
        read_question(db, question_id)
    before = _row(db, question_id)
    assert before["status"] == ("pending" if state == "overdue" else state)
    clock.now = START + 3 * HOUR
    mark_announced(db, question_id)
    after = _row(db, question_id)
    changed = {name for name in before if before[name] != after[name]}
    assert changed == {"announced_at", "updated_at"}


@pytest.mark.parametrize("question_id", [999, 0, -1, 2**63, "1"])
def test_marking_an_unknown_id_is_not_found(db: Engine, question_id: Any) -> None:
    existing = _ask(db)
    with pytest.raises(QuestionNotFound):
        mark_announced(db, question_id)
    assert _row(db, existing)["announced_at"] is None


# A locked database


def _give_up_soon(engine: Engine) -> None:
    """Make the engine's connections wait 50 ms for a lock, not 5 seconds."""

    def shorten(connection: Any, _record: Any) -> None:
        connection.execute("PRAGMA busy_timeout = 50")

    event.listen(engine, "connect", shorten)
    engine.dispose()  # So that no connection from before is used again.


@pytest.mark.parametrize(
    "act",
    [
        lambda db, question_id: _ask(db),
        lambda db, question_id: read_question(db, question_id),
        lambda db, question_id: pending_questions(db),
        lambda db, question_id: questions_since(db, START),
        lambda db, question_id: answer_question(db, question_id, "2"),
        lambda db, question_id: unannounced_questions(db),
        lambda db, question_id: mark_announced(db, question_id),
    ],
    ids=["raise", "read", "pending", "since", "answer", "unannounced", "mark"],
)
def test_a_locked_database_fails_and_changes_nothing(
    db: Engine, other: Engine, clock: Clock, act: Callable[[Engine, int], object]
) -> None:
    overdue, question_id = _ask_timed(db), _ask(db)
    clock.now = START + HOUR
    before = [_row(db, overdue), _row(db, question_id)]
    _give_up_soon(db)
    with other.connect() as holder:
        holder.exec_driver_sql("BEGIN IMMEDIATE")
        with pytest.raises(OperationalError):
            act(db, question_id)
        holder.rollback()
    assert [_row(db, overdue), _row(db, question_id)] == before
    with pytest.raises(NoResultFound):
        _row(db, question_id + 1)
    act(db, question_id)


def test_an_answer_whose_commit_fails_is_never_stored_later(
    db: Engine, other: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    question_id = _ask(db)
    before = _row(db, question_id)
    _give_up_soon(db)
    with other.connect() as reader:

        def read() -> None:
            reader.exec_driver_sql("BEGIN")
            reader.exec_driver_sql("SELECT * FROM question").all()

        # An open reader lets the answer's UPDATE through but not its commit.
        _before_storing(monkeypatch, read)
        with pytest.raises(OperationalError):
            answer_question(db, question_id, "2")
        reader.rollback()
    # The next commit on the same connection must not store the answer after all.
    assert read_question(db, question_id).status == "pending"
    assert _row(other, question_id) == before
    assert answer_question(db, question_id, "1").answer_value == "2h"


# Privacy


def test_no_text_reaches_a_log_or_an_error(
    db: Engine,
    other: Engine,
    clock: Clock,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    caplog.set_level(logging.DEBUG)
    choices = [Choice("zebra-value", "zebra-label"), Choice("zebra-two", "zebra-b")]
    broken = "zebra" + LONE_SURROGATE
    errors: list[BaseException] = []

    def fails(expected: type[Exception], act: Callable[[], object]) -> None:
        with pytest.raises(expected) as caught:
            act()
        errors.append(caught.value)

    def raised(**overrides: Any) -> int:
        values = {"prompt": "zebra-prompt", "choices": choices}
        return _ask(db, **(values | overrides))

    for overrides in (
        {"source": "Zebra"},
        {"prompt": "zebra" * 500},
        {"prompt": broken},
        {"choices": choices[:1]},
        {"choices": [Choice("zebra ", "a"), Choice("b", "b")]},
        {"choices": [Choice(broken, "a"), Choice("b", "b")]},
        {"choices": [Choice("zebra", "a"), Choice("zebra", "b")]},
        {"choices": [Choice("a", "zebra"), Choice("b", "ZEBRA")]},
        {"timeout": -HOUR, "default": "zebra-value"},
        {"timeout": timedelta.max, "default": "zebra-value"},
        {"timeout": HOUR},
        {"default": "zebra-value"},
        {"timeout": HOUR, "default": "zebra-other"},
        {"choices": None, "timeout": HOUR, "default": "zebra "},
        {"choices": None, "timeout": HOUR, "default": broken},
    ):
        fails(InvalidQuestion, lambda overrides=overrides: raised(**overrides))

    picked = raised()
    fails(AnswerRefused, lambda: answer_question(db, picked, "zebra-answer"))
    fails(AnswerRefused, lambda: answer_question(db, picked, broken))
    _before_storing(monkeypatch, lambda: answer_question(other, picked, "ZEBRA-LABEL"))
    fails(AnswerRefused, lambda: answer_question(db, picked, "zebra-two"))

    written = raised(choices=None)
    for typed in ("zebra" * 1000, broken, " "):
        fails(InvalidAnswer, lambda typed=typed: answer_question(db, written, typed))
    answer_question(db, written, "zebra-answer")

    timed = raised(timeout=HOUR, default="zebra-value")
    clock.now = START + HOUR
    assert read_question(db, timed).answer_value == "zebra-value"
    fails(AnswerRefused, lambda: answer_question(db, timed, "zebra-two"))
    fails(QuestionNotFound, lambda: answer_question(db, 99, "zebra-answer"))
    assert pending_questions(db) == []
    assert len(questions_since(db, START)) == 3

    assert "zebra" not in caplog.text.lower()
    assert len(errors) == 23
    while errors:
        error = errors.pop()
        assert "zebra" not in f"{error} {error!r} {vars(error)}".lower()
        errors += [e for e in (error.__cause__, error.__context__) if e is not None]
