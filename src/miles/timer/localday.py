"""The owner's local days, for ``miles.timer`` only.

No other package may use this helper. With no ``zone``, it uses the computer's
own time zone.
"""

from datetime import UTC, date, datetime, time, tzinfo


def local_day(instant: datetime, zone: tzinfo | None) -> date:
    """The local calendar day that ``instant``, an aware datetime, falls on."""
    return instant.astimezone(zone).date()


def midnight(day: date, zone: tzinfo | None) -> datetime:
    """The UTC instant at which the local ``day`` starts.

    Two midnights are 23 or 25 hours apart across a change of the clock. A
    midnight that the change repeats means its first occurrence.
    """
    # With no zone, astimezone() reads the naive value as system local time.
    return datetime.combine(day, time(), tzinfo=zone).astimezone(UTC)


def instant(day: date, clock: time, zone: tzinfo | None) -> datetime:
    """The UTC instant at which the local ``day`` reads ``clock``.

    As with ``midnight``, a time the clock repeats means its first occurrence,
    and one it skips uses the offset from before the change.
    """
    return datetime.combine(day, clock, tzinfo=zone).astimezone(UTC)
