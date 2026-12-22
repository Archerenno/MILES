"""A fake calendar provider for tests. It contacts nothing."""

from collections.abc import Iterable

from miles.calendar.model import ProviderError, PulledCalendar, Source, Window

Answer = list[PulledCalendar] | ProviderError


class FakeCalendarProvider:
    """Follows ``CalendarProvider``: queued answers or errors, in order.

    Every window asked for is kept in ``windows``. With nothing queued, the
    answer is an account with no calendars.
    """

    def __init__(
        self, source: Source = "google", answers: Iterable[Answer] = ()
    ) -> None:
        self.source: Source = source
        self.windows: list[Window] = []
        self._queue: list[Answer] = list(answers)

    def queue(self, *answers: Answer) -> None:
        self._queue.extend(answers)

    def pull(self, window: Window) -> list[PulledCalendar]:
        self.windows.append(window)
        if not self._queue:
            return []
        answer = self._queue.pop(0)
        if isinstance(answer, ProviderError):
            raise answer
        return answer
