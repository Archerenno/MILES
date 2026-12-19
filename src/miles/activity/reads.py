"""Reading the activity history back, one page at a time.

This module logs nothing, and no error holds a value it was given.
"""

from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from miles.activity.entries import KINDS
from miles.activity.errors import InvalidEntry
from miles.activity.localday import checked_day
from miles.db.activity import ActivityEntry

PAGE_SIZE = 50
MAX_ID = 2**63 - 1  # SQLite's largest integer; a larger one can't be bound.


@dataclass(frozen=True)
class EntryPage:
    """One page of entries, and where the next one starts."""

    entries: list[ActivityEntry] = field(repr=False)
    """Highest id first. Left out of ``repr`` because entries hold notes."""

    next_before: int | None
    """The ``before_id`` of the next page, or None when there is none."""


def read_entries(
    engine: Engine,
    *,
    kinds: Collection[str] | None = None,
    first_day: date | None = None,
    last_day: date | None = None,
    before_id: int | None = None,
    limit: int = PAGE_SIZE,
) -> EntryPage:
    """The last stored entries that match, or the last with an id below ``before_id``.

    Both days are inclusive and are compared with the entry's ``day``, never with
    when it was logged. ``kinds=None`` means every kind, and an empty collection
    matches nothing. The order is the order entries were stored in, so a
    back-dated lapse comes before entries for later days.

    Raises ``InvalidEntry`` for an unknown kind or a day that isn't a plain date,
    and ``ValueError`` for a ``limit`` outside 1 to ``PAGE_SIZE`` or a
    ``before_id`` outside 1 to ``MAX_ID``.
    """
    if not 1 <= limit <= PAGE_SIZE:
        raise ValueError(f"limit must be 1 to {PAGE_SIZE}.")
    if before_id is not None and not 1 <= before_id <= MAX_ID:
        raise ValueError(f"before_id must be 1 to {MAX_ID}.")

    # By id, never by time: ids are unique and only grow, so an entry added
    # between two reads can't move any other entry to a different page.
    query = select(ActivityEntry).order_by(col(ActivityEntry.id).desc())
    if kinds is not None:
        # A bare string is a collection too, of its letters.
        if isinstance(kinds, str) or any(kind not in KINDS for kind in kinds):
            raise InvalidEntry("kinds must hold only known kinds.")
        query = query.where(col(ActivityEntry.kind).in_(kinds))
    if first_day is not None:
        query = query.where(col(ActivityEntry.day) >= checked_day(first_day))
    if last_day is not None:
        query = query.where(col(ActivityEntry.day) <= checked_day(last_day))
    if before_id is not None:
        query = query.where(col(ActivityEntry.id) < before_id)

    with Session(engine) as session:
        # The extra row only shows that another page exists.
        found = list(session.exec(query.limit(limit + 1)))

    entries = found[:limit]
    return EntryPage(entries, entries[-1].id if len(found) > limit else None)
