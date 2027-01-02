"""``/api/design``: ask questions about a goal, draft a system and save it.

The questions and draft routes can each make a paid Claude call; save makes
none and is the only one that writes a file. Routes here only validate and map;
the rest is in :mod:`miles.ai.design`.

Goals and drafts are the owner's private words. They travel only in JSON bodies,
and no exception leaves a route, because the server would log its traceback.
"""

import functools
import logging
from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

from miles.ai import design
from miles.ai.conversation import (
    AI_FAILURE_CODES,
    CODE_BUDGET_HARD_STOP,
    CODE_INTERNAL_ERROR,
    CODE_NO_API_KEY,
)
from miles.ai.service import AIUnavailable, BudgetRefused, NoApiKey
from miles.api.deps import AIServiceDep, EngineDep, SettingsDep
from miles.api.errors import error_response

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/design")

_DESIGN_DETAILS = {
    design.CODE_CUT_OFF: "The reply was cut off, so none of it is shown.",
    design.CODE_REFUSED: "Claude refused the request.",
    design.CODE_BAD_REPLY: "Claude's reply couldn't be used.",
    design.CODE_NOT_SAVED: "The system couldn't be saved.",
}


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    @field_validator("*", mode="before")
    @classmethod
    def _check_characters(cls, value: Any) -> Any:
        # Half of a surrogate pair can't be sent or written, and the error that
        # doing so raises holds the whole text.
        if isinstance(value, str) and any(
            0xD800 <= ord(char) <= 0xDFFF for char in value
        ):
            raise PydanticCustomError(
                "lone_surrogate", "The text holds a broken character."
            )
        return value


def _not_blank(value: str) -> str:
    if not value.strip():
        raise PydanticCustomError("text_empty", "The text is empty.")
    return value


_Goal = Annotated[str, Field(max_length=design.MAX_GOAL_CHARS)]
_DraftText = Annotated[str, Field(max_length=design.MAX_DRAFT_CHARS)]


class QuestionsBody(_Body):
    goal: _Goal

    _goal = field_validator("goal")(_not_blank)


class Answer(_Body):
    question: Annotated[str, Field(max_length=design.MAX_QUESTION_CHARS)]
    answer: Annotated[str, Field(max_length=design.MAX_ANSWER_CHARS)]


class DraftBody(_Body):
    goal: _Goal
    answers: Annotated[list[Answer], Field(max_length=design.MAX_QUESTIONS)] = []

    draft: _DraftText | None = None
    """With ``change``, asks for a revision."""

    change: _Goal | None = None

    _texts = field_validator("goal", "change")(
        lambda value: None if value is None else _not_blank(value)
    )

    @model_validator(mode="after")
    def _check_revision(self) -> DraftBody:
        if (self.draft is None) != (self.change is None):
            raise PydanticCustomError(
                "revision_incomplete", "A revision needs the draft and the change."
            )
        return self


class SaveBody(_Body):
    text: _DraftText

    _text = field_validator("text")(_not_blank)


class QuestionResponse(BaseModel):
    question: str
    suggestions: list[str]


class QuestionsResponse(BaseModel):
    questions: list[QuestionResponse]


class DraftResponse(BaseModel):
    draft: str
    downgraded: bool
    """Haiku wrote it, because the budget is past the cap."""


class SavedResponse(BaseModel):
    file_name: str


def _failure(error: Exception) -> JSONResponse | None:
    match error:
        case design.DesignFailed():
            status = 409 if error.code == design.CODE_NOT_SAVED else 502
            return error_response(status, error.code, _DESIGN_DETAILS[error.code])
        case NoApiKey():
            return error_response(409, CODE_NO_API_KEY, "No Claude API key is set.")
        case BudgetRefused():
            return error_response(
                409, CODE_BUDGET_HARD_STOP, "This month's Claude budget is used up."
            )
        case AIUnavailable():
            code = AI_FAILURE_CODES[error.category]
            return error_response(502, code, "Claude couldn't answer.")
    return None


def _answers_failures[**P, T](route: Callable[P, T]) -> Callable[P, T | JSONResponse]:
    """Turn every exception into an answer. Use it on every route here."""

    @functools.wraps(route)
    def answer(*args: P.args, **kwargs: P.kwargs) -> T | JSONResponse:
        try:
            return route(*args, **kwargs)
        except Exception as error:
            known = _failure(error)
            if known is not None:
                return known
            # The class name only: never the error, its text or its traceback.
            logger.error("%s failed: %s", route.__name__, type(error).__name__)
            return error_response(
                500, CODE_INTERNAL_ERROR, "Something went wrong. Try again."
            )

    return answer


@router.post("/questions")
@_answers_failures
def post_questions(
    body: QuestionsBody, settings: SettingsDep, engine: EngineDep, ai: AIServiceDep
) -> QuestionsResponse:
    questions = design.ask_questions(settings, engine, ai, body.goal)
    return QuestionsResponse(
        questions=[
            QuestionResponse(question=q.question, suggestions=list(q.suggestions))
            for q in questions
        ]
    )


@router.post("/draft")
@_answers_failures
def post_draft(
    body: DraftBody, settings: SettingsDep, engine: EngineDep, ai: AIServiceDep
) -> DraftResponse:
    draft = design.write_draft(
        settings,
        engine,
        ai,
        body.goal,
        [(a.question, a.answer) for a in body.answers],
        draft=body.draft,
        change=body.change,
    )
    return DraftResponse(draft=draft.text, downgraded=draft.downgraded)


@router.post("/save")
@_answers_failures
def post_save(body: SaveBody, settings: SettingsDep) -> SavedResponse:
    return SavedResponse(file_name=design.save_design(settings, body.text))
