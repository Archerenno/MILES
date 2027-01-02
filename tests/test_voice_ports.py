"""Tests for the voice ports, their absent versions and the factory."""

import logging
import sys

import pytest

from fake_voice import fake_ports
from miles.config import Settings
from miles.voice import absent
from miles.voice.factory import VoicePorts, build_ports, start_ports
from miles.voice.ports import PortUnavailable, TranscriberUnavailable

FIELDS = ["key_listener", "recorder", "transcriber", "speaker", "notifier"]
ABSENT = {
    "key_listener": absent.AbsentKeyListener,
    "recorder": absent.AbsentRecorder,
    "transcriber": absent.AbsentTranscriber,
    "speaker": absent.AbsentSpeaker,
    "notifier": absent.AbsentNotifier,
}


def _assert_all_absent(ports: VoicePorts) -> None:
    for name, kind in ABSENT.items():
        assert type(getattr(ports, name)) is kind


@pytest.mark.parametrize("platform", ["win32", "linux"])
@pytest.mark.parametrize("voice", [True, False])
def test_every_port_is_absent_for_now(
    monkeypatch: pytest.MonkeyPatch, platform: str, voice: bool
) -> None:
    settings = Settings(voice=voice)
    monkeypatch.setattr(sys, "platform", platform)
    _assert_all_absent(build_ports(settings))


def test_the_absent_ports_start_and_stop_without_a_notice() -> None:
    presses: list[None] = []
    ports, notices = start_ports(build_ports(Settings()), lambda: presses.append(None))
    assert notices == ()
    for name in FIELDS:
        getattr(ports, name).stop(0.1)
    assert presses == []


def test_the_absent_ports_do_nothing_or_say_why() -> None:
    ports = build_ports(Settings())
    assert ports.transcriber.status() == "not_installed"
    with pytest.raises(TranscriberUnavailable) as unheard:
        ports.transcriber.transcribe(b"\x00\x00")
    assert unheard.value.code == "not_installed"
    with pytest.raises(PortUnavailable) as deaf:
        ports.recorder.begin()
    assert deaf.value.notice == "microphone_unavailable"
    assert ports.recorder.end() == b""
    done: list[None] = []
    ports.speaker.speak("invented words", lambda: done.append(None))
    ports.speaker.cancel()
    assert done == [None]
    ports.notifier.notify("invented title", "invented body")


def test_starting_keeps_the_ports_that_start_and_connects_the_key() -> None:
    built = fake_ports()
    presses: list[None] = []
    ports, notices = start_ports(built, lambda: presses.append(None))
    assert (ports, notices) == (built, ())
    assert all(getattr(ports, name).started for name in FIELDS)
    ports.key_listener.press()
    assert presses == [None]


@pytest.mark.parametrize(
    ("failing", "notice"),
    [
        ("key_listener", "key_unavailable"),
        ("recorder", "microphone_unavailable"),
        ("transcriber", "transcriber_unavailable"),
        ("speaker", "speech_unavailable"),
        ("notifier", "notifications_unavailable"),
    ],
)
def test_a_port_that_fails_to_start_becomes_absent(
    caplog: pytest.LogCaptureFixture, failing: str, notice: str
) -> None:
    built = fake_ports()
    getattr(built, failing).fail = OSError("invented private detail")
    with caplog.at_level(logging.DEBUG):
        ports, notices = start_ports(built, lambda: None)
    assert notices == (notice,)
    assert type(getattr(ports, failing)) is ABSENT[failing]
    for name in FIELDS:
        if name != failing:
            assert getattr(ports, name) is getattr(built, name)
            assert getattr(ports, name).started
    assert notice in caplog.text
    assert "OSError" in caplog.text
    assert "invented private detail" not in caplog.text


def test_a_port_can_name_its_own_notice_and_every_failure_is_reported() -> None:
    built = fake_ports()
    built.recorder.fail = PortUnavailable("no_microphone")
    built.speaker.fail = RuntimeError()
    _, notices = start_ports(built, lambda: None)
    assert notices == ("no_microphone", "speech_unavailable")


def test_the_key_listener_starts_after_the_others() -> None:
    built = fake_ports()
    started: list[str] = []
    for name in FIELDS:
        port = getattr(built, name)
        port.start = lambda *_, name=name: started.append(name)
    start_ports(built, lambda: None)
    assert started[-1] == "key_listener"
    assert sorted(started) == sorted(FIELDS)
