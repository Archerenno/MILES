"""Instants and the owner's wall clock.

The owner's zone is the computer's own. Every function takes the zone as a
parameter: ``None`` means the computer's zone, and tests pass a named one.

A wall-clock time that daylight saving repeats means its first occurrence
(unless it has ``fold=1``), and one that it skips uses the offset from before
the change.
"""

from datetime import UTC, datetime, tzinfo


def to_local(instant: datetime, *, zone: tzinfo | None) -> datetime:
    """``instant`` as the local wall-clock time, with its offset.

    A naive ``instant`` is refused, because it isn't a moment.
    """
    if instant.utcoffset() is None:
        raise ValueError("instant must have a time zone")
    return instant.astimezone(zone)


def to_instant(local: datetime, *, zone: tzinfo | None) -> datetime:
    """The instant, in UTC, at which the local wall clock reads ``local``.

    ``local`` must be naive: a time with an offset is already an instant.
    """
    if local.tzinfo is not None:
        raise ValueError("local must have no time zone")
    # With no zone, astimezone() reads the naive value as system local time.
    return local.replace(tzinfo=zone).astimezone(UTC)
