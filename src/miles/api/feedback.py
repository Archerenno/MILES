"""Feedback notes over HTTP: ``/api/feedback`` (#329).

A note's text is private until it is sent. It travels only in JSON bodies. No
URL, log line, 422 answer or exception holds it, so no exception leaves a route:
the server would log its traceback, and a database error carries the text.

Sending makes a public GitHub issue, so it is a ``POST`` with a JSON body, which
another site's page can't send.
"""

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Path
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from miles.api.deps import EngineDep, GitHubDep
from miles.api.errors import error_response, not_found
from miles.feedback import notes

router = APIRouter(prefix="/feedback")

INVALID_NOTE = "invalid_note"
INTERNAL_ERROR = "internal_error"
# The largest id SQLite can hold.
MAX_ID = 2**63 - 1

_logger = logging.getLogger(__name__)


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewNote(_Body):
    text: str
    # The frontend's section id. Null when no section was open.
    section: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,40}$")] | None = None
    client_token: Annotated[str, Field(min_length=1, max_length=100)]


class EmptyBody(_Body):
    pass


class NoteOut(BaseModel):
    """A note. ``sent_at``, ``issue_number`` and ``issue_url`` are set together."""

    id: int
    text: str
    section: str | None
    created_at: datetime
    sent_at: datetime | None
    issue_number: int | None
    issue_url: str | None
    failure_code: str | None


class NotesOut(BaseModel):
    notes: list[NoteOut]
    """Newest first."""


def _out(note: notes.Note) -> NoteOut:
    return NoteOut.model_validate(note, from_attributes=True)


def _guarded[T](route: str, work: Callable[[], T]) -> T | JSONResponse:
    """Run ``work``, answering for every failure, so no traceback is logged."""
    try:
        return work()
    except notes.InvalidNote as error:
        return error_response(422, INVALID_NOTE, str(error))
    except notes.NoteNotFound:
        return not_found("There is no such note.")
    except Exception as error:
        # The class name only: the message can hold the note's text.
        _logger.error("%s failed: %s", route, type(error).__name__)
        return error_response(500, INTERNAL_ERROR, "MILES couldn't do that.")


@router.get("", response_model=NotesOut)
def get_notes(engine: EngineDep):
    return _guarded(
        "get_notes",
        lambda: NotesOut(notes=[_out(note) for note in notes.list_notes(engine)]),
    )


@router.post("", response_model=NoteOut)
def post_note(body: NewNote, engine: EngineDep):
    """Store a note. Nothing is sent."""
    return _guarded(
        "post_note",
        lambda: _out(
            notes.save_note(
                engine,
                body.text,
                section=body.section,
                client_token=body.client_token,
            )
        ),
    )


@router.post("/{note_id}/send", response_model=NoteOut)
def post_send(
    note_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    body: EmptyBody,
    engine: EngineDep,
    github: GitHubDep,
):
    """Make the note's issue. A 200 with a ``failure_code`` means it wasn't sent."""
    return _guarded("post_send", lambda: _out(notes.send_note(engine, github, note_id)))
