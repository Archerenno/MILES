"""One MILES window at a time, on Windows.

The first copy creates a named event for the current sign-in. A later copy finds
it, sets it and ends; the first copy then shows its window. Windows removes the
event when its last user ends, so a crash leaves nothing behind.

Elsewhere every copy counts as the first, and the port check is what stops a
second one.
"""

import contextlib
import hashlib
import os
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from miles import win32

_STOP_TIMEOUT = 2.0


class Instance:
    """This process's claim on being the one MILES window."""

    def __init__(self, events: win32.Events | None, handle: int | None, first: bool):
        self._events = events
        self._handle = handle
        self.first = first
        self._thread: threading.Thread | None = None
        self._closing = False

    def ask_to_show(self) -> None:
        """Ask the first copy to show its window."""
        if self._handle is not None and not self.first:
            self._events.allow_foreground()
            self._events.set(self._handle)

    def on_ask(self, show: Callable[[], None]) -> None:
        """Call ``show`` on a thread each time a later copy asks.

        A request made before this call is kept, and answered at once.
        """
        if self._handle is None or not self.first or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._listen, args=[show], daemon=True)
        self._thread.start()

    def _listen(self, show: Callable[[], None]) -> None:
        while self._events.wait(self._handle) and not self._closing:
            # A window that can't be raised must not stop later requests.
            with contextlib.suppress(Exception):
                show()

    def close(self) -> None:
        """Give up the claim."""
        if self._handle is None:
            return
        self._closing = True
        if self._thread is not None:
            self._events.set(self._handle)
            self._thread.join(_STOP_TIMEOUT)
        self._events.close(self._handle)
        self._handle = None


def event_name(private_dir: Path) -> str:
    """The event's name: one for each private folder, in this sign-in only."""
    path = os.path.normcase(os.path.realpath(private_dir))
    digest = hashlib.sha256(path.encode("utf-8", "surrogatepass")).hexdigest()
    return f"Local\\MILES-{digest[:32]}"


@contextlib.contextmanager
def claim(private_dir: Path, events: win32.Events | None = None):
    """Give the :class:`Instance` for ``private_dir``, and release it afterwards."""
    if events is None and sys.platform == "win32":
        events = win32.Events()
    handle, existed = (
        (None, False) if events is None else events.create(event_name(private_dir))
    )
    instance = Instance(events, handle, first=not existed)
    try:
        yield instance
    finally:
        instance.close()
