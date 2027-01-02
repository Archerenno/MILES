"""Pick the ports for this computer, and start them."""

import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace

from miles.config import Settings
from miles.voice.absent import (
    AbsentKeyListener,
    AbsentNotifier,
    AbsentRecorder,
    AbsentSpeaker,
    AbsentTranscriber,
)
from miles.voice.ports import (
    KeyListener,
    Notifier,
    PortUnavailable,
    Recorder,
    Speaker,
    Transcriber,
)

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class VoicePorts:
    key_listener: KeyListener
    recorder: Recorder
    transcriber: Transcriber
    speaker: Speaker
    notifier: Notifier


def absent_ports() -> VoicePorts:
    return VoicePorts(
        key_listener=AbsentKeyListener(),
        recorder=AbsentRecorder(),
        transcriber=AbsentTranscriber(),
        speaker=AbsentSpeaker(),
        notifier=AbsentNotifier(),
    )


def build_ports(settings: Settings) -> VoicePorts:
    """The ports for this platform, not started.

    The Windows adapter is imported only on Windows with voice on.
    """
    if not settings.voice or sys.platform != "win32":
        return absent_ports()
    from miles.voice import windows

    return windows.build_ports(settings)


# Each port's field, and the notice when it fails without naming one.
_NOTICES = {
    "key_listener": "key_unavailable",
    "recorder": "microphone_unavailable",
    "transcriber": "transcriber_unavailable",
    "speaker": "speech_unavailable",
    "notifier": "notifications_unavailable",
}


def start_ports(
    ports: VoicePorts, on_press: Callable[[], None]
) -> tuple[VoicePorts, tuple[str, ...]]:
    """Start every port. One that fails is replaced by its absent version.

    Returns the ports to use and a notice code for each that failed. The key
    listener starts last, so that no press arrives before the others are ready.
    """
    absent = absent_ports()
    notices = []
    for name in ("recorder", "transcriber", "speaker", "notifier", "key_listener"):
        port = getattr(ports, name)
        try:
            if name == "key_listener":
                port.start(on_press)
            else:
                port.start()
        except Exception as error:
            notice = (
                error.notice if isinstance(error, PortUnavailable) else _NOTICES[name]
            )
            # The type only: an exception's text could hold private words.
            _log.warning("Voice: %s (%s)", notice, type(error).__name__)
            notices.append(notice)
            ports = replace(ports, **{name: getattr(absent, name)})
    return ports, tuple(notices)
