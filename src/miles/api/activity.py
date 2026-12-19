"""The activity history over HTTP: ``/api/activity``.

Entries can hold the owner's private notes. A URL carries only kinds, days and
ids, because the access log prints it, and no error repeats a sent value.
"""

import re
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Path, Query
from fastapi.responses import JSONResponse
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    model_validator,
)
from pydantic_core import PydanticCustomError

from miles.activity.entries import KINDS, NOTE_MAX_LENGTH, REASONS, clean_note
from miles.activity.errors import AlreadyAnswered, EntryNotFound, InvalidEntry
from miles.activity.reads import MAX_ID, read_entries
from miles.activity.reasons import set_reason
from miles.api.deps import EngineDep, SessionDep
from miles.api.errors import error_response, not_found
from miles.db.activity import ActivityEntry

router = APIRouter(prefix="/activity")

# [0-9], not \d, which also matches digits of other scripts.
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _parse_day(value: Any) -> date:
    if isinstance(value, str) and _DAY.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise PydanticCustomError("day_format", "This must be a real day, as YYYY-MM-DD.")


def _known_kind(value: str) -> str:
    if value not in KINDS:
        raise PydanticCustomError("unknown_kind", "This isn't a known kind of entry.")
    return value


# A plain date would also take timestamps such as "0", and datetimes.
Day = Annotated[date, BeforeValidator(_parse_day)]
Kind = Annotated[str, AfterValidator(_known_kind)]


class ItemResponse(BaseModel):
    type: str
    id: str


class EntryResponse(BaseModel):
    """One entry. Every field is always there, and null when it isn't set."""

    id: int
    kind: str
    day: date
    occurred_at: datetime | None
    logged_at: datetime
    item: ItemResponse | None
    gear: str | None
    reason: str | None
    note: str | None
    duration_seconds: int | None
    subsystem_uid: str | None


class EntriesResponse(BaseModel):
    entries: list[EntryResponse]
    """The last stored first."""

    next_before: int | None
    """The ``before`` of the next page, or null when there is none."""


def entry_response(entry: ActivityEntry) -> EntryResponse:
    """The answer for one stored entry. It needs its id, so flush or commit first."""
    item = None
    if entry.item_type is not None:
        item = ItemResponse(type=entry.item_type, id=entry.item_id)
    return EntryResponse(
        id=entry.id,
        kind=entry.kind,
        day=entry.day,
        occurred_at=entry.occurred_at,
        logged_at=entry.created_at,
        item=item,
        gear=entry.gear,
        reason=entry.reason,
        note=entry.note,
        duration_seconds=entry.duration_seconds,
        subsystem_uid=entry.subsystem_uid,
    )


@router.get("")
def get_entries(
    engine: EngineDep,
    kind: Annotated[list[Kind] | None, Query()] = None,
    first_day: Annotated[Day | None, Query(alias="from")] = None,
    last_day: Annotated[Day | None, Query(alias="to")] = None,
    before: Annotated[int | None, Query(ge=1, le=MAX_ID)] = None,
) -> EntriesResponse:
    page = read_entries(
        engine,
        kinds=kind,
        first_day=first_day,
        last_day=last_day,
        before_id=before,
    )
    return EntriesResponse(
        entries=[entry_response(entry) for entry in page.entries],
        next_before=page.next_before,
    )


def _known_reason(value: str) -> str:
    if value not in REASONS:
        raise PydanticCustomError("unknown_reason", "This isn't a known reason.")
    return value


def _checked_note(value: str) -> str | None:
    try:
        return clean_note(value)
    except InvalidEntry:
        pass
    raise PydanticCustomError(
        "invalid_note",
        f"The note must be at most {NOTE_MAX_LENGTH} characters, "
        "with none that can't be stored.",
    )


class ReasonRequest(BaseModel):
    """Why the owner did it: a reason, a note or both."""

    # An answer is given only once, so a misspelt field must not lose the note.
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, AfterValidator(_known_reason)] | None = None
    note: Annotated[str, AfterValidator(_checked_note)] | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> ReasonRequest:
        if self.reason is None and self.note is None:
            raise PydanticCustomError("no_answer", "Give a reason or a note.")
        return self


@router.post("/{entry_id}/reason", response_model=EntryResponse)
def post_reason(
    entry_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    body: ReasonRequest,
    session: SessionDep,
) -> EntryResponse | JSONResponse:
    try:
        entry = set_reason(session, entry_id, reason=body.reason, note=body.note)
    except EntryNotFound:
        # Before answering: the update that matched nothing holds the write lock.
        session.rollback()
        return not_found("There is no such activity entry.")
    except AlreadyAnswered:
        session.rollback()
        return error_response(
            409, "already_answered", "This entry already has a reason or a note."
        )
    # Built before the commit, which would make it read the entry again. If that
    # failed, the client would see an error for an answer it can't send twice.
    answer = entry_response(entry)
    session.commit()
    return answer
