"""The questions MILES asks the owner, over HTTP: ``/api/questions``.

Lists and reads questions, and stores the owner's answer. No route raises,
cancels, edits or deletes one. Choices are matched in :mod:`miles.ai.ask`, by
code; nothing here can reach Claude, and no key is needed.

The ``choices`` of a choice question end with "Other", which MILES adds. An answer
that only picks it is refused with ``other_needs_text``; the owner's own words are
then sent with ``other`` true. ``matched_choice`` is null for such an answer.

Questions and answers are the owner's private words. They travel only in JSON
bodies: a URL carries an id, a time or ``pending``, because the access log
prints it. No log line, 422 answer or exception may hold them, so no exception
leaves a route: the server would log its traceback.
"""

import logging
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from functools import wraps
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Path, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator
from pydantic_core import PydanticCustomError
from sqlalchemy.exc import OperationalError

from miles.ai.ask import (
    CODE_ALREADY_RESOLVED,
    CODE_NO_MATCHING_CHOICE,
    CODE_OTHER_NEEDS_TEXT,
    MAX_ANSWER_CHARS,
    OTHER_LABEL,
    AnswerRefused,
    InvalidAnswer,
    QuestionNotFound,
    answer_question,
    own_words,
    pending_questions,
    questions_since,
    read_question,
)
from miles.api.deps import EngineDep
from miles.api.errors import (
    VALIDATION_DETAIL,
    VALIDATION_FAILED,
    ErrorBody,
    ErrorItem,
    error_response,
    not_found,
)
from miles.db.question import Question

DATABASE_BUSY = "database_busy"
INTERNAL_ERROR = "internal_error"

MAX_ID = 2**63 - 1
"""The largest id SQLite can store."""

MAX_LISTED = 200
"""Most questions a ``since`` list holds. Questions are never deleted."""

EARLIEST = datetime(2000, 1, 1, tzinfo=UTC)
LATEST = datetime(2100, 1, 1, tzinfo=UTC)
"""The bounds of ``since``. A time near year 1 or 9999 can't be turned into UTC."""

_EMPTY = ("answer_empty", "The answer is empty.")
_BROKEN = ("lone_surrogate", "The text holds a broken character.")

# One entry for each AnswerRefused.code and each InvalidAnswer.reason. A test
# fails if the ask service gains one that isn't here.
REFUSALS = {
    CODE_ALREADY_RESOLVED: "This question already has an outcome.",
    CODE_NO_MATCHING_CHOICE: "That isn't one of the choices.",
    CODE_OTHER_NEEDS_TEXT: "Write your own answer for Other.",
}
INVALID_ANSWERS = {
    "empty": _EMPTY,
    "too_long": (
        "answer_too_long",
        f"The answer is longer than {MAX_ANSWER_CHARS} characters.",
    ),
    "not_text": _BROKEN,
}

_logger = logging.getLogger(__name__)

router = APIRouter(prefix="/questions")


class _Model(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)


class ChoiceOut(_Model):
    number: int
    """The position in the list, from 1."""

    value: str
    label: str


class QuestionOut(_Model):
    """One question. Every field is always there, and null when it isn't set."""

    id: int
    source: str
    prompt: str
    kind: Literal["choice", "free_text"]
    choices: list[ChoiceOut] | None
    default_value: str | None
    expires_at: datetime | None
    status: Literal["pending", "answered", "timed_out"]
    answer_value: str | None
    answer_text: str | None
    """What the owner typed. Null after a timeout."""

    answered_by: Literal["owner", "default"] | None
    resolved_at: datetime | None
    created_at: datetime
    matched_choice: ChoiceOut | None
    """The choice that is the outcome, so the owner can see a wrong match."""


class QuestionList(_Model):
    questions: list[QuestionOut]
    """Oldest first."""

    truncated: bool
    """Whether older questions were left out."""


class NoMatchingChoiceBody(ErrorBody):
    """The MILES error body, with the choices the owner can pick from."""

    model_config = ConfigDict(hide_input_in_errors=True)

    choices: list[ChoiceOut]


class AnswerBody(_Model):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=MAX_ANSWER_CHARS)
    other: bool = Field(default=False, strict=True)
    """Whether ``text`` is the owner's own answer, after picking "Other"."""

    @field_validator("text", mode="before")
    @classmethod
    def _no_lone_surrogate(cls, value: Any) -> Any:
        if isinstance(value, str) and any(0xD800 <= ord(c) <= 0xDFFF for c in value):
            raise PydanticCustomError(*_BROKEN)
        return value

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise PydanticCustomError(*_EMPTY)
        return value


def _parse_since(value: Any) -> datetime:
    # Not pydantic's own parser, which also takes numbers and plain dates.
    try:
        since = datetime.fromisoformat(value)
    except TypeError, ValueError:
        since = None
    if since is None or since.utcoffset() is None:
        raise PydanticCustomError(
            "time_format", "This must be a time with a time zone, as ISO 8601."
        )
    if not EARLIEST <= since <= LATEST:
        raise PydanticCustomError(
            "time_range", "This must be a time from 2000 to the start of 2100."
        )
    return since.astimezone(UTC)


Since = Annotated[datetime, BeforeValidator(_parse_since)]
QuestionId = Annotated[int, Path(ge=1, le=MAX_ID)]


def _choices_out(question: Question) -> list[ChoiceOut] | None:
    if question.choices is None:
        return None
    other = {"value": OTHER_LABEL, "label": OTHER_LABEL}
    return [
        ChoiceOut(number=number, value=choice["value"], label=choice["label"])
        for number, choice in enumerate([*question.choices, other], start=1)
    ]


def _question_out(question: Question) -> QuestionOut:
    choices = _choices_out(question)
    matched = []
    # Own words may read "Other", so they are never compared with that choice.
    if own_words(question) is None:
        matched = [c for c in choices or [] if c.value == question.answer_value]
    return QuestionOut(
        id=question.id,
        source=question.source,
        prompt=question.prompt,
        kind=question.kind,
        choices=choices,
        default_value=question.default_value,
        expires_at=question.expires_at,
        status=question.status,
        answer_value=question.answer_value,
        answer_text=question.answer_text,
        answered_by=question.answered_by,
        resolved_at=question.resolved_at,
        created_at=question.created_at,
        # Values are unique within a question.
        matched_choice=matched[0] if matched else None,
    )


def _invalid(loc: list[str | int], error_type: str, msg: str) -> JSONResponse:
    item = ErrorItem(loc=loc, msg=msg, type=error_type)
    return error_response(422, VALIDATION_FAILED, VALIDATION_DETAIL, [item])


def _is_busy(error: Exception) -> bool:
    """Whether SQLite gave up waiting for another connection's lock."""
    if not isinstance(error, OperationalError):
        return False
    code = getattr(error.orig, "sqlite_errorcode", None)
    # The low byte is the primary code; the rest says which kind of busy it was.
    return code is not None and code & 0xFF in (
        sqlite3.SQLITE_BUSY,
        sqlite3.SQLITE_LOCKED,
    )


def _service_failure(error: Exception) -> JSONResponse | None:
    """The answer for one of the ask service's own failures, or ``None``."""
    if isinstance(error, QuestionNotFound):
        return not_found("No question has this id.")
    if isinstance(error, AnswerRefused) and error.code in REFUSALS:
        return error_response(409, error.code, REFUSALS[error.code])
    if isinstance(error, InvalidAnswer) and error.reason in INVALID_ANSWERS:
        return _invalid(["text"], *INVALID_ANSWERS[error.reason])
    return None


def _answers_every_failure[**P, R](route: Callable[P, R]) -> Callable[P, Any]:
    """Turn every exception into an HTTP answer, so none leaves the route."""

    @wraps(route)
    def safe(*args: P.args, **kwargs: P.kwargs) -> Any:
        try:
            return route(*args, **kwargs)
        except Exception as error:
            answer = _service_failure(error)
            if answer is not None:
                return answer
            busy = _is_busy(error)
            failure = type(error).__name__
        # Logged outside the except block: there, a failing log handler would
        # print the exception too, and a database one holds private text.
        _logger.warning("%s failed: %s", route.__name__, failure)
        if busy:
            return error_response(
                503, DATABASE_BUSY, "The database is busy. Try again."
            )
        return error_response(500, INTERNAL_ERROR, "Something went wrong. Try again.")

    return safe


@router.get("", response_model=QuestionList)
@_answers_every_failure
def list_questions(
    request: Request,
    engine: EngineDep,
    status: Annotated[Literal["pending"] | None, Query()] = None,
    since: Annotated[Since | None, Query()] = None,
) -> QuestionList | JSONResponse:
    for name in ("status", "since"):
        # FastAPI would silently use the last one.
        if len(request.query_params.getlist(name)) > 1:
            return _invalid(["query", name], "repeated", "Give this only once.")
    if (status is None) == (since is None):
        return _invalid(
            ["query"], "filter_required", "Give either status or since, not both."
        )
    if since is None:
        questions, truncated = pending_questions(engine), False
    else:
        # One more than is shown, to know whether any was left out.
        questions = questions_since(engine, since, limit=MAX_LISTED + 1)
        truncated = len(questions) > MAX_LISTED
        questions = questions[-MAX_LISTED:]
    return QuestionList(
        questions=[_question_out(question) for question in questions],
        truncated=truncated,
    )


@router.get("/{question_id}", response_model=QuestionOut)
@_answers_every_failure
def get_question(question_id: QuestionId, engine: EngineDep) -> QuestionOut:
    return _question_out(read_question(engine, question_id))


@router.post("/{question_id}/answer", response_model=QuestionOut)
@_answers_every_failure
def post_answer(
    question_id: QuestionId, body: AnswerBody, engine: EngineDep
) -> QuestionOut | JSONResponse:
    try:
        answered = answer_question(engine, question_id, body.text, other=body.other)
        return _question_out(answered)
    except AnswerRefused as refusal:
        if refusal.code != CODE_NO_MATCHING_CHOICE:
            raise
    return _no_matching_choice(read_question(engine, question_id))


def _no_matching_choice(question: Question) -> JSONResponse:
    """The refusal, with the choices. ``question`` was read after the refusal."""
    if question.status != "pending":
        raise AnswerRefused(CODE_ALREADY_RESOLVED, question.id)
    choices = _choices_out(question)
    if choices is None:
        raise RuntimeError("a question without choices can't refuse a choice")
    body = NoMatchingChoiceBody(
        detail=REFUSALS[CODE_NO_MATCHING_CHOICE],
        code=CODE_NO_MATCHING_CHOICE,
        choices=choices,
    )
    return JSONResponse(status_code=409, content=body.model_dump(exclude_none=True))
