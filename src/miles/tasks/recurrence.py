"""The dates of a repeat rule: pure arithmetic, with no session or clock.

A rule's schedule is ``occurrence(k)`` for k = 0, 1, 2, ..., always counted from
the anchor and never from the previous date, so a short month doesn't shift the
later ones. No date outside ``EARLIEST`` to ``LATEST`` is ever returned.
"""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal, get_args

Unit = Literal["day", "month", "year"]

EARLIEST = date(2000, 1, 1)
LATEST = date(2100, 12, 31)
MAX_INTERVAL = 999


@dataclass(frozen=True)
class Rule:
    """Every ``interval`` days, months or years, counted from ``anchor``."""

    unit: Unit
    interval: int
    anchor: date

    def __post_init__(self) -> None:
        if self.unit not in get_args(Unit):
            raise ValueError("unit must be day, month or year")
        if not 1 <= self.interval <= MAX_INTERVAL:
            raise ValueError(f"interval must be from 1 to {MAX_INTERVAL}")
        if not EARLIEST <= self.anchor <= LATEST:
            raise ValueError(f"anchor must be from {EARLIEST} to {LATEST}")

    def occurrence(self, k: int) -> date | None:
        """Schedule date number ``k``, or ``None`` if it is past ``LATEST``.

        A month without the anchor's day gives its last day.
        """
        if k < 0:
            raise ValueError("k must not be negative")
        if self.unit == "day":
            days = k * self.interval
            if days > (LATEST - self.anchor).days:
                return None
            return self.anchor + timedelta(days=days)
        months = self.anchor.month - 1 + k * self._months()
        year, month = self.anchor.year + months // 12, months % 12 + 1
        if year > LATEST.year:
            return None
        return date(year, month, min(self.anchor.day, monthrange(year, month)[1]))

    def first_after(self, day: date) -> date | None:
        """The first schedule date strictly after ``day``, or ``None``.

        For a ``day`` on the schedule, this is the date that follows it.
        """
        return self.occurrence(self._index_after(day))

    def between(self, first: date, last: date) -> list[date]:
        """The schedule dates from ``first`` to ``last``, both included."""
        # The anchor is at least EARLIEST, so the day before never underflows.
        k = self._index_after(max(first, self.anchor) - timedelta(days=1))
        dates = []
        while (scheduled := self.occurrence(k)) is not None and scheduled <= last:
            dates.append(scheduled)
            k += 1
        return dates

    def _months(self) -> int:
        """The months between two dates of a month or year rule."""
        return self.interval * (12 if self.unit == "year" else 1)

    def _index_after(self, day: date) -> int:
        """The ``k`` of the first schedule date strictly after ``day``."""
        if day < self.anchor:
            return 0
        if self.unit == "day":
            return (day - self.anchor).days // self.interval + 1
        months = (day.year - self.anchor.year) * 12 + day.month - self.anchor.month
        # The last k whose month isn't later than day's month.
        k = months // self._months()
        scheduled = self.occurrence(k)
        return k + 1 if scheduled is not None and scheduled <= day else k
