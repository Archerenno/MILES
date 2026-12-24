"""Instants and the owner's wall clock.

The owner's zone is the computer's own. Every function takes the zone as a
parameter: ``None`` means the computer's zone, and tests pass a named one.

A wall-clock time that daylight saving repeats means its first occurrence
(unless it has ``fold=1``), and one that it skips uses the offset from before
the change.
"""

from datetime import UTC, datetime, timedelta, tzinfo

# A moment that every system and zone can convert.
_SAFE = datetime(2000, 1, 1, tzinfo=UTC)


def to_local(instant: datetime, *, zone: tzinfo | None) -> datetime:
    """``instant`` as the local wall-clock time, with its offset.

    A naive ``instant`` is refused, because it isn't a moment.
    """
    if instant.utcoffset() is None:
        raise ValueError("instant must have a time zone")
    return instant.astimezone(zone)


def to_local_held(instant: datetime, *, zone: tzinfo | None) -> datetime:
    """``to_local``, holding a time that can't be converted to one that can.

    Near year 1 or 9999 (and, on Windows, well inside them) there is no local
    time to give. The answer is then that of the nearest instant that has one.
    """
    try:
        return to_local(instant, zone=zone)
    except OverflowError, OSError, ValueError:
        if instant.utcoffset() is None:
            raise
    # The limits differ by system and zone, so search for this one by halving.
    good, bad = _SAFE, instant.astimezone(UTC)
    held = to_local(good, zone=zone)
    while abs(bad - good) > timedelta.resolution:
        middle = good + (bad - good) // 2
        try:
            held, good = to_local(middle, zone=zone), middle
        except OverflowError, OSError, ValueError:
            bad = middle
    return held


def to_instant(local: datetime, *, zone: tzinfo | None) -> datetime:
    """The instant, in UTC, at which the local wall clock reads ``local``.

    ``local`` must be naive: a time with an offset is already an instant.
    """
    if local.tzinfo is not None:
        raise ValueError("local must have no time zone")
    # With no zone, astimezone() reads the naive value as system local time.
    return local.replace(tzinfo=zone).astimezone(UTC)
