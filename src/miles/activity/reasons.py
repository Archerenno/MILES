"""Answering why, after the entry was stored: the one update the history allows.

Every other column is fixed once an entry is written, and nothing is deleted.
``tests/test_activity_append_only.py`` checks that this package's source holds no
other update. This module logs nothing, and no error holds a value it was given.
"""

from sqlmodel import Session, col, update

from miles.activity.entries import REASONS, clean_note
from miles.activity.errors import AlreadyAnswered, EntryNotFound, InvalidEntry
from miles.db.activity import ActivityEntry


def set_reason(
    session: Session,
    entry_id: int,
    *,
    reason: str | None = None,
    note: str | None = None,
) -> ActivityEntry:
    """Set an entry's reason and note, together and only once, and return it.

    At least one must be given. A blank note counts as none. The caller commits.
    After ``EntryNotFound`` or ``AlreadyAnswered`` it must roll back, because an
    update that matches nothing still holds SQLite's write lock.

    Raises ``InvalidEntry`` for a refused value, before any SQL runs,
    ``EntryNotFound`` for an unknown id, and ``AlreadyAnswered`` for an entry that
    has a reason or a note, which every lapse does.
    """
    if reason is not None and (not isinstance(reason, str) or reason not in REASONS):
        raise InvalidEntry("reason must be one of the known reasons.")
    if note is not None:
        note = clean_note(note)
    if reason is None and note is None:
        raise InvalidEntry("A reason or a note is needed.")

    # Never read the entry first: two answers could then both find it empty. The
    # update takes the write lock, so a second one waits and sees the first.
    result = session.exec(
        update(ActivityEntry)
        .where(
            col(ActivityEntry.id) == entry_id,
            col(ActivityEntry.reason).is_(None),
            col(ActivityEntry.note).is_(None),
        )
        .values(reason=reason, note=note)
        .execution_options(synchronize_session=False)
    )
    # populate_existing: the session may hold a copy from before the update.
    entry = session.get(ActivityEntry, entry_id, populate_existing=True)
    if entry is None:
        raise EntryNotFound
    if result.rowcount == 0:
        raise AlreadyAnswered
    return entry
