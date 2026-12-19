"""The owner's local day, for ``miles.activity`` only.

No other package may use this helper. With no ``zone``, it uses the computer's
own time zone. A value that can't be used raises ``InvalidEntry``, always after
the ``except`` block has ended, so the original error isn't kept on it.
"""

import re
from datetime import UTC, date, datetime, tzinfo

from miles.activity.errors import InvalidEntry

# [0-9], not \d, which also matches digits of other scripts.
_TIME = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")


def _converted(value: datetime, zone: tzinfo | None) -> datetime:
    try:
        return value.astimezone(zone)
    except OverflowError, OSError, ValueError:
        pass
    raise InvalidEntry("The date and time is outside the range MILES can store.")


def to_utc(instant: datetime) -> datetime:
    """``instant`` in UTC. A naive datetime is refused."""
    if not isinstance(instant, datetime) or instant.utcoffset() is None:
        raise InvalidEntry("occurred_at must be a datetime with a time zone.")
    return _converted(instant, UTC)


def local_day(instant: datetime, *, zone: tzinfo | None = None) -> date:
    """The local calendar day that ``instant`` falls on."""
    return _converted(to_utc(instant), zone).date()


def checked_day(day: date) -> date:
    """``day``, if it is a plain date.

    A datetime is a ``date`` too, but it is refused: turning it into a day would
    guess between its own date and the local one.
    """
    if type(day) is not date:
        raise InvalidEntry("day must be a date with no time.")
    return day


def local_instant(
    day: date, time: str | None, *, zone: tzinfo | None = None
) -> datetime | None:
    """The UTC instant of a local day and ``HH:MM`` time, or None with no time.

    A time that daylight saving repeats means its first occurrence. One that it
    skips uses the offset from before the change, so 02:30 in a one-hour gap
    reads back as 03:30.
    """
    checked_day(day)
    if time is None:
        return None
    match = _TIME.fullmatch(time) if isinstance(time, str) else None
    if match is None:
        raise InvalidEntry("time must be a 24-hour time written as HH:MM.")
    local = datetime(
        day.year, day.month, day.day, int(match[1]), int(match[2]), tzinfo=zone
    )
    # With no zone, astimezone() reads the naive value as system local time.
    return _converted(local, UTC)
