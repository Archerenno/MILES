"""Saving, listing and sending feedback notes.

A note is stored before anything is sent, and each note becomes at most one
issue:

- only one send runs at a time, and a sent note is returned as it is;
- ``attempted_at`` is committed before the call that creates the issue;
- a note with ``attempted_at`` is looked for on GitHub first, because the reply
  may have been lost after the issue was made.

This holds within one MILES process. Nothing here logs, and no error holds a
note's text. A database error carries it in ``params``, so never log one.
"""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo

from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from miles.db import base
from miles.db.feedback import FeedbackNote
from miles.feedback.github import GitHub, GitHubError, issue_url

MAX_TEXT = 10_000
# GitHub's limit.
MAX_TITLE = 256
# How far before the first attempt to look, in case the two clocks differ.
LOOK_BACK = timedelta(days=1)

# One send at a time, shared by every caller in the process.
_sending = threading.Lock()


class InvalidNote(ValueError):
    """The text can't be a note. The message never holds it."""


class NoteNotFound(Exception):
    """There is no note with this id."""


@dataclass(frozen=True)
class Note:
    """A stored note. Its ``repr`` shows the text, so never log one."""

    id: int
    text: str
    section: str | None
    created_at: datetime
    sent_at: datetime | None
    issue_number: int | None
    issue_url: str | None
    failure_code: str | None


def compose(text: str, section: str | None, day: date) -> tuple[str, str]:
    """The issue's title and body: the note, the open section and the date."""
    first, _, rest = text.partition("\n")
    title = first.rstrip()
    if len(title) > MAX_TITLE:
        # Too long for a title: the body then keeps every word.
        title, rest = title[: MAX_TITLE - 1] + "…", text
    footer = f"Section: {section or 'none'}\nDate: {day.isoformat()}"
    rest = rest.strip("\n")
    return title, f"{rest}\n\n{footer}" if rest.strip() else footer


def save_note(
    engine: Engine,
    text: str,
    *,
    section: str | None,
    client_token: str,
    zone: tzinfo | None = None,
) -> Note:
    """Store a note without sending it.

    A ``client_token`` seen before returns the note stored with it. ``zone`` is
    for tests; leave it out for the computer's own.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise InvalidNote("The note is empty.")
    if len(text) > MAX_TEXT:
        raise InvalidNote(f"A note can be at most {MAX_TEXT:,} characters.")
    if "\x00" in text or any("\ud800" <= char <= "\udfff" for char in text):
        raise InvalidNote("The note holds a character that can't be stored.")

    now = base.utc_now()
    try:
        with _session(engine) as session:
            row = _by_token(session, client_token)
            if row is None:
                row = FeedbackNote(
                    text=text,
                    section=section,
                    day=now.astimezone(zone).date(),
                    client_token=client_token,
                )
                session.add(row)
                session.commit()
            return _note(row)
    except IntegrityError:
        pass  # Another request stored this token between the read and the insert.
    with _session(engine) as session:
        return _note(_by_token(session, client_token))


def list_notes(engine: Engine) -> list[Note]:
    """Every note, newest first."""
    with _session(engine) as session:
        rows = session.exec(select(FeedbackNote).order_by(col(FeedbackNote.id).desc()))
        return [_note(row) for row in rows]


def send_note(engine: Engine, github: GitHub, note_id: int) -> Note:
    """Make the note's issue, unless it has one.

    A failure to reach GitHub is stored on the returned note as
    ``failure_code``. No session is open while ``gh`` runs.
    """
    with _sending:
        with _session(engine) as session:
            row = session.get(FeedbackNote, note_id)
            if row is None:
                raise NoteNotFound(note_id)
            if row.issue_number is not None:
                return _note(row)
            taken = set(
                session.exec(
                    select(FeedbackNote.issue_number).where(
                        col(FeedbackNote.issue_number).is_not(None)
                    )
                )
            )

        title, body = compose(row.text, row.section, row.day)
        try:
            number = None
            if row.attempted_at is not None:
                number = github.find_issue(
                    title, body, since=row.attempted_at - LOOK_BACK, taken=taken
                )
            if number is None:
                github.ensure_label()
                if row.attempted_at is None:
                    _update(engine, note_id, attempted_at=base.utc_now())
                number = github.create_issue(title, body)
        except GitHubError as error:
            return _update(engine, note_id, failure_code=error.code)
        return _update(
            engine,
            note_id,
            issue_number=number,
            sent_at=base.utc_now(),
            failure_code=None,
        )


@contextmanager
def _session(engine: Engine) -> Iterator[Session]:
    # A row stays readable after its commit, with the session closed.
    with Session(engine, expire_on_commit=False) as session:
        yield session


def _by_token(session: Session, client_token: str) -> FeedbackNote | None:
    query = select(FeedbackNote).where(FeedbackNote.client_token == client_token)
    return session.exec(query).first()


def _update(engine: Engine, note_id: int, **values: object) -> Note:
    with _session(engine) as session:
        row = session.get(FeedbackNote, note_id)
        for name, value in values.items():
            setattr(row, name, value)
        session.commit()
        return _note(row)


def _note(row: FeedbackNote) -> Note:
    number = row.issue_number
    return Note(
        id=row.id,
        text=row.text,
        section=row.section,
        created_at=row.created_at,
        sent_at=row.sent_at,
        issue_number=number,
        issue_url=None if number is None else issue_url(number),
        failure_code=row.failure_code,
    )
