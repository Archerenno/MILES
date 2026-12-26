"""The one error the systems service raises on purpose.

Every text here is fixed and quotes no value, because names and descriptions are
personal and the error is sent to the client.
"""

from collections.abc import Sequence
from dataclasses import dataclass

NOT_FOUND = "not_found"
STALE_WRITE = "stale_write"
ARCHIVED = "archived"
SYSTEM_IS_ACTIVE = "system_is_active"
NOT_TOP_LEVEL = "not_top_level"
VALIDATION_FAILED = "validation_failed"


@dataclass(frozen=True)
class FieldError:
    """One wrong value. ``loc`` is its path in the request's JSON."""

    loc: tuple[str | int, ...]
    msg: str
    type: str


class SystemsError(Exception):
    """A refused request, with the HTTP status and ``code`` that answer it."""

    def __init__(
        self,
        status: int,
        code: str,
        detail: str,
        errors: Sequence[FieldError] = (),
    ) -> None:
        super().__init__(f"{code}: {detail}")
        self.status = status
        self.code = code
        self.detail = detail
        self.errors = tuple(errors)


def not_found() -> SystemsError:
    return SystemsError(404, NOT_FOUND, "No system has this id.")


def stale_write() -> SystemsError:
    return SystemsError(409, STALE_WRITE, "This changed elsewhere. Load it again.")


def archived() -> SystemsError:
    return SystemsError(409, ARCHIVED, "This system is archived.")


def system_is_active() -> SystemsError:
    return SystemsError(
        409, SYSTEM_IS_ACTIVE, "The active time system can't be archived."
    )


def not_top_level() -> SystemsError:
    return SystemsError(409, NOT_TOP_LEVEL, "This needs a top-level system.")


def validation_failed(errors: Sequence[FieldError]) -> SystemsError:
    return SystemsError(422, VALIDATION_FAILED, "The request isn't valid.", errors)
