"""The MILES error body, and the handler that gives it to invalid requests.

Every error MILES itself answers with has this shape::

    {"detail": "<one sentence>", "code": "<snake_case>", "errors": [...]}

``errors`` is there only with status 422: one entry per problem, each holding
exactly ``loc``, ``msg`` and ``type``. ``loc`` is a path into the request's
JSON, with no leading ``body`` and no tagged-union tag. No part of an answer
repeats a value the client sent, because definitions are personal.
"""

from collections.abc import Mapping, Sequence
from typing import Any, get_args

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from pydantic_core.core_schema import ErrorType

from miles.systems.errors import SystemsError
from miles.tasks.errors import TaskError

NOT_FOUND = "not_found"
VALIDATION_FAILED = "validation_failed"
VALIDATION_DETAIL = "The request isn't valid."
INVALID_JSON_MSG = "The body isn't valid JSON."
FALLBACK_MSG = "This value isn't valid."

# Pydantic's own types whose message is built only from the model's limits and
# names, never from the input. Add one only with a test that sends a marker
# value and checks it isn't echoed.
SAFE_TYPES = frozenset(
    {
        "missing",
        "extra_forbidden",
        "string_type",
        "string_too_short",
        "string_too_long",
        "int_type",
        "int_parsing",
        "int_from_float",
        "float_type",
        "float_parsing",
        "bool_type",
        "bool_parsing",
        "list_type",
        "dict_type",
        "model_type",
        "model_attributes_type",
        "too_short",
        "too_long",
        "greater_than",
        "greater_than_equal",
        "less_than",
        "less_than_equal",
        "literal_error",
        "enum",
        "none_required",
        "union_tag_not_found",
    }
)

# Every type pydantic raises itself. A type outside this set was raised by
# MILES code as a ``PydanticCustomError`` with a fixed text, so it passes through.
PYDANTIC_TYPES = frozenset(get_args(ErrorType))


class ErrorItem(BaseModel):
    loc: list[str | int]
    msg: str
    type: str


class ErrorBody(BaseModel):
    detail: str
    code: str
    errors: list[ErrorItem] | None = None


def error_response(
    status_code: int,
    code: str,
    detail: str,
    errors: list[ErrorItem] | None = None,
) -> JSONResponse:
    """Answer with the MILES error body. ``errors`` is left out when not given."""
    body = ErrorBody(detail=detail, code=code, errors=errors)
    return JSONResponse(
        status_code=status_code, content=body.model_dump(exclude_none=True)
    )


def not_found(detail: str) -> JSONResponse:
    """Answer 404 with the MILES error body, for a thing that doesn't exist."""
    return error_response(404, NOT_FOUND, detail)


def clean_loc(loc: Sequence[str | int], body: Any, error_type: str) -> list[str | int]:
    """Turn FastAPI's ``loc`` into a path into the request's JSON.

    Errors outside the body (query, path, header) keep their whole ``loc``. For
    the body, the leading ``body`` and every tagged-union tag are removed. A
    tag is found by walking ``body``: it is a segment that isn't a key of the
    object it sits on, unless it's the last segment of a ``missing`` error. A
    segment that equals the object's ``kind`` is its tag even when the client
    also sent a key of that name, unless it's the last segment.
    """
    if not loc or loc[0] != "body":
        return list(loc)
    if error_type == "json_invalid":
        # FastAPI gives a character position, which isn't a path.
        return []
    rest = list(loc[1:])
    cleaned: list[str | int] = []
    current = body
    tagged = None
    for index, segment in enumerate(rest):
        last = index == len(rest) - 1
        if (
            not last
            and isinstance(current, Mapping)
            and current is not tagged
            and current.get("kind") == segment
        ):
            tagged = current
            continue
        if isinstance(current, Mapping) and segment in current:
            cleaned.append(segment)
            current = current[segment]
        elif (
            isinstance(current, list)
            and isinstance(segment, int)
            and not isinstance(segment, bool)
            and 0 <= segment < len(current)
        ):
            cleaned.append(segment)
            current = current[segment]
        elif isinstance(current, Mapping) and not (last and error_type == "missing"):
            continue  # a tag: drop it and stay on the same object
        else:
            cleaned.extend(rest[index:])
            break
    return cleaned


def clean_msg(error: Mapping[str, Any]) -> str:
    """Return a message for one error that never quotes the input."""
    error_type = error["type"]
    if error_type == "json_invalid":
        return INVALID_JSON_MSG
    if error_type in SAFE_TYPES:
        return str(error["msg"])
    if error_type in PYDANTIC_TYPES:
        return FALLBACK_MSG
    return str(error["msg"])


def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Reads only loc, type and msg from each entry; never input, ctx or url.
    # Plain def: no I/O, and Starlette runs it in the thread pool.
    items = [
        ErrorItem(
            loc=clean_loc(entry["loc"], exc.body, entry["type"]),
            msg=clean_msg(entry),
            type=entry["type"],
        )
        for entry in exc.errors()
    ]
    return error_response(422, VALIDATION_FAILED, VALIDATION_DETAIL, items)


def _systems_error(request: Request, exc: SystemsError) -> JSONResponse:
    items = [
        ErrorItem(loc=list(error.loc), msg=error.msg, type=error.type)
        for error in exc.errors
    ]
    return error_response(exc.status, exc.code, exc.detail, items or None)


def _task_error(request: Request, exc: TaskError) -> JSONResponse:
    return error_response(exc.status, exc.code, exc.detail)


def install_error_handlers(app: FastAPI) -> None:
    """Give invalid requests and the services' refusals the MILES body."""
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(SystemsError, _systems_error)
    app.add_exception_handler(TaskError, _task_error)
