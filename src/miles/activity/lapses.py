"""Logging a lapse: when it happened, and that it isn't in the future.

``add_entry`` checks the other values. Like it, this module logs nothing, and no
error holds a value it was given.
"""

from datetime import date, timedelta, tzinfo

from sqlmodel import Session

from miles.activity.entries import add_entry
from miles.activity.errors import InvalidEntry
from miles.activity.localday import checked_day, local_day, local_instant
from miles.db import base
from miles.db.activity import ActivityEntry

LAPSE_MAX_MINUTES = 240
"""The most minutes one lapse can have lost."""


def add_lapse(
    session: Session,
    cause: str,
    *,
    note: str | None = None,
    day: date | None = None,
    time: str | None = None,
    minutes: int | None = None,
    zone: tzinfo | None = None,
) -> ActivityEntry:
    """Check every value, add one lapse to ``session`` and return it.

    With no ``day``, the lapse was today, and with no ``time`` either, it was now.
    An earlier day with no time is stored with no ``occurred_at``. ``time`` is a
    local ``HH:MM``. ``minutes`` is how long the lapse lasted. ``occurred_at`` is
    when it started: the given time, or with no time, ``minutes`` before now. A
    future day, time or end raises ``InvalidEntry``, as does any value that
    ``add_entry`` refuses, and the session is left untouched. The caller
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
    # type(), not isinstance(): True is an int.
    if minutes is not None and not (
        type(minutes) is int and 1 <= minutes <= LAPSE_MAX_MINUTES
    ):
        raise InvalidEntry(
            f"The minutes lost must be a whole number from 1 to {LAPSE_MAX_MINUTES}."
        )
    seconds = None if minutes is None else minutes * 60
    if time is None and day < today:
        return add_entry(
            session,
            "lapse",
            day=day,
            reason=cause,
            note=note,
            duration_seconds=seconds,
            zone=zone,
        )
    length = timedelta(minutes=minutes or 0)
    if time is None:
        occurred_at = now - length
    else:
        occurred_at = local_instant(day, time, zone=zone)
        if occurred_at > now:
            raise InvalidEntry("A lapse can't be at a future time.")
        if occurred_at + length > now:
            raise InvalidEntry(
                "The lapse would end in the future. Check the time and minutes lost."
            )
    return add_entry(
        session,
        "lapse",
        occurred_at=occurred_at,
        reason=cause,
        note=note,
        duration_seconds=seconds,
        zone=zone,
    )
