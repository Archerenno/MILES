"""The one source of "today" and "now" for task code."""

from datetime import UTC, date, datetime, time, tzinfo

from miles.db import base


def _as_utc(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError(
            f"naive datetime {value!r} rejected: use a timezone-aware datetime"
        )
    return value.astimezone(UTC)


class Clock:
    """The system clock. A day starts at local midnight.

    ``zone`` is for tests. ``None`` means the computer's own time zone, asked for
    at each call.
    """

    def __init__(self, zone: tzinfo | None = None) -> None:
        self._zone = zone

    def now(self) -> datetime:
        """The current instant, as an aware UTC datetime."""
        # Looked up on the module at each call, so tests can patch it.
        return _as_utc(base.utc_now())

    def today(self) -> date:
        """The current date in the clock's zone."""
        return self.now().astimezone(self._zone).date()


class FixedClock(Clock):
    """A clock set by hand, which never reads the system time.

    ``today`` and ``now`` are independent, so no time zone is involved. ``now``
    defaults to 12:00 UTC on ``today``.
    """

    def __init__(self, today: date, now: datetime | None = None) -> None:
        self.move_to(today, now)

    def move_to(self, today: date, now: datetime | None = None) -> None:
        """Set both answers, with the same default for ``now``."""
        if now is None:
            now = datetime.combine(today, time(12), UTC)
        self._now = _as_utc(now)
        self._today = today

    def now(self) -> datetime:
        return self._now

    def today(self) -> date:
        return self._today
