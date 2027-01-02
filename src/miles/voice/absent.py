"""The ports used where there is no real one, or when a real one fails to start."""

from collections.abc import Callable

from miles.voice.ports import (
    PortUnavailable,
    TranscriberState,
    TranscriberUnavailable,
)


class _Absent:
    def stop(self, timeout: float) -> None:
        pass


class AbsentKeyListener(_Absent):
    def start(self, on_press: Callable[[], None]) -> None:
        pass


class AbsentRecorder(_Absent):
    def start(self) -> None:
        pass

    def begin(self) -> None:
        raise PortUnavailable("microphone_unavailable")

    def end(self) -> bytes:
        return b""


class AbsentTranscriber(_Absent):
    def start(self) -> None:
        pass

    def status(self) -> TranscriberState:
        return "not_installed"

    def transcribe(self, pcm: bytes) -> str:
        raise TranscriberUnavailable("not_installed")


class AbsentSpeaker(_Absent):
    def start(self) -> None:
        pass

    def speak(self, text: str, on_done: Callable[[], None]) -> None:
        on_done()

    def cancel(self) -> None:
        pass


class AbsentNotifier(_Absent):
    def start(self) -> None:
        pass

    def notify(self, title: str, body: str) -> None:
        pass
