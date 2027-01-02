"""``/api/chat``: talk to MILES, read the conversation, clear it and delete it.

The send and retry routes are the only ones that can make a paid Claude call.
``/park`` writes the journal with plain code.
Routes here only validate and map; the rest is in :mod:`miles.ai.conversation`.

Messages are the owner's private words. They travel only in JSON bodies, and no
exception leaves a route, because the server would log its traceback, which can
hold them. No route takes a session, so none is open while Claude answers.
"""

import functools
import logging
from collections.abc import Callable
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Path, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_core import PydanticCustomError

from miles.ai import conversation, journal
from miles.ai.budget import budget_status
from miles.ai.conversation import (
    CODE_BUDGET_HARD_STOP,
    CODE_INTERNAL_ERROR,
    CODE_NO_API_KEY,
    CODE_REPLY_IN_PROGRESS,
    MAX_CLIENT_TOKEN_CHARS,
    MAX_MESSAGE_CHARS,
    PAGE_SIZE,
    ConversationNotFound,
    InvalidMessage,
    MessageNotFound,
    MessagePage,
    SendRefused,
    SendResult,
)
from miles.ai.documents import load_system_document
from miles.ai.journal import ParkRefused
from miles.api.ai import BudgetResponse, budget_response
from miles.api.deps import AIServiceDep, EngineDep, SettingsDep
from miles.api.errors import (
    VALIDATION_DETAIL,
    VALIDATION_FAILED,
    ErrorItem,
    error_response,
    not_found,
)
from miles.db import base

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat")

MAX_ID = 2**63 - 1
"""The largest integer SQLite stores."""

FailureCode = Literal[
    "no_api_key",
    "budget_hard_stop",
    "interrupted",
    "internal_error",
    "ai_auth_failed",
    "ai_rate_limited",
    "ai_unreachable",
    "ai_rejected",
]
"""Every code that can be stored on a message (a test compares the two lists)."""

REFUSALS = {
    CODE_NO_API_KEY: "No Claude API key is set.",
    CODE_BUDGET_HARD_STOP: "This month's Claude budget is used up.",
    CODE_REPLY_IN_PROGRESS: "MILES is still answering.",
}
"""The sentence for each ``SendRefused`` code. All of them answer 409."""

EMPTY_MESSAGE = ("message_empty", "The message is empty.")
INVALID_MESSAGES = {
    "empty": EMPTY_MESSAGE,
    "too_long": (
        "message_too_long",
        f"The message is longer than {MAX_MESSAGE_CHARS} characters.",
    ),
}
"""The error type and sentence for each ``InvalidMessage`` reason."""


class _Model(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)


class _Body(_Model):
    model_config = ConfigDict(extra="forbid")


class _TextBody(_Body):
    """A body holding what the owner typed."""

    text: Annotated[str, Field(min_length=1, max_length=MAX_MESSAGE_CHARS)]

    @field_validator("text", "client_token", mode="before", check_fields=False)
    @classmethod
    def _check_characters(cls, value: Any) -> Any:
        # Half of a surrogate pair (a broken emoji) can't be stored, and the error
        # that storing it raises holds the whole text.
        if isinstance(value, str) and any(
            0xD800 <= ord(char) <= 0xDFFF for char in value
        ):
            raise PydanticCustomError(
                "lone_surrogate", "The text holds a broken character."
            )
        return value

    @field_validator("text")
    @classmethod
    def _check_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise PydanticCustomError(*EMPTY_MESSAGE)
        return value


class SendBody(_TextBody):
    client_token: Annotated[str, Field(min_length=1, max_length=MAX_CLIENT_TOKEN_CHARS)]
    """Made by the client for each message. Repeating it never pays twice."""


class ParkBody(_TextBody):
    """The whole ``/park`` message."""


class ParkResponse(_Model):
    task: str
    reason: str
    parked: date
    comes_back: date


class RetryBody(_Body):
    """An empty object. Requiring JSON keeps a plain cross-site form post out."""


class ClearBody(_Body):
    """An empty object, as for :class:`RetryBody`."""


class ChatMessage(_Model):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    role: Literal["owner", "miles"]
    text: str
    created_at: datetime

    # Owner messages only.
    reply_status: Literal["pending", "answered", "failed"] | None
    failure_code: FailureCode | None

    # MILES messages only.
    reply_to_id: int | None
    advisory: bool | None
    outcome: Literal["ok", "truncated", "refused"] | None
    context_headings: list[str] | None
    skipped_files: list[str] | None


class MessagesResponse(_Model):
    conversation_id: int | None
    """``null`` when there is no conversation yet."""

    messages: list[ChatMessage]
    """Oldest first."""

    older_before: int | None
    """Pass as ``before`` to read the page before this one."""


class SendResponse(_Model):
    owner_message: ChatMessage
    reply: ChatMessage | None
    failure_code: FailureCode | None
    budget: BudgetResponse


class StatusResponse(_Model):
    ai: Literal["ready", "no_key", "bad_key"]
    """``bad_key``: a key is set but malformed. Neither says anything about it."""

    document: Literal[
        "loaded", "missing", "empty", "unreadable", "too_large", "unsafe_location"
    ]
    budget: BudgetResponse


class ClearedResponse(_Model):
    cleared: Literal[True]


class DeletedResponse(_Model):
    deleted: Literal[True]


def _known_failure(error: Exception) -> JSONResponse | None:
    """The answer for a failure the service raises on purpose."""
    match error:
        case SendRefused() if error.code in REFUSALS:
            return error_response(409, error.code, REFUSALS[error.code])
        case InvalidMessage() if error.reason in INVALID_MESSAGES:
            error_type, msg = INVALID_MESSAGES[error.reason]
            item = ErrorItem(loc=["text"], msg=msg, type=error_type)
            return error_response(422, VALIDATION_FAILED, VALIDATION_DETAIL, [item])
        case MessageNotFound():
            return not_found("No message has this id.")
        case ConversationNotFound():
            return not_found("No conversation has this id.")
        case ParkRefused() if error.code in journal.REFUSALS:
            return error_response(409, error.code, journal.REFUSALS[error.code])
    return None


def _answers_failures[**P, T](route: Callable[P, T]) -> Callable[P, T | JSONResponse]:
    """Turn every exception into an answer. Use it on every route here.

    An exception that leaves a route is logged with its traceback, whatever
    handlers the app has, and the text of some errors is the message itself.
    """

    @functools.wraps(route)
    def answer(*args: P.args, **kwargs: P.kwargs) -> T | JSONResponse:
        try:
            return route(*args, **kwargs)
        except Exception as error:
            known = _known_failure(error)
            if known is not None:
                return known
            # The class name only: never the error, its text or its traceback.
            logger.error("%s failed: %s", route.__name__, type(error).__name__)
            return error_response(
                500, CODE_INTERNAL_ERROR, "Something went wrong. Try again."
            )

    return answer


def _messages_response(conversation_id: int, page: MessagePage) -> MessagesResponse:
    return MessagesResponse(
        conversation_id=conversation_id,
        messages=[ChatMessage.model_validate(message) for message in page.messages],
        older_before=page.older_before,
    )


def _send_response(result: SendResult) -> SendResponse:
    reply = result.reply
    return SendResponse(
        owner_message=ChatMessage.model_validate(result.owner_message),
        reply=None if reply is None else ChatMessage.model_validate(reply),
        failure_code=result.failure_code,
        budget=budget_response(result.budget),
    )


@router.get("/status")
@_answers_failures
def get_status(
    settings: SettingsDep, engine: EngineDep, ai: AIServiceDep
) -> StatusResponse:
    state: Literal["ready", "no_key", "bad_key"] = "ready"
    if not ai.has_client:
        state = "bad_key" if ai.key_unusable else "no_key"
    return StatusResponse(
        ai=state,
        document=load_system_document(settings).state.value,
        budget=budget_response(budget_status(settings, engine)),
    )


@router.post("/conversations")
@_answers_failures
def post_conversation(body: ClearBody, engine: EngineDep) -> ClearedResponse:
    """Clear the chat: the next message starts a new conversation."""
    conversation.clear_conversation(engine)
    return ClearedResponse(cleared=True)


@router.get("/conversations/current")
@_answers_failures
def get_current_conversation(engine: EngineDep) -> MessagesResponse:
    empty = MessagesResponse(conversation_id=None, messages=[], older_before=None)
    conversation_id = conversation.current_conversation_id(engine)
    if conversation_id is None:
        return empty
    try:
        page = conversation.read_messages(engine, conversation_id)
    except ConversationNotFound:  # Deleted since the line above.
        return empty
    return _messages_response(conversation_id, page)


@router.get("/conversations/{conversation_id}/messages")
@_answers_failures
def get_messages(
    engine: EngineDep,
    conversation_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    before: Annotated[int | None, Query(ge=1, le=MAX_ID)] = None,
    limit: Annotated[int, Query(ge=1, le=PAGE_SIZE)] = PAGE_SIZE,
) -> MessagesResponse:
    page = conversation.read_messages(
        engine, conversation_id, before=before, limit=limit
    )
    return _messages_response(conversation_id, page)


@router.post("/messages")
@_answers_failures
def post_message(
    body: SendBody, settings: SettingsDep, engine: EngineDep, ai: AIServiceDep
) -> SendResponse:
    return _send_response(
        conversation.send_message(
            settings, engine, ai, body.text, client_token=body.client_token
        )
    )


@router.post("/park")
@_answers_failures
def post_park(body: ParkBody, settings: SettingsDep) -> ParkResponse:
    """Park a task in the journal. No key, budget or Claude call is involved."""
    today = base.utc_now().astimezone().date()
    parked = journal.park(settings, body.text, today)
    return ParkResponse.model_validate(parked, from_attributes=True)


@router.post("/messages/{message_id}/retry")
@_answers_failures
def post_retry(
    message_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    body: RetryBody,
    settings: SettingsDep,
    engine: EngineDep,
    ai: AIServiceDep,
) -> SendResponse:
    return _send_response(conversation.retry_message(settings, engine, ai, message_id))


@router.delete("/conversations/{conversation_id}")
@_answers_failures
def delete_conversation(
    engine: EngineDep, conversation_id: Annotated[int, Path(ge=1, le=MAX_ID)]
) -> DeletedResponse:
    conversation.delete_conversation(engine, conversation_id)
    return DeletedResponse(deleted=True)
