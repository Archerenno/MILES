"""The contract between a calendar provider and the rest of the calendar service.

Plain data only: no library object crosses this boundary, and nothing here
opens a database or a connection. A provider takes a :class:`Window` and
returns :class:`PulledCalendar`s, or raises :class:`ProviderError`.
"""

import calendar
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, Protocol, get_args, runtime_checkable

MONTHS_BACK = 1
MONTHS_AHEAD = 6

Source = Literal["google", "icloud"]
ShowsAs = Literal["busy", "free"]
# There is no "declined": a provider never returns a declined invite.
Response = Literal["none", "accepted", "tentative", "needs_action"]
Category = Literal["needs_sign_in", "auth_failed", "unreachable", "rejected"]


@dataclass(frozen=True)
class Window:
    """The local dates a pull covers. ``end`` is exclusive."""

    start: date
    end: date


def _months_from(day: date, months: int) -> date:
    """``day`` moved by ``months``, clamped to the end of a shorter month."""
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def pull_window(today: date) -> Window:
    """One calendar month back to six ahead from the local date ``today``."""
    return Window(
        start=_months_from(today, -MONTHS_BACK),
        end=_months_from(today, MONTHS_AHEAD),
    )


@dataclass(frozen=True, kw_only=True)
class PulledEvent:
    """One occurrence, already normalised by its provider.

    All-day events have ``start_date`` and an exclusive ``end_date``; timed
    events have aware ``starts_at`` and ``ends_at``. The other pair is ``None``.
    """

    external_key: str
    series_key: str | None = None
    ical_uid: str | None = None
    title: str
    location: str = ""
    description: str = ""
    all_day: bool
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    start_date: date | None = None
    end_date: date | None = None
    shows_as: ShowsAs
    response: Response


@dataclass(frozen=True, kw_only=True)
class PulledCalendar:
    """One calendar of an account.

    ``complete`` says whether every page of its events was read. A calendar
    that failed is returned with ``complete`` false and no events.
    """

    external_id: str
    name: str
    complete: bool
    events: tuple[PulledEvent, ...] = ()


class ProviderError(Exception):
    """A whole source failed: signing in, or listing its calendars.

    It carries a category and the library error's class name, and nothing else,
    because the library's error can hold addresses, the password or a token.
    ``__cause__`` and ``__context__`` always read as ``None``, so no traceback
    or log shows the error it replaced. A provider should still raise it
    outside the ``except`` block, so that the object isn't referenced at all.
    """

    def __init__(self, category: Category, error_class: str) -> None:
        # Neither message quotes the value: it could be the library's message.
        if category not in get_args(Category):
            raise ValueError("unknown provider error category")
        if not error_class.isidentifier():
            raise ValueError("error_class must be a class name")
        super().__init__(category, error_class)
        self.category: Category = category
        self.error_class = error_class

    def __str__(self) -> str:
        return f"calendar provider failed ({self.category}: {self.error_class})"

    # Python sets these itself when an exception is raised; reading them here
    # is what tracebacks and logging do.
    @property
    def __cause__(self) -> None:
        return None

    @__cause__.setter
    def __cause__(self, value: BaseException | None) -> None:
        pass

    @property
    def __context__(self) -> None:
        return None

    @__context__.setter
    def __context__(self, value: BaseException | None) -> None:
        pass


@runtime_checkable
class CalendarProvider(Protocol):
    source: Source

    def pull(self, window: Window) -> list[PulledCalendar]:
        """Read every calendar's events that overlap ``window``.

        Makes network calls and never touches the database. Raises only
        :class:`ProviderError`.
        """
        ...
