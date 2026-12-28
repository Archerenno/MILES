"""Tests for starting from a shortcut: one copy, message boxes and the shortcuts.

Windows itself is faked: its events, its window calls and PowerShell.
"""

import queue
import socket
import sqlite3
import subprocess
import sys
import threading
import types
from contextlib import closing
from pathlib import Path

import pytest

from conftest import SlowServer
from miles import cli, desktop, instance, shortcuts, update, win32, windowed
from miles.cli import main
from miles.config import Settings
from miles.db.migrate import migrate_to_head
from miles.server import HOST


class FakeEvents:
    """Named auto-reset events, shared by every "process" that holds this."""

    def __init__(self) -> None:
        self.events: dict[str, queue.Queue] = {}
        self.handles: dict[int, str] = {}
        self.closed: list[int] = []
        self.foreground = 0
        self.sets = 0

    def create(self, name: str) -> tuple[int, bool]:
        existed = any(
            held == name and handle not in self.closed
            for handle, held in self.handles.items()
        )
        if not existed:
            self.events[name] = queue.Queue()
        handle = len(self.handles) + 1
        self.handles[handle] = name
        return handle, existed

    def set(self, handle: int) -> None:
        self.sets += 1
        self.events[self.handles[handle]].put(True)

    def wait(self, handle: int) -> bool:
        return self.events[self.handles[handle]].get(timeout=5)

    def close(self, handle: int) -> None:
        self.closed.append(handle)

    def allow_foreground(self) -> None:
        self.foreground += 1


@pytest.fixture
def events(monkeypatch: pytest.MonkeyPatch) -> FakeEvents:
    """Makes ``instance.claim`` use fake events on any system."""
    fake = FakeEvents()
    claim = instance.claim
    monkeypatch.setattr(instance, "claim", lambda folder: claim(folder, fake))
    return fake


@pytest.fixture(autouse=True)
def offers(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    """Replaces the update check. Holds ``minimised`` for each time it was made."""
    made: list[bool] = []

    def offer(root: Path, minimised: bool) -> bool:
        made.append(minimised)
        return False

    monkeypatch.setattr(update, "offer", offer)
    return made


@pytest.fixture
def port(monkeypatch: pytest.MonkeyPatch, free_port: int) -> int:
    monkeypatch.setenv("MILES_PORT", str(free_port))
    return free_port


@pytest.fixture
def messages(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replaces the message box. Holds each message."""
    shown: list[str] = []
    monkeypatch.setattr(win32, "show_message", shown.append)
    return shown


@pytest.fixture
def window(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    calls: list[dict] = []
    monkeypatch.setattr(
        desktop, "open_window", lambda *args, **kwargs: calls.append(kwargs)
    )
    return calls


# One copy


@pytest.mark.parametrize("argv, asked", [([], 1), (["--minimised"], 0)])
def test_a_second_start_asks_the_first_to_show_and_starts_nothing(
    argv,
    asked,
    events: FakeEvents,
    port: int,
    settings: Settings,
    window,
    messages,
    offers,
) -> None:
    with instance.claim(settings.private_dir) as first, socket.socket() as other:
        # The first copy holds the port; the second must not even try it.
        other.bind((HOST, port))
        other.listen()
        shown = threading.Event()
        first.on_ask(shown.set)
        assert windowed.main(argv) == 0
        assert events.sets == asked
        assert events.foreground == asked
        assert shown.wait(5 if asked else 0.2) is bool(asked)
    assert window == []
    assert offers == []


@pytest.mark.parametrize("argv, minimised", [([], False), (["--minimised"], True)])
def test_a_first_start_offers_an_update_then_opens(
    argv, minimised, port: int, window, offers, messages
) -> None:
    assert windowed.main(argv) == 0
    assert offers == [minimised]
    assert len(window) == 1


def test_an_update_starts_instead_of_miles(
    monkeypatch: pytest.MonkeyPatch, port: int, settings: Settings, window, messages
) -> None:
    monkeypatch.setattr(update, "offer", lambda root, minimised: True)
    assert windowed.main([]) == 0
    assert window == messages == []
    assert not settings.db_path.exists()
    assert messages == []
    assert not settings.db_path.exists()


def test_a_request_made_before_the_window_exists_is_kept(
    events: FakeEvents, tmp_path: Path
) -> None:
    shown: queue.Queue = queue.Queue()

    def show() -> None:
        shown.put(True)
        raise OSError("made-up")  # must not stop later requests

    with instance.claim(tmp_path) as first:
        with instance.claim(tmp_path) as second:
            assert not second.first
            second.ask_to_show()
            first.on_ask(show)
            assert shown.get(timeout=5)
            second.ask_to_show()
            assert shown.get(timeout=5)
    assert shown.empty()  # closing is not a request
    assert sorted(events.closed) == [1, 2]


def test_the_claim_is_released_so_the_next_start_is_first(
    events: FakeEvents, port: int, window, messages
) -> None:
    assert windowed.main([]) == 0
    assert windowed.main([]) == 0
    assert len(window) == 2
    assert events.sets == 0


def test_each_private_folder_has_its_own_window(
    events: FakeEvents, tmp_path: Path
) -> None:
    with instance.claim(tmp_path / "a") as a, instance.claim(tmp_path / "b") as b:
        assert a.first and b.first
    name = instance.event_name(tmp_path / "a")
    assert name == instance.event_name(tmp_path / "b" / ".." / "a")
    assert name.startswith("Local\\MILES-")
    assert str(tmp_path) not in name


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has real events")
def test_without_windows_every_start_is_first(tmp_path: Path) -> None:
    with instance.claim(tmp_path) as a, instance.claim(tmp_path) as b:
        assert a.first and b.first
        a.on_ask(lambda: None)
        b.ask_to_show()


def test_a_refused_event_leaves_the_port_check_to_stop_a_second_copy(
    tmp_path: Path,
) -> None:
    refused = types.SimpleNamespace(create=lambda name: (None, False))
    with instance.claim(tmp_path, refused) as claim:
        assert claim.first
        claim.on_ask(lambda: None)


# The window


class FakeHook(list):
    def __iadd__(self, function):
        self.append(function)
        return self


@pytest.mark.parametrize("minimised", [False, True])
def test_the_window_starts_as_asked_and_is_raised_on_request(
    minimised: bool,
    monkeypatch: pytest.MonkeyPatch,
    events: FakeEvents,
    port: int,
    settings: Settings,
    messages,
) -> None:
    raised: queue.Queue = queue.Queue()
    monkeypatch.setattr(win32, "raise_window", raised.put)
    hook = FakeHook()
    options = {}
    handle = types.SimpleNamespace(ToInt64=lambda: 4242)
    fake_window = types.SimpleNamespace(
        events=types.SimpleNamespace(shown=hook),
        native=types.SimpleNamespace(Handle=handle),
    )

    def create_window(title, url, **kwargs):
        options.update(kwargs)
        return fake_window

    def start(**kwargs) -> None:
        (listen,) = hook
        listen()
        with instance.claim(settings.private_dir) as second:
            second.ask_to_show()
        assert raised.get(timeout=5) == 4242

    webview = types.SimpleNamespace(
        settings={}, create_window=create_window, start=start
    )
    monkeypatch.setitem(sys.modules, "webview", webview)
    assert windowed.main(["--minimised"] if minimised else []) == 0
    assert messages == []
    assert options["minimized"] is minimised


# Errors with no terminal


def test_a_taken_port_is_shown_in_a_message_box(
    port: int, window, messages, capsys
) -> None:
    with socket.socket() as other:
        other.bind((HOST, port))
        other.listen()
        assert windowed.main([]) == 1
    (message,) = messages
    assert message.startswith(f"MILES could not start: port {port} ")
    assert capsys.readouterr().err == ""


def test_a_database_that_cannot_be_opened_is_shown_in_a_message_box(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, port: int, window, messages
) -> None:
    broken = tmp_path / "broken.db"
    broken.write_bytes(b"not a database, made up " * 100)
    monkeypatch.setenv("MILES_DB_PATH", str(broken))
    assert windowed.main([]) == 1
    (message,) = messages
    assert message.startswith("MILES could not start: ")
    assert "database" in message
    assert "made up" not in message
    assert window == []


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_server_failure_does_not_point_at_output_nobody_saw(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, port: int, window, messages
) -> None:
    class Server(SlowServer):
        # Ends at once, and the app kept no error to describe.
        state = types.SimpleNamespace(startup_error=None)
        config = types.SimpleNamespace(app=types.SimpleNamespace(state=state))

        def run(self, sockets: list) -> None:
            pass

    monkeypatch.setattr(cli, "build_server", lambda settings: Server())
    assert windowed.main([]) == 1
    assert messages == [f"MILES could not start: {cli.SERVER_FAILED_UNSEEN}"]


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_locked_database_inside_the_server_is_shown_in_a_message_box(
    settings: Settings, port: int, window, messages
) -> None:
    # A write lock lets the upgrade check read, so the app's own start hits it.
    migrate_to_head(settings)
    with closing(sqlite3.connect(settings.db_path, isolation_level=None)) as other:
        other.execute("BEGIN IMMEDIATE")
        assert windowed.main([]) == 1
    assert messages == [
        f"MILES could not start: The MILES database at {settings.db_path} is locked, "
        "so close the other program that is using it, or the other copy of MILES, "
        "and start MILES again."
    ]
    assert window == []


def test_an_unexpected_error_shows_only_its_type(
    monkeypatch: pytest.MonkeyPatch, messages
) -> None:
    def fail() -> None:
        raise ValueError("made-up-secret")

    monkeypatch.setattr(cli, "_load_settings", fail)
    assert windowed.main([]) == 1
    assert messages == ["MILES stopped because of an unexpected error (ValueError)."]


def test_it_runs_with_no_output_streams_as_under_pythonw(
    monkeypatch: pytest.MonkeyPatch, port: int, window, messages
) -> None:
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    try:
        assert windowed.main([]) == 0
    finally:
        sys.stdout.close()
        sys.stderr.close()
    assert messages == []
    assert len(window) == 1


# Shortcuts


@pytest.fixture
def windows(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> types.SimpleNamespace:
    """Pretends to be Windows: an ``APPDATA``, a ``pythonw.exe`` and PowerShell."""
    appdata = tmp_path / "o'brien $(x)" / "AppData"
    scripts = tmp_path / "venv"
    scripts.mkdir()
    (scripts / "pythonw.exe").touch()
    calls: list = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        Path(kwargs["env"]["SHORTCUT_PATH"]).touch()

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(scripts / "python.exe"))
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setattr(shortcuts.subprocess, "run", run)
    programs = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    return types.SimpleNamespace(
        calls=calls,
        scripts=scripts,
        menu=programs / "MILES.lnk",
        startup=programs / "Startup" / "MILES (start with Windows).lnk",
    )


def test_add_makes_both_shortcuts_and_remove_leaves_none(windows, capsys) -> None:
    assert main(["shortcuts", "add"]) == 0
    assert windows.menu.is_file() and windows.startup.is_file()
    menu, startup = (kwargs["env"] for _, kwargs in windows.calls)
    assert menu["SHORTCUT_PATH"] == str(windows.menu)
    assert startup["SHORTCUT_PATH"] == str(windows.startup)
    assert menu["SHORTCUT_TARGET"] == str(windows.scripts / "pythonw.exe")
    assert menu["SHORTCUT_ARGUMENTS"] == "-m miles.windowed"
    assert startup["SHORTCUT_ARGUMENTS"] == "-m miles.windowed --minimised"
    assert Path(menu["SHORTCUT_FOLDER"], "pyproject.toml").is_file()
    for command, kwargs in windows.calls:
        assert "o'brien" not in " ".join(command)  # values are never script text
        assert kwargs["check"] is True

    assert main(["shortcuts", "remove"]) == 0
    assert not windows.menu.exists() and not windows.startup.exists()
    assert f"Removed {windows.startup}" in capsys.readouterr().out
    assert main(["shortcuts", "remove"]) == 0
    assert "no MILES shortcuts" in capsys.readouterr().out


def test_powershell_is_not_given_the_module_path_of_another_version(
    windows, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PSModulePath", "made-up")

    assert main(["shortcuts", "add"]) == 0

    assert len(windows.calls) == 2
    for _, kwargs in windows.calls:
        assert "PSMODULEPATH" not in {name.upper() for name in kwargs["env"]}


def test_add_without_pythonw_changes_nothing(windows, capsys) -> None:
    (windows.scripts / "pythonw.exe").unlink()
    assert main(["shortcuts", "add"]) == 1
    assert "npm run setup" in capsys.readouterr().err
    assert windows.calls == []
    assert not windows.menu.parent.exists()


def test_a_failing_powershell_shows_only_the_error_type(
    windows, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    def fail(command, **kwargs):
        raise subprocess.CalledProcessError(1, command, stderr=b"made-up-secret")

    monkeypatch.setattr(shortcuts.subprocess, "run", fail)
    assert main(["shortcuts", "add"]) == 1
    err = capsys.readouterr().err
    assert "(CalledProcessError)" in err
    assert "made-up-secret" not in err


def test_remove_tries_both_and_reports_what_is_left(windows, capsys) -> None:
    windows.menu.mkdir(parents=True)  # unlink can't delete a folder
    windows.startup.parent.mkdir()
    windows.startup.touch()
    assert main(["shortcuts", "remove"]) == 1
    assert str(windows.menu) in capsys.readouterr().err
    assert not windows.startup.exists()


@pytest.mark.parametrize("action", ["add", "remove"])
def test_shortcuts_need_windows(
    action, windows, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert main(["shortcuts", action]) == 1
    assert "need Windows" in capsys.readouterr().err
    assert windows.calls == []


def test_starting_miles_never_touches_the_shortcuts(
    monkeypatch: pytest.MonkeyPatch, port: int, window, events, messages
) -> None:
    calls: list = []
    for name in ("add", "remove"):
        monkeypatch.setattr(shortcuts, name, lambda *args: calls.append(args))
    assert windowed.main([]) == 0
    assert calls == []
