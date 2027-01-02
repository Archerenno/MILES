"""The five interfaces voice is built on.

Every port has ``start`` and ``stop``. ``start`` returns within a bounded time
and, if it raises, leaves nothing running. ``stop`` returns within ``timeout``
seconds, is safe to call twice or without ``start``, and leaves no thread or
child process that could keep MILES alive.

Recorded audio is ``bytes`` of PCM in the format below, held in memory only.
"""

from collections.abc import Callable
from typing import Literal, Protocol

SAMPLE_RATE = 16_000
CHANNELS = 1
SAMPLE_WIDTH = 2
"""Bytes in a sample: signed 16-bit, little-endian."""

MAX_RECORDING_SECONDS = 60

TranscriberState = Literal["ready", "not_installed", "model_missing"]
UnavailableCode = Literal["not_installed", "model_missing"]


class PortUnavailable(Exception):
    """A port can't do its work. ``notice`` is a short code, never free text."""

    def __init__(self, notice: str) -> None:
        super().__init__(notice)
        self.notice = notice


class TranscriberUnavailable(Exception):
    """Speech can't be turned into text. ``code`` says why."""

    def __init__(self, code: UnavailableCode) -> None:
        super().__init__(code)
        self.code: UnavailableCode = code


class Port(Protocol):
    def stop(self, timeout: float) -> None: ...


class KeyListener(Port, Protocol):
    """Watches the talk key. One press starts a recording, the next ends it."""

    def start(self, on_press: Callable[[], None]) -> None:
        """Call ``on_press`` once per press; held-key repeats don't count.

        It is called on the listener's own thread and must return quickly.
        """


class Recorder(Port, Protocol):
    def start(self) -> None: ...

    def begin(self) -> None:
        """Open the microphone. Raises :class:`PortUnavailable` if it can't."""

    def end(self) -> bytes:
        """Close the microphone and hand over the audio, keeping no copy.

        It holds at most :data:`MAX_RECORDING_SECONDS`.
        """


class Transcriber(Port, Protocol):
    def start(self) -> None: ...

    def status(self) -> TranscriberState: ...

    def transcribe(self, pcm: bytes) -> str:
        """The words in ``pcm``. Raises :class:`TranscriberUnavailable`."""


class Speaker(Port, Protocol):
    def start(self) -> None: ...

    def speak(self, text: str, on_done: Callable[[], None]) -> None:
        """Start speaking and return at once.

        ``on_done`` is called exactly once, when the speech has finished, failed
        or been cut off. That may be on any thread, even before this returns.
        """

    def cancel(self) -> None:
        """Cut off any speech at once. Safe from any thread."""


class Notifier(Port, Protocol):
    def start(self) -> None: ...

    def notify(self, title: str, body: str) -> None:
        """Show a notification. Returns within a bounded time."""
