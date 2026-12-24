"""``/api/presession-items``: the checklist shown before a work block starts.

Item text is the owner's private words. It travels only in JSON bodies, a URL
carries only an id, and no exception leaves a route, because the server would log
its traceback, which can hold the text. Routes only call the service.
"""

import functools
import logging
from collections.abc import Callable
from contextlib import suppress
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Path
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from miles.api.commit import guarded_commit
from miles.api.deps import SessionDep
from miles.api.errors import (
    VALIDATION_DETAIL,
    VALIDATION_FAILED,
    ErrorItem,
    error_response,
    not_found,
)
from miles.db.timer import ITEM_TEXT_MAX
from miles.timer import items

INTERNAL_ERROR = "internal_error"
ITEMS_CHANGED = "presession_items_changed"
MAX_ID = 2**63 - 1
"""The largest id SQLite can store."""

# The error type and sentence for each ``InvalidItemText`` reason.
INVALID_TEXT = {
    items.BLANK: ("item_empty", "The item is empty."),
    items.TOO_LONG: (
        "item_too_long",
        f"The item is longer than {ITEM_TEXT_MAX} characters.",
    ),
    items.BROKEN_CHARACTER: ("broken_character", "The text holds a broken character."),
}

_logger = logging.getLogger(__name__)

router = APIRouter(prefix="/presession-items")


class _Model(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)


class _Body(_Model):
    model_config = ConfigDict(extra="forbid")


class TextBody(_Body):
    text: str


class OrderBody(_Body):
    ids: list[Annotated[int, Field(strict=True, ge=1, le=MAX_ID)]]
    """Every item's id, once, in the new order."""


class ItemOut(_Model):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str


class ItemsResponse(_Model):
    items: list[ItemOut]
    """In the order of display."""


class DeletedResponse(_Model):
    deleted: Literal[True]


ItemId = Annotated[int, Path(ge=1, le=MAX_ID)]


def _known_failure(error: Exception) -> JSONResponse | None:
    """The answer for a failure the service raises on purpose."""
    match error:
        case items.InvalidItemText() if error.reason in INVALID_TEXT:
            error_type, msg = INVALID_TEXT[error.reason]
            item = ErrorItem(loc=["text"], msg=msg, type=error_type)
            return error_response(422, VALIDATION_FAILED, VALIDATION_DETAIL, [item])
        case items.ItemNotFound():
            return not_found("No item has this id.")
        case items.ItemsChanged():
            return error_response(
                409, ITEMS_CHANGED, "The list has changed. Load it again."
            )
    return None


def _answers_failures[**P, R](route: Callable[P, R]) -> Callable[P, Any]:
    """Turn every exception into an answer. Use it on every route here."""

    @functools.wraps(route)
    def answer(*args: P.args, **kwargs: P.kwargs) -> Any:
        try:
            return route(*args, **kwargs)
        except Exception as error:
            known = _known_failure(error)
            failure = type(error).__name__
        # A refused change still holds the write lock.
        with suppress(Exception):
            kwargs["session"].rollback()
        if known is not None:
            return known
        # Logged outside the except block: there, a failing log handler would
        # print the exception too, and a database one holds the text.
        _logger.error("%s failed: %s", route.__name__, failure)
        return error_response(500, INTERNAL_ERROR, "Something went wrong. Try again.")

    return answer


def _items_response(stored: list[Any]) -> ItemsResponse:
    return ItemsResponse(items=[ItemOut.model_validate(item) for item in stored])


@router.get("", response_model=ItemsResponse)
@_answers_failures
def get_items(session: SessionDep) -> ItemsResponse:
    return _items_response(items.list_items(session))


@router.post("", response_model=ItemOut)
@_answers_failures
def post_item(body: TextBody, session: SessionDep) -> ItemOut:
    # Built before the commit, which expires the row.
    item = ItemOut.model_validate(items.add_item(session, body.text))
    guarded_commit(session)
    return item


@router.post("/order", response_model=ItemsResponse)
@_answers_failures
def post_order(body: OrderBody, session: SessionDep) -> ItemsResponse:
    stored = _items_response(items.reorder_items(session, body.ids))
    guarded_commit(session)
    return stored


@router.patch("/{item_id}", response_model=ItemOut)
@_answers_failures
def patch_item(item_id: ItemId, body: TextBody, session: SessionDep) -> ItemOut:
    item = ItemOut.model_validate(items.change_item(session, item_id, body.text))
    guarded_commit(session)
    return item


@router.delete("/{item_id}", response_model=DeletedResponse)
@_answers_failures
def delete_item(item_id: ItemId, session: SessionDep) -> DeletedResponse:
    items.delete_item(session, item_id)
    guarded_commit(session)
    return DeletedResponse(deleted=True)
