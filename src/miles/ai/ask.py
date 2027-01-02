"""The ask channel: a feature asks the owner something and reads the answer later.

Callers are code inside MILES. :func:`raise_question` stores a question, and the
owner's typed text resolves it through :func:`answer_question`. A question with a
timeout takes its default once the clock reaches ``expires_at``. Nothing runs in
the background: every read, list and answer first resolves what is overdue.

An outcome is written once, by one of two guarded updates, and never changes.
Answers are matched by code. This module never calls Claude and needs no key.

Every choice question also offers "Other", which MILES adds and no caller can
switch off: it is numbered after the caller's choices and lets the owner answer in
their own words. It is not stored in ``Question.choices``. **A caller that raises
a choice question must cope with such an answer**: ``answer_value`` then holds the
owner's text and is none of the values. Use :func:`own_words` to tell.

Each question asked, answered and timed out is recorded in the activity history,
after the commit that stores it. A failed history write changes nothing here.

Prompts, choices, defaults and answers are the owner's private words: never log
them, put them in an error or a history note, or format a ``Question``.
"""

import re
import unicodedata
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Engine, or_, update
from sqlmodel import Session, col, select

from miles.activity.recorder import record
from miles.db import base
from miles.db.question import Question

MIN_CHOICES = 2
MAX_CHOICES = 6
"""The limits on a caller's choices. "Other" is added on top."""

OTHER_LABEL = "Other"
"""The label, and the value, of the choice MILES adds to every choice question."""

MAX_SOURCE_CHARS = 50

MAX_PROMPT_CHARS = 2_000
"""Longest question. A starting value."""

MAX_CHOICE_CHARS = 100
"""Longest value, and longest label, of a choice. A starting value."""

MAX_ANSWER_CHARS = 4_000
"""Longest typed answer, the same as a chat message. A starting value."""

CODE_NO_MATCHING_CHOICE = "no_matching_choice"
CODE_ALREADY_RESOLVED = "already_resolved"
CODE_OTHER_NEEDS_TEXT = "other_needs_text"
REFUSAL_CODES = frozenset(
    {CODE_NO_MATCHING_CHOICE, CODE_ALREADY_RESOLVED, CODE_OTHER_NEEDS_TEXT}
)
"""Every value of ``AnswerRefused.code``."""

_VIAS = ("text", "voice")

_MAX_ID = 2**63 - 1
"""The largest integer SQLite can store."""


@dataclass(frozen=True)
class Choice:
    """One choice: what the caller reads back, and what the owner sees."""

    value: str
    label: str


class InvalidQuestion(ValueError):
    """The question can't be raised. ``reason`` says why; never holds its text."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"the question is not valid: {reason}")
        self.reason = reason


class InvalidAnswer(ValueError):
    """An answer in the owner's own words is refused: see ``reason``.

    ``reason`` is ``empty``, ``too_long`` or ``not_text``.
    Never holds the text.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(f"the answer is not valid: {reason}")
        self.reason = reason


class AnswerRefused(Exception):
    """The answer was not stored. ``code`` is one of ``REFUSAL_CODES``."""

    def __init__(self, code: str, question_id: int) -> None:
        super().__init__(f"question {question_id}: {code}")
        self.code = code
        self.question_id = question_id


class QuestionNotFound(LookupError):
    """No question has this id. Holds the id only."""

    def __init__(self, question_id: int) -> None:
        super().__init__(f"no question with id {question_id}")
        self.question_id = question_id


def raise_question(
    engine: Engine,
    *,
    source: str,
    prompt: str,
    choices: Sequence[Choice] | None = None,
    timeout: timedelta | None = None,
    default: str | None = None,
) -> Question:
    """Store a pending question and return it.

    ``source`` names the feature that asks. Without ``choices`` the owner answers
    in free text. With them, MILES also offers "Other", so the answer may be the
    owner's own text: see :func:`own_words`. ``timeout`` and ``default`` go
    together; for a choice question the default is one of the values, never "Other".
    Raises :class:`InvalidQuestion`, also when two choices could be confused: no
    label or value of one may equal one of another, ignoring case, or equal
    "Other". A label or value may be a number: see :func:`answer_question`.
    """
    now = base.utc_now()
    _check_source_and_prompt(source, prompt)
    if choices is not None:
        choices = tuple(choices)
        _check_choices(choices)
    expires_at = _expiry(now, timeout)
    _check_default(default, choices, expires_at)

    question = Question(
        created_at=now,
        updated_at=now,
        source=source,
        prompt=prompt,
        kind="free_text" if choices is None else "choice",
        choices=None
        if choices is None
        else [{"value": choice.value, "label": choice.label} for choice in choices],
        default_value=default,
        expires_at=expires_at,
        status="pending",
    )
    with Session(engine) as session:
        session.add(question)
        session.commit()
        session.refresh(question)
    assert question.id is not None
    _record(
        engine,
        "question_asked",
        question.id,
        question.source,
        question.kind,
        question.created_at,
    )
    return question


def read_question(engine: Engine, question_id: int) -> Question:
    """The question, with its outcome once it has one.

    Raises :class:`QuestionNotFound`.
    """
    _check_id(question_id)
    _resolve_overdue(engine, base.utc_now())
    return _load(engine, question_id)


def pending_questions(engine: Engine) -> list[Question]:
    """Every question still waiting for an answer, oldest first."""
    _resolve_overdue(engine, base.utc_now())
    with Session(engine) as session:
        return list(
            session.exec(
                select(Question)
                .where(col(Question.status) == "pending")
                .order_by(col(Question.id))
            )
        )


def questions_since(
    engine: Engine, since: datetime, *, limit: int | None = None
) -> list[Question]:
    """Every question raised at or after ``since``, whatever its status.

    Oldest first. With ``limit``, only the newest ``limit`` of them. Raises
    ``ValueError`` for a ``since`` with no time zone, and for a ``limit`` that
    isn't a whole number of 1 or more.
    """
    if since.utcoffset() is None:
        raise ValueError("since must be a timezone-aware datetime")
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("limit must be a whole number of 1 or more")
    _resolve_overdue(engine, base.utc_now())
    newest_first = (
        select(Question)
        .where(col(Question.created_at) >= since)
        .order_by(col(Question.id).desc())
        .limit(limit)
    )
    with Session(engine) as session:
        return list(session.exec(newest_first))[::-1]


def answer_question(
    engine: Engine,
    question_id: int,
    text: str,
    *,
    other: bool = False,
    via: str = "text",
) -> Question:
    """Resolve a pending question from what the owner typed, and return it.

    A choice is named by its number (1 for the first), label or value. A number
    that is a position in the list always means that position, even when it is also
    a label or value. "Other" is the position after the last choice, or its name.

    ``other`` says that the owner picked "Other" and ``text`` is their own answer:
    it is never read as a number. Text that equals a choice's label or value still
    means that choice. A free-text question takes ``text`` the same either way.

    ``via`` is how the owner answered, ``"text"`` or ``"voice"``, for the history.
    Any other value raises ``ValueError`` before anything is read or stored.

    Raises :class:`QuestionNotFound`; :class:`AnswerRefused` when the question
    already has an outcome, the text names no choice, or it only picks "Other";
    and :class:`InvalidAnswer` for own words that can't be stored. Nothing changes
    when an answer is refused.
    """
    if via not in _VIAS:
        raise ValueError("via must be text or voice")
    _check_id(question_id)
    now = base.utc_now()
    _resolve_overdue(engine, now)
    question = _load(engine, question_id)
    if question.status != "pending":
        raise AnswerRefused(CODE_ALREADY_RESOLVED, question_id)

    value = _answer_value(question, text, other)

    if not _store_answer(engine, question_id, value, text, now):
        # Another answer or a timeout got there first, or the row is gone.
        _load(engine, question_id)
        raise AnswerRefused(CODE_ALREADY_RESOLVED, question_id)
    _record(
        engine,
        "question_answered",
        question_id,
        question.source,
        question.kind,
        now,
        f" via={via} answer={_answer_type(question, value)}",
    )
    return _load(engine, question_id)


def _record(
    engine: Engine,
    kind: str,
    question_id: int,
    source: str,
    question_kind: str,
    occurred_at: datetime,
    outcome: str = "",
) -> None:
    """Add one history entry. Call it only after the commit; it never raises.

    The note takes fixed words only: never a prompt, a label or an answer.
    """
    record(
        engine,
        kind,
        occurred_at=occurred_at,
        item=("question", str(question_id)),
        note=f"source={source} kind={question_kind}{outcome}",
    )


def _answer_type(question: Question, value: str) -> str:
    """``choice``, ``other`` or ``free_text``: what sort of answer ``value`` is."""
    if question.choices is None:
        return "free_text"
    if value in [choice["value"] for choice in question.choices]:
        return "choice"
    return "other"


@contextmanager
def _writing(engine: Engine) -> Iterator[Session]:
    """A session that commits at the end, and leaves nothing behind if it can't.

    A commit can fail because another connection is reading. SQLAlchemy then
    counts the transaction as over and rolls nothing back, so the pool's next
    user would commit an outcome that was reported as not stored.
    """
    with engine.connect() as connection:
        driver = connection.connection.driver_connection
        try:
            with Session(connection) as session:
                yield session
                session.commit()
        except BaseException:
            try:
                driver.rollback()
            except Exception:
                connection.invalidate()
            raise


def _resolve_overdue(engine: Engine, now: datetime) -> None:
    """Give every overdue question its default. The only place this is written.

    The time test is the exact opposite of the one in :func:`_store_answer`, so
    for one clock reading only one of the two can apply to a question.

    The update reports the rows it resolved, so each timeout is recorded once,
    however many readers look at the same time.
    """
    with _writing(engine) as session:
        resolved = session.exec(
            update(Question)
            .where(
                col(Question.status) == "pending",
                col(Question.expires_at).is_not(None),
                col(Question.expires_at) <= now,
            )
            .values(
                status="timed_out",
                answer_value=col(Question.default_value),
                answered_by="default",
                # Not `now`: the outcome must not depend on when MILES looked.
                resolved_at=col(Question.expires_at),
                updated_at=now,
            )
            .returning(
                col(Question.id),
                col(Question.source),
                col(Question.kind),
                col(Question.resolved_at),
            )
        ).all()
    for question_id, source, kind, expired_at in sorted(resolved):
        _record(
            engine,
            "question_timed_out",
            question_id,
            source,
            kind,
            expired_at,
            " answer=default",
        )


def _store_answer(
    engine: Engine, question_id: int, value: str, text: str, now: datetime
) -> bool:
    """Store the owner's answer if the question is still open at ``now``."""
    with _writing(engine) as session:
        result = session.exec(
            update(Question)
            .where(
                col(Question.id) == question_id,
                col(Question.status) == "pending",
                or_(
                    col(Question.expires_at).is_(None),
                    col(Question.expires_at) > now,
                ),
            )
            .values(
                status="answered",
                answer_value=value,
                answer_text=text,
                answered_by="owner",
                resolved_at=now,
                updated_at=now,
            )
        )
        stored = result.rowcount == 1
    return stored


def _load(engine: Engine, question_id: int) -> Question:
    with Session(engine) as session:
        question = session.get(Question, question_id)
    if question is None:
        raise QuestionNotFound(question_id)
    return question


def _check_id(question_id: int) -> None:
    if not (isinstance(question_id, int) and 1 <= question_id <= _MAX_ID):
        raise QuestionNotFound(question_id)


def own_words(question: Question) -> str | None:
    """What the owner wrote for "Other" on a choice question, or ``None``.

    ``None`` means the outcome is one of the choices, the question is still
    pending, or it was asked as free text (its ``answer_value`` is the answer).
    """
    if question.choices is None or question.answer_value is None:
        return None
    if question.answer_value in [choice["value"] for choice in question.choices]:
        return None
    return question.answer_value


def _answer_value(question: Question, text: str, other: bool) -> str:
    """The value to store. Raises when the text can't be the answer."""
    if question.choices is not None and not other:
        value = _match(question.choices, text)
        if value is not None:
            return value
        code = CODE_NO_MATCHING_CHOICE
        if _picks_other(question.choices, text):
            code = CODE_OTHER_NEEDS_TEXT
        raise AnswerRefused(code, question.id)

    reason = _free_text_problem(text)
    if reason is not None:
        raise InvalidAnswer(reason)
    if question.choices is not None:
        named = _named(question.choices, _key(text))
        if named is not None:
            return named
    return text.strip()


def _picks_other(choices: list[dict[str, str]], text: str) -> bool:
    if not _is_text(text) or len(text) > MAX_ANSWER_CHARS:
        return False
    return _key(text) in (str(len(choices) + 1), _key(OTHER_LABEL))


def _match(choices: list[dict[str, str]], text: str) -> str | None:
    """The value of the one choice that ``text`` names, or ``None``.

    A position in the list comes first. Otherwise the text is matched against
    values and labels, and never picks between two choices: if both match, neither
    does.
    """
    if not _is_text(text) or len(text) > MAX_ANSWER_CHARS:
        return None
    typed = _key(text)
    if not typed:
        return None
    for number, choice in enumerate(choices, start=1):
        if typed == str(number):
            return choice["value"]
    # The position of "Other" comes before a value or label that is that number.
    if typed == str(len(choices) + 1):
        return None
    return _named(choices, typed)


def _named(choices: list[dict[str, str]], typed: str) -> str | None:
    """The value of the one choice with ``typed`` as its value or label."""
    matches = [
        choice["value"]
        for choice in choices
        if typed in _choice_keys(choice["value"], choice["label"])
    ]
    return matches[0] if len(matches) == 1 else None


def _choice_keys(value: str, label: str) -> set[str]:
    """The texts, besides its number, that name this choice."""
    return {_key(value), _key(label)}


def _key(text: str) -> str:
    """``text`` as compared: ignoring case, Unicode form and outer spaces."""
    # Casefolding can undo the normalisation, so it is done again.
    folded = unicodedata.normalize("NFKC", text).casefold()
    return unicodedata.normalize("NFKC", folded).strip()


def _is_text(value: object) -> bool:
    """Whether ``value`` is a string that can be stored (no lone surrogate)."""
    if not isinstance(value, str):
        return False
    try:
        value.encode()
    except UnicodeEncodeError:
        return False
    return True


def _free_text_problem(text: str) -> str | None:
    if not _is_text(text):
        return "not_text"
    if not text.strip():
        return "empty"
    if len(text) > MAX_ANSWER_CHARS:
        return "too_long"
    return None


def _check_source_and_prompt(source: str, prompt: str) -> None:
    if not (
        isinstance(source, str)
        and len(source) <= MAX_SOURCE_CHARS
        and re.fullmatch("[a-z_]+", source)
    ):
        raise InvalidQuestion("source")
    # Text that can't be stored counts as no prompt.
    if not _is_text(prompt) or not prompt.strip():
        raise InvalidQuestion("prompt_empty")
    if len(prompt) > MAX_PROMPT_CHARS:
        raise InvalidQuestion("prompt_too_long")


def _check_choices(choices: tuple[Choice, ...]) -> None:
    if not MIN_CHOICES <= len(choices) <= MAX_CHOICES:
        raise InvalidQuestion("choices_count")
    for choice in choices:
        for text in (choice.value, choice.label):
            if not (
                _is_text(text)
                and 1 <= len(text) <= MAX_CHOICE_CHARS
                and text == text.strip()
            ):
                raise InvalidQuestion("choice_text")
    if len({choice.value for choice in choices}) < len(choices):
        raise InvalidQuestion("duplicate_values")

    taken = {_key(OTHER_LABEL)}
    for choice in choices:
        keys = _choice_keys(choice.value, choice.label)
        if keys & taken:
            raise InvalidQuestion("ambiguous_choices")
        taken |= keys


def _expiry(now: datetime, timeout: timedelta | None) -> datetime | None:
    if timeout is None:
        return None
    if not (isinstance(timeout, timedelta) and timeout > timedelta(0)):
        raise InvalidQuestion("timeout")
    try:
        return now + timeout
    except OverflowError:
        raise InvalidQuestion("timeout") from None


def _check_default(
    default: str | None,
    choices: tuple[Choice, ...] | None,
    expires_at: datetime | None,
) -> None:
    if default is None:
        if expires_at is not None:
            raise InvalidQuestion("timeout_without_default")
        return
    if expires_at is None:
        raise InvalidQuestion("default_without_timeout")
    if choices is not None:
        if default not in [choice.value for choice in choices]:
            raise InvalidQuestion("default_not_a_choice")
    elif _free_text_problem(default) is not None or default != default.strip():
        raise InvalidQuestion("default_text")
