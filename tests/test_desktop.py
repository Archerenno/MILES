"""Tests for ``miles.desktop``. No test opens a real window."""

import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from conftest import SRC, SlowServer, imported_names, lose_connections
from miles import desktop
from miles.config import Settings
from miles.server import bind_socket, build_server

STYLES = SRC.parent / "frontend" / "src" / "styles.css"


@pytest.fixture
def desktop_settings(tmp_path: Path, free_port: int) -> Settings:
    return Settings(
        db_path=tmp_path / "miles.db", private_dir=tmp_path / "private", port=free_port
    )


@pytest.fixture
def storage_dir(tmp_path: Path) -> Path:
    """The folder WebView2 would use. It doesn't exist yet; its parent does."""
    (tmp_path / "private").mkdir()
    return tmp_path / "private" / "webview"


@pytest.fixture
def open_window(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Replaces the window."""
    stub = Mock()
    monkeypatch.setattr(desktop, "open_window", stub)
    return stub


def _assert_stopped(port: int, threads_before: set[threading.Thread]) -> None:
    # The server tells its request threads to stop, but doesn't wait for them.
    for thread in set(threading.enumerate()) - threads_before:
        if thread.name == "AnyIO worker thread":
            thread.join(timeout=10)
    assert set(threading.enumerate()) <= threads_before
    bind_socket(port).close()


# Running the server and the window


def test_the_window_opens_on_a_ready_server_which_stops_when_it_closes(
    desktop_settings: Settings, storage_dir: Path, open_window: Mock
) -> None:
    seen = []

    def look(url: str, storage: Path, **kwargs) -> None:
        seen.append(threading.current_thread())
        seen.append(httpx.get(f"{url}api/health", trust_env=False).status_code)

    open_window.side_effect = look
    threads = set(threading.enumerate())
    port = desktop_settings.port
    with bind_socket(port) as sock:
        desktop.run(build_server(desktop_settings), sock, storage_dir)
    assert seen == [threading.main_thread(), 200]
    open_window.assert_called_once_with(
        f"http://127.0.0.1:{port}/",
        storage_dir,
        minimised=False,
        claim=None,
        icon=None,
    )
    _assert_stopped(port, threads)


def test_a_lost_connection_does_not_hold_up_closing(
    monkeypatch: pytest.MonkeyPatch,
    desktop_settings: Settings,
    storage_dir: Path,
    open_window: Mock,
    capsys,
) -> None:
    lose_connections(monkeypatch)
    closed_at = []
    open_window.side_effect = lambda *args, **kwargs: closed_at.append(time.monotonic())
    threads = set(threading.enumerate())
    with bind_socket(desktop_settings.port) as sock:
        desktop.run(build_server(desktop_settings), sock, storage_dir)
    assert time.monotonic() - closed_at[0] < desktop.STOP_TIMEOUT / 2
    _assert_stopped(desktop_settings.port, threads)
    log = capsys.readouterr().err
    assert "timeout graceful shutdown exceeded" in log  # the wait was really forced
    assert "Application shutdown complete" in log


def test_a_window_error_keeps_only_the_type_and_stops_the_server(
    desktop_settings: Settings, storage_dir: Path, open_window: Mock
) -> None:
    open_window.side_effect = ValueError("made-up-secret")
    threads = set(threading.enumerate())
    with bind_socket(desktop_settings.port) as sock:
        with pytest.raises(desktop.WindowError) as caught:
            desktop.run(build_server(desktop_settings), sock, storage_dir)
    assert caught.value.kind == "ValueError"
    assert "made-up-secret" not in str(caught.value)
    _assert_stopped(desktop_settings.port, threads)


# uvicorn ends its thread with SystemExit, which Python ignores but pytest reports.
@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_server_that_fails_to_start_opens_no_window(
    tmp_path: Path, free_port: int, storage_dir: Path, open_window: Mock
) -> None:
    settings = Settings(db_path=tmp_path, port=free_port)  # a folder, not a file
    threads = set(threading.enumerate())
    start = time.monotonic()
    with bind_socket(free_port) as sock:
        with pytest.raises(desktop.ServerNotReadyError) as caught:
            desktop.run(build_server(settings), sock, storage_dir)
    assert not caught.value.timed_out
    assert time.monotonic() - start < desktop.READY_TIMEOUT
    open_window.assert_not_called()
    _assert_stopped(free_port, threads)


def test_a_server_that_is_too_slow_opens_no_window(
    monkeypatch: pytest.MonkeyPatch,
    free_port: int,
    storage_dir: Path,
    open_window: Mock,
) -> None:
    monkeypatch.setattr(desktop, "READY_TIMEOUT", 0.2)
    threads = set(threading.enumerate())
    with bind_socket(free_port) as sock:
        with pytest.raises(desktop.ServerNotReadyError) as caught:
            desktop.run(SlowServer(), sock, storage_dir)
    assert caught.value.timed_out
    open_window.assert_not_called()
    _assert_stopped(free_port, threads)


def test_a_started_server_without_a_healthy_database_opens_no_window(
    monkeypatch: pytest.MonkeyPatch,
    desktop_settings: Settings,
    storage_dir: Path,
    open_window: Mock,
) -> None:
    # A page that isn't there answers 404, so the server is up but not healthy.
    real_answers = desktop._answers
    monkeypatch.setattr(desktop, "_answers", lambda url: real_answers(f"{url}/nope"))
    monkeypatch.setattr(desktop, "READY_TIMEOUT", 1.0)
    server = build_server(desktop_settings)
    threads = set(threading.enumerate())
    with bind_socket(desktop_settings.port) as sock:
        with pytest.raises(desktop.ServerNotReadyError) as caught:
            desktop.run(server, sock, storage_dir)
    assert server.started
    assert caught.value.timed_out
    open_window.assert_not_called()
    _assert_stopped(desktop_settings.port, threads)


def test_the_health_check_ignores_proxy_settings(
    monkeypatch: pytest.MonkeyPatch,
    desktop_settings: Settings,
    storage_dir: Path,
    open_window: Mock,
) -> None:
    with socket.socket() as closed:  # bound but not listening: refuses everyone
        closed.bind(("127.0.0.1", 0))
        proxy = f"http://127.0.0.1:{closed.getsockname()[1]}"
        monkeypatch.setenv("http_proxy", proxy)
        monkeypatch.delenv("no_proxy", raising=False)
        monkeypatch.setattr(desktop, "READY_TIMEOUT", 5.0)
        with bind_socket(desktop_settings.port) as sock:
            desktop.run(build_server(desktop_settings), sock, storage_dir)
    open_window.assert_called_once()


# The storage folder, which pywebview deletes on exit


def _nothing(storage_dir: Path) -> None:
    pass


def _empty(storage_dir: Path) -> None:
    storage_dir.mkdir()


def _leftover(storage_dir: Path) -> None:
    (storage_dir / "EBWebView" / "Default").mkdir(parents=True)
    (storage_dir / "EBWebView" / "Local State").write_text("{}", encoding="utf-8")


@pytest.mark.parametrize("make", [_nothing, _empty, _leftover])
def test_a_safe_storage_folder_is_accepted(
    storage_dir: Path, open_window: Mock, free_port: int, make
) -> None:
    make(storage_dir)
    server = SlowServer()
    server.started = True
    with bind_socket(free_port) as sock:
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(desktop, "_answers", lambda url: True)
            desktop.run(server, sock, storage_dir)
    open_window.assert_called_once()


def _link(link: Path, target: Path) -> None:
    """Make ``link`` point at the folder ``target``, in any way this system allows."""
    if sys.platform == "win32":
        # A junction. Unlike a symbolic link, it needs no special permission.
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            check=True,
            capture_output=True,
        )
    else:
        link.symlink_to(target, target_is_directory=True)


def _file(storage_dir: Path) -> None:
    storage_dir.write_text("made-up", encoding="utf-8")


def _other_file(storage_dir: Path) -> None:
    storage_dir.mkdir()
    (storage_dir / "keep.txt").write_text("made-up", encoding="utf-8")


def _other_folder(storage_dir: Path) -> None:
    (storage_dir / "notes").mkdir(parents=True)


def _leftover_and_other_file(storage_dir: Path) -> None:
    _leftover(storage_dir)
    (storage_dir / "keep.txt").write_text("made-up", encoding="utf-8")


def _file_named_like_a_leftover(storage_dir: Path) -> None:
    storage_dir.mkdir()
    (storage_dir / "EBWebView").write_text("made-up", encoding="utf-8")


def _link_to_an_empty_folder(storage_dir: Path) -> None:
    target = storage_dir.parent / "elsewhere"
    target.mkdir()
    _link(storage_dir, target)


def _link_to_a_leftover(storage_dir: Path) -> None:
    target = storage_dir.parent / "elsewhere"
    _leftover(target)
    _link(storage_dir, target)


def _link_to_nothing(storage_dir: Path) -> None:
    _link_to_an_empty_folder(storage_dir)
    (storage_dir.parent / "elsewhere").rmdir()


def _leftover_that_is_a_link(storage_dir: Path) -> None:
    target = storage_dir.parent / "elsewhere"
    target.mkdir()
    (target / "keep.txt").write_text("made-up", encoding="utf-8")
    storage_dir.mkdir()
    _link(storage_dir / "EBWebView", target)


def _snapshot(folder: Path) -> dict[str, str | None]:
    """Every path below ``folder``, with the text of files."""
    return {
        str(path.relative_to(folder)): (
            path.read_text(encoding="utf-8") if path.is_file() else None
        )
        for path in folder.rglob("*")
    }


@pytest.mark.parametrize(
    "make",
    [
        _file,
        _other_file,
        _other_folder,
        _leftover_and_other_file,
        _file_named_like_a_leftover,
        _link_to_an_empty_folder,
        _link_to_a_leftover,
        _link_to_nothing,
        _leftover_that_is_a_link,
    ],
)
def test_an_unsafe_storage_folder_is_refused_and_left_alone(
    storage_dir: Path, open_window: Mock, free_port: int, make
) -> None:
    make(storage_dir)
    before = _snapshot(storage_dir.parent)
    assert before
    server = Mock()
    with bind_socket(free_port) as sock, pytest.raises(desktop.StorageDirError):
        desktop.run(server, sock, storage_dir)
    server.run.assert_not_called()
    open_window.assert_not_called()
    assert _snapshot(storage_dir.parent) == before


@pytest.mark.parametrize("method", ["lstat", "iterdir"])
def test_a_storage_folder_that_cannot_be_read_is_refused(
    monkeypatch: pytest.MonkeyPatch,
    storage_dir: Path,
    open_window: Mock,
    free_port: int,
    method: str,
) -> None:
    # Raised by hand: file permissions work differently on Windows and Linux.
    storage_dir.mkdir()
    real = getattr(Path, method)

    def refuse(path: Path, *args, **kwargs):
        if path == storage_dir:
            raise PermissionError(13, "made-up-secret")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(Path, method, refuse)
    with bind_socket(free_port) as sock, pytest.raises(desktop.StorageDirError):
        desktop.run(Mock(), sock, storage_dir)
    open_window.assert_not_called()


# The window itself


def test_open_window_uses_exactly_the_planned_settings(
    monkeypatch: pytest.MonkeyPatch, storage_dir: Path
) -> None:
    # Any other call, such as one that gives the page Python functions, fails.
    calls = []
    webview = SimpleNamespace(
        settings={},
        create_window=lambda *args, **kwargs: calls.append(("create", args, kwargs)),
        start=lambda *args, **kwargs: calls.append(("start", args, kwargs)),
    )
    monkeypatch.setitem(sys.modules, "webview", webview)
    desktop.open_window("http://127.0.0.1:1234/", storage_dir)
    assert webview.settings == {
        "ALLOW_DOWNLOADS": False,
        "ALLOW_FILE_URLS": False,
        "OPEN_EXTERNAL_LINKS_IN_BROWSER": True,
    }
    assert calls == [
        (
            "create",
            ("MILES", "http://127.0.0.1:1234/"),
            {
                "width": 1280,
                "height": 800,
                "min_size": (800, 600),
                "background_color": "#1a1b1d",
                "text_select": True,
                "minimized": False,
            },
        ),
        (
            "start",
            (),
            {"private_mode": True, "storage_path": str(storage_dir), "icon": None},
        ),
    ]


def test_the_window_background_is_the_page_colour() -> None:
    styles = STYLES.read_text(encoding="utf-8")
    assert re.findall(r"--color-bg: (#\w+);", styles) == [desktop.BACKGROUND]


# What may import what


def test_lower_layers_never_import_the_window_or_the_command() -> None:
    package = SRC / "miles"
    paths = [package / "config.py", package / "server.py"]
    for folder in ("db", "api"):
        paths += sorted((package / folder).rglob("*.py"))
    assert len(paths) > 4
    banned = ("miles.desktop", "miles.cli", "webview")
    offenders = [
        f"{path.relative_to(SRC)}: {name}"
        for path in paths
        for name in imported_names(path)
        if any(name == b or name.startswith(f"{b}.") for b in banned)
    ]
    assert offenders == []


def test_desktop_never_imports_the_command() -> None:
    names = imported_names(SRC / "miles" / "desktop.py")
    assert not [name for name in names if name.startswith("miles.cli")]
