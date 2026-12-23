"""The owner-started Google sign-in: one flow at a time, on a daemon thread.

The flow itself is handed in, so no Google library is imported here. It may wait
minutes for the owner, so nothing joins the thread at shutdown.

Only class names are logged: an error's message can hold an address or a token.
"""

import logging
import threading
from collections.abc import Callable
from pathlib import Path

from miles.calendar.coordinator import Coordinator
from miles.calendar.sources import TOKEN_LOCK, is_safe_path, token_file_path
from miles.privatefiles import write_bytes_atomic

SignInFlow = Callable[[Path], bytes]
"""Takes the private folder and returns the token file's contents.

It raises when the owner refuses, takes too long or anything else goes wrong.
"""

RETRY_SECONDS = 0.1
"""How long to wait before asking again for a pull while another one runs."""

_LOG = logging.getLogger(__name__)


class _UnsafePrivateDir(Exception):
    pass


class GoogleSignIn:
    """Runs ``flow``, keeps its token and pulls Google."""

    def __init__(
        self, private_dir: Path, coordinator: Coordinator, flow: SignInFlow
    ) -> None:
        self._private_dir = private_dir
        self._coordinator = coordinator
        self._flow = flow
        self._lock = threading.Lock()
        self._stopped = threading.Event()
        self._thread: threading.Thread | None = None
        self._waiting = False
        self._failed = False

    def state(self) -> tuple[bool, bool]:
        """Whether a sign-in is under way, and whether the last one failed."""
        with self._lock:
            return self._waiting, self._failed

    def start(self) -> None:
        """Start a sign-in and return at once.

        Does nothing while one is under way, or after :meth:`stop`.
        """
        with self._lock:
            if self._waiting or self._stopped.is_set():
                return
            thread = threading.Thread(
                target=self._run, name="miles-google-sign-in", daemon=True
            )
            thread.start()
            self._thread = thread
            self._waiting = True
            self._failed = False

    def wait(self, timeout: float | None = None) -> bool:
        """Wait for the sign-in under way. ``False`` if it's still running."""
        thread = self._thread
        if thread is None:
            return True
        thread.join(timeout)
        return not thread.is_alive()

    def stop(self) -> None:
        """Start no more sign-ins, and write nothing for one still waiting."""
        self._stopped.set()

    def _run(self) -> None:
        saved = False
        try:
            token = self._flow(self._private_dir)
            if not self._stopped.is_set():
                self._save(token)
                saved = True
                self._pull()
        except Exception as error:
            _LOG.warning("the google sign-in failed: %s", type(error).__name__)
        finally:
            with self._lock:
                self._waiting = False
                self._failed = not saved

    def _save(self, token: bytes) -> None:
        with TOKEN_LOCK:
            path = token_file_path(self._private_dir)
            if not is_safe_path(self._private_dir, path):
                raise _UnsafePrivateDir
            write_bytes_atomic(path, token)

    def _pull(self) -> None:
        """Pull Google with the new token, after any pull already running.

        A pull is also what lifts the scheduler's stop after a refused sign-in.
        """
        while not self._stopped.is_set():
            if self._coordinator.start(["google"]):
                return
            self._stopped.wait(RETRY_SECONDS)
