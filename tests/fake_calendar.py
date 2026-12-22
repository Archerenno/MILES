"""A fake calendar provider for tests. It contacts nothing."""

import threading
from collections.abc import Iterable

from miles.calendar.model import ProviderError, PulledCalendar, Source, Window

Answer = list[PulledCalendar] | ProviderError


class FakeCalendarProvider:
    """Follows ``CalendarProvider``: queued answers or errors, in order.

    Every window asked for is kept in ``windows``. With nothing queued, the
    answer is an account with no calendars.

    After :meth:`hold`, a pull waits for :meth:`release`, like a slow network.
    ``entered`` is set once a pull is under way.
    """

    def __init__(
        self, source: Source = "google", answers: Iterable[Answer] = ()
    ) -> None:
        self.source: Source = source
        self.windows: list[Window] = []
        self._queue: list[Answer] = list(answers)
        self.entered = threading.Event()
        self._gate = threading.Event()
        self._gate.set()

    def hold(self) -> None:
        self._gate.clear()

    def release(self) -> None:
        self._gate.set()

    def queue(self, *answers: Answer) -> None:
        self._queue.extend(answers)

    def pull(self, window: Window) -> list[PulledCalendar]:
        self.windows.append(window)
        self.entered.set()
        # A limit, so a test that forgets to release can't hang the run.
        self._gate.wait(10)
        if not self._queue:
            return []
        answer = self._queue.pop(0)
        if isinstance(answer, ProviderError):
            raise answer
        return answer
