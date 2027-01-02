"""A fake Garmin provider for tests. It contacts nothing."""

import threading
from collections.abc import Iterable, Mapping
from datetime import datetime

from miles.garmin.model import GarminError, LookUp, PulledRuns, Window

Answer = PulledRuns | GarminError


class FakeGarminProvider:
    """Follows ``GarminProvider``: queued answers or errors, in order.

    Every window asked for is kept in ``windows``. With nothing queued, the
    answer is a complete pull with no runs. ``look_ups`` maps an activity id to
    its answer or error; an id not in it is still a ``run``. The ids asked for
    are kept in ``looked_up``. ``expiry_hint`` is what ``key_expiry_hint``
    returns.

    After :meth:`hold`, a pull waits for :meth:`release`, like a slow network.
    ``entered`` is set once a pull is under way.
    """

    def __init__(
        self,
        answers: Iterable[Answer] = (),
        look_ups: Mapping[int, LookUp | GarminError] | None = None,
    ) -> None:
        self.windows: list[Window] = []
        self.look_ups: dict[int, LookUp | GarminError] = dict(look_ups or {})
        self.looked_up: list[int] = []
        self.expiry_hint: datetime | None = None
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

    def pull(self, window: Window) -> PulledRuns:
        self.windows.append(window)
        self.entered.set()
        # A limit, so a test that forgets to release can't hang the run.
        self._gate.wait(10)
        if not self._queue:
            return PulledRuns(runs=(), complete=True, skipped=0)
        answer = self._queue.pop(0)
        if isinstance(answer, GarminError):
            raise answer
        return answer

    def look_up(self, activity_id: int) -> LookUp:
        self.looked_up.append(activity_id)
        answer = self.look_ups.get(activity_id, "run")
        if isinstance(answer, GarminError):
            raise answer
        return answer

    def key_expiry_hint(self) -> datetime | None:
        return self.expiry_hint
