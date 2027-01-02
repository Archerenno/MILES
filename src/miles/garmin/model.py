"""The contract between the Garmin provider and the rest of the Garmin service.

Plain data only: no library object crosses this boundary, and nothing here
opens a database or a connection. A provider takes a :class:`Window` and
returns :class:`PulledRuns`, or raises :class:`GarminError`.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal, Protocol, get_args, runtime_checkable

DAYS_BACK = 90
DAYS_AHEAD = 1

Category = Literal["key_refused", "unreachable", "rejected"]
# What Garmin says became of one activity.
LookUp = Literal["run", "not_a_run", "gone"]


@dataclass(frozen=True)
class Window:
    """The local dates a pull covers. Both are inclusive, as Garmin's are."""

    start: date
    end: date


def pull_window(today: date) -> Window:
    """90 days back to 1 day ahead of the local date ``today``."""
    return Window(
        start=today - timedelta(days=DAYS_BACK),
        end=today + timedelta(days=DAYS_AHEAD),
    )


def counts_as_run(type_key: object) -> bool:
    """Whether an activity with Garmin's ``typeKey`` is a run.

    A key that contains ``run`` is one (``running``, ``trail_running`` and so
    on). So is one that can't be read, because a run wrongly taken for another
    activity would be removed.
    """
    if not isinstance(type_key, str) or not type_key.strip():
        return True
    return "run" in type_key.lower()


@dataclass(frozen=True, kw_only=True)
class PulledRun:
    """One run as Garmin last described it, in Garmin's units, unrounded.

    ``started_local`` is the wall-clock time where the run happened, written
    ``YYYY-MM-DDTHH:MM:SS``; ``started_at`` is the same instant in UTC. A value
    Garmin didn't give is ``None``. There is no name, type or location, and
    none may be added: nothing else from an answer is kept.
    """

    activity_id: int
    started_local: str
    started_at: datetime
    distance_m: float | None = None
    duration_s: float | None = None
    moving_duration_s: float | None = None
    average_speed_mps: float | None = None
    average_hr: int | None = None
    max_hr: int | None = None
    elevation_gain_m: float | None = None


@dataclass(frozen=True, kw_only=True)
class PulledRuns:
    """The answer to one pull.

    ``complete`` says whether every run in the window was read; only then may
    a stored run that is missing here be looked up. ``skipped`` counts the
    items that couldn't be read.
    """

    runs: tuple[PulledRun, ...]
    complete: bool
    skipped: int


class GarminError(Exception):
    """A request to Garmin failed.

    It carries a category, the original error's class name and, when Garmin
    sent one, its ``Retry-After`` seconds, and nothing else, because the
    original error can hold the key, a token or an answer with locations in it.
    ``__cause__`` and ``__context__`` always read as ``None``, so no traceback
    or log shows the error it replaced. A provider should still raise it
    outside the ``except`` block, so that the object isn't referenced at all.
    """

    def __init__(
        self, category: Category, error_class: str, retry_after: int | None = None
    ) -> None:
        # No message quotes the value: it could come from an answer.
        if category not in get_args(Category):
            raise ValueError("unknown Garmin error category")
        if not error_class.isidentifier():
            raise ValueError("error_class must be a class name")
        if retry_after is not None and (
            not isinstance(retry_after, int) or retry_after < 0
        ):
            raise ValueError("retry_after must be a whole number of seconds")
        super().__init__(category, error_class, retry_after)
        self.category: Category = category
        self.error_class = error_class
        self.retry_after = retry_after

    def __str__(self) -> str:
        return f"Garmin request failed ({self.category}: {self.error_class})"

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
class GarminProvider(Protocol):
    def pull(self, window: Window) -> PulledRuns:
        """Read the runs that started within ``window``.

        Makes network calls and never touches the database. Raises only
        :class:`GarminError`.
        """
        ...

    def look_up(self, activity_id: int) -> LookUp:
        """Say what became of one activity.

        ``gone`` if Garmin no longer has it, ``not_a_run`` if it is now another
        type, else ``run`` (see :func:`counts_as_run`). Raises only
        :class:`GarminError`.
        """
        ...

    def key_expiry_hint(self) -> datetime | None:
        """When the key expires (UTC), if a token has shown it. No request."""
        ...
