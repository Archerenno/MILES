"""Runs pulls on one background thread at a time.

A pull never runs in a request or on the event loop. The thread is a daemon, so
a provider stuck in a network call can't keep MILES from exiting, and nothing
has been written at that point.

Only class names are logged: an error's message can hold an address, a password
or event text.
"""

import logging
import threading
from collections.abc import Collection, Iterable
from datetime import datetime, tzinfo

from sqlalchemy import Engine

from miles.calendar.events import local_today
from miles.calendar.model import CalendarProvider, Source, pull_window
from miles.calendar.store import pull_source, record_failure
from miles.db import base
from miles.db.calendar import SOURCES

STOP_TIMEOUT = 1.0
"""Seconds :meth:`Coordinator.stop` waits for a running pull.

Below the server's own shutdown limit (``miles.server.SHUTDOWN_TIMEOUT``).
"""

_LOG = logging.getLogger(__name__)


class Coordinator:
    """Owns the providers. At most one run of pulls is under way."""

    def __init__(
        self,
        engine: Engine,
        providers: Iterable[CalendarProvider],
        *,
        zone: tzinfo | None = None,
    ) -> None:
        self._engine = engine
        self._providers = {provider.source: provider for provider in providers}
        self._zone = zone
        self._lock = threading.Lock()
        self._stopped = threading.Event()
        self._thread: threading.Thread | None = None
        # What this run of MILES has seen. A restart forgets it.
        self._attempted: dict[Source, datetime] = {}
        self._refused: set[Source] = set()

    @property
    def pulling(self) -> bool:
        """Whether the pull thread is running."""
        thread = self._thread
        return thread is not None and thread.is_alive()

    def last_attempt(self, source: Source) -> datetime | None:
        """When this run of MILES last began a pull of ``source``.

        It is known even if the database couldn't be written.
        """
        return self._attempted.get(source)

    def refused(self, source: Source) -> bool:
        """Whether this run's last pull of ``source`` ended at its sign-in.

        That is ``needs_sign_in`` or ``auth_failed``, which only the owner can
        put right.
        """
        return source in self._refused

    def start(self, sources: Collection[Source]) -> bool:
        """Start pulling ``sources``, one after another, and return at once.

        Returns ``False``, and starts nothing, when a run is already under way,
        when none of the sources has a provider, or after :meth:`stop`.
        """
        with self._lock:
            wanted = [
                self._providers[source]
                for source in SOURCES
                if source in sources and source in self._providers
            ]
            if not wanted or self._stopped.is_set() or self.pulling:
                return False
            thread = threading.Thread(
                target=self._run,
                args=(wanted,),
                name="miles-calendar-pull",
                daemon=True,
            )
            thread.start()
            self._thread = thread
            return True

    def wait(self, timeout: float | None = None) -> bool:
        """Wait for the run under way. Returns ``False`` if it's still running."""
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        return not self.pulling

    def stop(self) -> None:
        """Ask the run to end and wait at most :data:`STOP_TIMEOUT` for it.

        A pull that is still waiting for its provider is left behind and writes
        nothing.
        """
        with self._lock:
            self._stopped.set()
        self.wait(STOP_TIMEOUT)

    def _run(self, providers: list[CalendarProvider]) -> None:
        for provider in providers:
            if self._stopped.is_set():
                return
            self._pull(provider)

    def _pull(self, provider: CalendarProvider) -> None:
        """Pull one source. No error leaves here, so the next one still runs."""
        source = provider.source
        attempted = base.utc_now()
        self._attempted[source] = attempted
        refused = False
        try:
            window = pull_window(local_today(zone=self._zone))
            result = pull_source(
                self._engine,
                provider,
                window,
                self._zone,
                stopped=self._stopped.is_set,
            )
            refused = result is not None and result.sign_in_refused
        except Exception as error:
            _LOG.warning("the %s pull failed: %s", source, type(error).__name__)
            if not self._stopped.is_set():
                record_failure(self._engine, source, attempted, "rejected")
        if refused:
            self._refused.add(source)
        else:
            self._refused.discard(source)
