"""Fake voice ports: nothing is heard, recorded, spoken or shown.

Set ``fail`` to an exception to make ``start`` raise it.
"""

from collections import deque
from collections.abc import Callable

from miles.voice.factory import VoicePorts
from miles.voice.ports import TranscriberState, TranscriberUnavailable


class _Fake:
    def __init__(self) -> None:
        self.fail: Exception | None = None
        self.started = False
        self.stopped: list[float] = []

    def start(self) -> None:
        if self.fail is not None:
            raise self.fail
        self.started = True

    def stop(self, timeout: float) -> None:
        self.stopped.append(timeout)


class FakeKeyListener(_Fake):
    def __init__(self) -> None:
        super().__init__()
        self._on_press: Callable[[], None] | None = None

    def start(self, on_press: Callable[[], None]) -> None:
        super().start()
        self._on_press = on_press

    def press(self) -> None:
        assert self._on_press is not None, "the listener wasn't started"
        self._on_press()


class FakeRecorder(_Fake):
    """``end`` gives ``pcm``, half a second of silence unless changed."""

    def __init__(self) -> None:
        super().__init__()
        self.pcm = bytes(16_000)
        self.recording = False

    def begin(self) -> None:
        self.recording = True

    def end(self) -> bytes:
        self.recording = False
        return self.pcm


class FakeTranscriber(_Fake):
    """Gives the queued ``texts`` in turn, or raises while not ready."""

    def __init__(self) -> None:
        super().__init__()
        self.state: TranscriberState = "ready"
        self.texts: deque[str] = deque()
        self.heard: list[bytes] = []

    def status(self) -> TranscriberState:
        return self.state

    def transcribe(self, pcm: bytes) -> str:
        if self.state != "ready":
            raise TranscriberUnavailable(self.state)
        self.heard.append(pcm)
        return self.texts.popleft()


class FakeSpeaker(_Fake):
    """Speech lasts until ``finish`` or ``cancel``."""

    def __init__(self) -> None:
        super().__init__()
        self.spoken: list[str] = []
        self._on_done: Callable[[], None] | None = None

    def speak(self, text: str, on_done: Callable[[], None]) -> None:
        assert self._on_done is None, "already speaking"
        self.spoken.append(text)
        self._on_done = on_done

    def finish(self) -> None:
        on_done, self._on_done = self._on_done, None
        if on_done is not None:
            on_done()

    def cancel(self) -> None:
        self.finish()


class FakeNotifier(_Fake):
    def __init__(self) -> None:
        super().__init__()
        self.shown: list[tuple[str, str]] = []

    def notify(self, title: str, body: str) -> None:
        self.shown.append((title, body))


def fake_ports() -> VoicePorts:
    return VoicePorts(
        key_listener=FakeKeyListener(),
        recorder=FakeRecorder(),
        transcriber=FakeTranscriber(),
        speaker=FakeSpeaker(),
        notifier=FakeNotifier(),
    )
