"""What every tasks request shares: one clock and one lock."""

import threading

from miles.tasks.clock import Clock


class TasksRuntime:
    """One clock and one lock, held by one app.

    Every tasks and checklists request takes ``lock`` before its first read and
    releases it after its commit, so these requests run one at a time.

    The lock is a plain ``threading.Lock``, not an ``RLock``, because the request
    may release it from a different worker thread than the one that took it. It
    isn't re-entrant: service functions never take it themselves.
    """

    def __init__(self, clock: Clock | None = None) -> None:
        self.clock = Clock() if clock is None else clock
        self.lock = threading.Lock()
