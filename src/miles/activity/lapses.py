"""Logging a lapse: when it happened, and that it isn't in the future.

``add_entry`` checks the other values. Like it, this module logs nothing, and no
error holds a value it was given.
"""

from datetime import date, tzinfo

from sqlmodel import Session

from miles.activity.entries import add_entry
from miles.activity.errors import InvalidEntry
from miles.activity.localday import checked_day, local_day, local_instant
from miles.db import base
from miles.db.activity import ActivityEntry


def add_lapse(
    session: Session,
    cause: str,
    *,
    note: str | None = None,
    day: date | None = None,
    time: str | None = None,
    zone: tzinfo | None = None,
) -> ActivityEntry:
    """Check every value, add one lapse to ``session`` and return it.

    With no ``day``, the lapse was today, and with no ``time`` either, it was now.
    An earlier day with no time is stored with no ``occurred_at``. ``time`` is a
    local ``HH:MM``. A future day or time raises ``InvalidEntry``, as does any value
    that ``add_entry`` refuses, and the session is left untouched. The caller
    commits. ``zone`` is for tests; by default, days are the computer's local ones.
    """
    # Read once, so a call at midnight can't mix two days. Looked up on the module,
    # so tests can patch the clock.
    now = base.utc_now()
    today = local_day(now, zone=zone)
    day = today if day is None else checked_day(day)
    # Before any conversion, which a day far in the future would fail.
    if day > today:
        raise InvalidEntry("A lapse can't be on a future day.")
    if time is None and day < today:
        return add_entry(session, "lapse", day=day, reason=cause, note=note, zone=zone)
    occurred_at = now if time is None else local_instant(day, time, zone=zone)
    if occurred_at > now:
        raise InvalidEntry("A lapse can't be at a future time.")
    return add_entry(
        session, "lapse", occurred_at=occurred_at, reason=cause, note=note, zone=zone
    )
