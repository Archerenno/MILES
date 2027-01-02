"""Tests for ``MILES_VOICE`` and ``MILES_VOICE_KEY``."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from fake_claude_server import fake_settings
from miles import cli
from miles.config import VoiceKey, load_settings, parse_voice_key


def test_voice_is_off_with_the_copilot_key_by_default() -> None:
    settings = load_settings()
    assert settings.voice is False
    assert settings.voice_key == "copilot"


@pytest.mark.parametrize("text", ["copilot", " Copilot "])
def test_copilot_is_left_shift_windows_f23(text: str) -> None:
    assert parse_voice_key(text) == VoiceKey(
        frozenset({"shift", "win"}), "f23", copilot=True
    )


@pytest.mark.parametrize(
    ("text", "modifiers", "key"),
    [
        ("ctrl+alt+space", {"ctrl", "alt"}, "space"),
        (" Ctrl + Alt + Space ", {"ctrl", "alt"}, "space"),
        ("alt+ctrl+a", {"ctrl", "alt"}, "a"),
        ("win+z", {"win"}, "z"),
        ("ctrl+0", {"ctrl"}, "0"),
        ("alt+9", {"alt"}, "9"),
        ("ctrl+shift+f1", {"ctrl", "shift"}, "f1"),
        ("win+shift+f23", {"win", "shift"}, "f23"),
        ("ctrl+f24", {"ctrl"}, "f24"),
    ],
)
def test_modifiers_and_one_key(text: str, modifiers: set[str], key: str) -> None:
    assert parse_voice_key(text) == VoiceKey(frozenset(modifiers), key)


BAD_KEYS = [
    "",
    "   ",
    "space",
    "f23",
    "shift+a",
    "shift+space",
    "ctrl",
    "ctrl+alt",
    "ctrl+",
    "+a",
    "ctrl++a",
    "ctrl+ctrl+a",
    "ctrl+a+b",
    "a+ctrl",
    "control+a",
    "hyper+a",
    "ctrl+f0",
    "ctrl+f25",
    "ctrl+enter",
    "ctrl+copilot",
    "ctrl-alt-space",
]


@pytest.mark.parametrize("text", BAD_KEYS)
def test_a_bad_key_is_not_parsed(text: str) -> None:
    with pytest.raises(ValueError):
        parse_voice_key(text)


@pytest.mark.parametrize("value", ["", "shift+a", "nonsense"])
def test_a_bad_key_is_refused_even_with_voice_off(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("MILES_VOICE_KEY", value)
    with pytest.raises(ValidationError) as caught:
        load_settings()
    assert [error["loc"] for error in caught.value.errors()] == [("voice_key",)]


@pytest.mark.parametrize(
    ("variable", "value"),
    [("MILES_VOICE_KEY", "shift+a"), ("MILES_VOICE", "maybe")],
)
def test_a_bad_voice_setting_stops_miles_at_start(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    variable: str,
    value: str,
) -> None:
    monkeypatch.setenv(variable, value)
    assert cli.main(["serve"]) != 0
    shown = capsys.readouterr().err
    assert variable in shown
    assert "Fix it in .env or in the environment." in shown
    assert "Traceback" not in shown


def test_voice_can_be_turned_on_with_another_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MILES_VOICE", "true")
    monkeypatch.setenv("MILES_VOICE_KEY", "ctrl+alt+space")
    settings = load_settings()
    assert settings.voice is True
    assert settings.voice_key == "ctrl+alt+space"


def test_the_fake_servers_have_voice_off_whatever_is_set(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("MILES_VOICE", "true")
    monkeypatch.setenv("MILES_VOICE_KEY", "ctrl+alt+space")
    monkeypatch.setattr("tempfile.gettempdir", lambda: str(tmp_path))
    settings = fake_settings(
        tmp_path / "run" / "miles.db", tmp_path / "run" / "private", port=8765
    )
    assert settings.voice is False
    assert settings.voice_key == "copilot"
