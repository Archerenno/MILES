"""Tests for the ``miles`` command. Every server here runs on a temporary database."""

import os
import signal
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from importlib.metadata import entry_points
from pathlib import Path

import httpx
import pytest

from conftest import SlowServer
from miles import cli, config, desktop
from miles.api import app as app_module
from miles.cli import main
from miles.config import Settings
from miles.db.migrate import migrate_to_head
from miles.privatefiles import check_private_dir
from miles.server import HOST, bind_socket

FAKE_KEY = "sk-ant-invented-000"
FAKE_APPLE_ID = "someone@example.invalid"
FAKE_APP_PASSWORD = "abcd-efgh-ijkl-mnop"


@pytest.fixture
def port(monkeypatch: pytest.MonkeyPatch, free_port: int) -> int:
    """A free port, set as ``MILES_PORT``."""
    monkeypatch.setenv("MILES_PORT", str(free_port))
    return free_port


def _assert_port_is_free(port: int) -> None:
    bind_socket(port).close()


def test_the_console_script_runs_main() -> None:
    (script,) = entry_points(group="console_scripts", name="miles")
    assert script.load() is main


def test_an_unknown_command_is_a_usage_error(capsys) -> None:
    with pytest.raises(SystemExit) as caught:
        main(["nope"])
    assert caught.value.code == 2
    assert "usage: miles" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [["--help"], ["serve", "--help"]])
def test_help_exits_with_0(argv, capsys) -> None:
    with pytest.raises(SystemExit) as caught:
        main(argv)
    assert caught.value.code == 0
    assert "usage: miles" in capsys.readouterr().out


def test_help_mentions_the_window_and_serve(capsys) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])
    description = capsys.readouterr().out.partition("positional arguments")[0]
    assert "window" in description
    assert '"miles serve"' in description


def test_a_port_in_use_is_reported_before_the_database_is_opened(
    port: int, settings: Settings, capsys
) -> None:
    with socket.socket() as other:
        other.bind((HOST, port))
        other.listen()
        assert main(["serve"]) == 1
    out, err = capsys.readouterr()
    assert err.startswith(f"MILES could not start: port {port} ")
    assert "MILES_PORT" in err
    assert "Traceback" not in err
    assert out == ""
    assert not settings.db_path.exists()


@pytest.mark.parametrize("value", ["abc", "", "0", "70000"])
def test_a_bad_port_setting_is_named_but_its_value_is_not_shown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys, value: str
) -> None:
    # Without this, a value wrongly accepted could start a server that never stops.
    monkeypatch.setattr(cli, "bind_socket", lambda port: pytest.fail("accepted"))
    monkeypatch.setenv("MILES_PORT", value)
    assert main(["serve"]) == 1
    out, err = capsys.readouterr()
    assert err == (
        "MILES could not start: MILES_PORT must be a whole number from 1 to 65535.\n"
        "Fix it in .env or in the environment.\n"
    )
    assert out == ""
    assert list(tmp_path.iterdir()) == []


def test_any_other_bad_setting_is_named_but_its_value_is_not_shown(
    monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    def load_bad_settings() -> Settings:
        return Settings(db_path=["made-up-secret"], port="made-up-port")

    monkeypatch.setattr(cli, "load_settings", load_bad_settings)
    assert main(["serve"]) == 1
    err = capsys.readouterr().err
    assert "MILES_DB_PATH: " in err
    assert "MILES_PORT must be" in err
    assert "made-up" not in err


def test_a_bad_ai_cap_and_rate_are_named_but_no_value_or_key_is_shown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys
) -> None:
    monkeypatch.setattr(cli, "bind_socket", lambda port: pytest.fail("accepted"))
    monkeypatch.setenv("MILES_ANTHROPIC_API_KEY", FAKE_KEY)
    monkeypatch.setenv("MILES_AI_MONTHLY_CAP_NZD", "0")
    monkeypatch.setenv("MILES_AI_NZD_PER_USD", "-7.77")
    assert main(["serve"]) == 1
    out, err = capsys.readouterr()
    assert err.startswith("MILES could not start: ")
    assert "MILES_AI_MONTHLY_CAP_NZD: " in err
    assert "MILES_AI_NZD_PER_USD: " in err
    assert err.endswith("Fix it in .env or in the environment.\n")
    assert "-7.77" not in err
    assert FAKE_KEY not in err
    assert out == ""
    assert list(tmp_path.iterdir()) == []


def test_a_bad_ai_cap_is_named_but_no_icloud_value_is_shown(
    monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.setattr(cli, "bind_socket", lambda port: pytest.fail("accepted"))
    monkeypatch.setenv("MILES_ICLOUD_USERNAME", FAKE_APPLE_ID)
    monkeypatch.setenv("MILES_ICLOUD_APP_PASSWORD", FAKE_APP_PASSWORD)
    monkeypatch.setenv("MILES_AI_MONTHLY_CAP_NZD", "0")
    assert main(["serve"]) == 1
    out, err = capsys.readouterr()
    assert "MILES_AI_MONTHLY_CAP_NZD: " in err
    assert FAKE_APPLE_ID not in out + err
    assert FAKE_APP_PASSWORD not in out + err


def test_a_bad_icloud_setting_is_named_but_its_value_is_not_shown(
    monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    def load_bad_settings() -> Settings:
        return Settings(
            icloud_username=["made-up-secret"],
            icloud_app_password=["made-up-secret"],
        )

    # If the settings were accepted, a real server would start and hang the test.
    monkeypatch.setattr(cli, "bind_socket", lambda port: pytest.fail("accepted"))
    monkeypatch.setattr(cli, "load_settings", load_bad_settings)
    assert main(["serve"]) == 1
    out, err = capsys.readouterr()
    assert "MILES_ICLOUD_USERNAME: " in err
    assert "MILES_ICLOUD_APP_PASSWORD: " in err
    assert "made-up" not in out + err


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        # The key pasted on the expiry line by mistake.
        ("MILES_GARMIN_KEY_EXPIRES", "invented-garmin-key-000"),
        ("MILES_AI_MONTHLY_CAP_NZD", "0"),
    ],
)
def test_a_start_error_never_shows_the_garmin_key(
    monkeypatch: pytest.MonkeyPatch, capsys, variable: str, value: str
) -> None:
    monkeypatch.setattr(cli, "bind_socket", lambda port: pytest.fail("accepted"))
    monkeypatch.setenv("MILES_GARMIN_API_KEY", "invented-garmin-key-000")
    monkeypatch.setenv(variable, value)
    assert main(["serve"]) == 1
    out, err = capsys.readouterr()
    assert f"{variable}: " in err
    assert "invented-garmin-key" not in out + err


@pytest.mark.parametrize("encoding", ["utf-16", "latin-1"])
def test_an_env_file_that_is_not_utf8_is_reported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys, encoding: str
) -> None:
    monkeypatch.setattr(cli, "bind_socket", lambda port: pytest.fail("accepted"))
    env_file = tmp_path / ".env"
    env_file.write_text("MILES_PORT=8765\nOTHER=made-up-sécret\n", encoding=encoding)
    monkeypatch.setattr(config, "default_env_file", lambda: env_file)
    assert main(["serve"]) == 1
    out, err = capsys.readouterr()
    assert err == (
        "MILES could not start: the .env file is not valid UTF-8 text. "
        "Save it again as UTF-8.\n"
    )
    assert out == ""
    assert list(tmp_path.iterdir()) == [env_file]


def test_an_env_file_that_cannot_be_read_is_reported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys
) -> None:
    # Raised by hand: file permissions work differently on Windows and Linux.
    def refuse() -> Settings:
        raise PermissionError(13, "made-up-secret", "made-up-path")

    monkeypatch.setattr(cli, "bind_socket", lambda port: pytest.fail("accepted"))
    monkeypatch.setattr(cli, "load_settings", refuse)
    assert main(["serve"]) == 1
    out, err = capsys.readouterr()
    assert err == (
        "MILES could not start: the .env file could not be read (PermissionError). "
        "Check that you have permission to read it and that no other program has it "
        "locked.\n"
    )
    assert out == ""
    assert list(tmp_path.iterdir()) == []


def test_an_unusable_database_path_is_reported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, port: int, capsys
) -> None:
    monkeypatch.setenv("MILES_DB_PATH", str(tmp_path))
    assert main(["serve"]) == 1
    out, err = capsys.readouterr()
    assert out == f"MILES database: {tmp_path}\n"
    assert err == (
        "MILES could not start: Could not set up the MILES database at "
        f"{tmp_path}: the path is a directory, not a file. Check MILES_DB_PATH.\n"
    )
    _assert_port_is_free(port)


def test_any_other_upgrade_error_shows_only_its_type(
    monkeypatch: pytest.MonkeyPatch, port: int, capsys
) -> None:
    def fail(settings: Settings) -> None:
        raise ValueError("made-up-secret")

    monkeypatch.setattr(cli, "migrate_to_head", fail)
    # If the upgrade were skipped, a real server would start and hang the test.
    monkeypatch.setattr(cli, "build_server", lambda settings: pytest.fail("built"))
    assert main(["serve"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("MILES could not start: ")
    assert "ValueError" in err
    assert "npm run alembic -- upgrade head" in err
    assert "made-up-secret" not in err
    assert "Traceback" not in err
    _assert_port_is_free(port)


BOTH_COMMANDS = pytest.mark.parametrize("argv", [["serve"], []])
# uvicorn ends its thread with SystemExit, which Python ignores but pytest reports.
IN_A_THREAD = pytest.mark.filterwarnings(
    "ignore::pytest.PytestUnhandledThreadExceptionWarning"
)


def _locked_message(db_path: Path) -> str:
    return (
        f"MILES could not start: The MILES database at {db_path} is locked, so close "
        "the other program that is using it, or the other copy of MILES, and start "
        "MILES again.\n"
    )


def _assert_one_message(capsys, message: str) -> None:
    out, err = capsys.readouterr()
    assert err.endswith(message)
    assert err.count("MILES could not start: ") == 1
    for unwanted in ("Traceback", "http://sqlalche", "https://", "sqlite3."):
        assert unwanted not in out + err


@BOTH_COMMANDS
def test_a_file_that_is_not_a_database_gets_one_sentence(
    port: int, settings: Settings, window: list, capsys, argv: list[str]
) -> None:
    content = b"made-up text, not a database\n" * 50
    settings.db_path.write_bytes(content)
    assert main(argv) == 1
    out, err = capsys.readouterr()
    assert err == (
        f"MILES could not start: The file at {settings.db_path} is not a database, "
        "so set MILES_DB_PATH to your MILES database or move that file away.\n"
    )
    assert out == f"MILES database: {settings.db_path}\n"
    assert window == []
    assert settings.db_path.read_bytes() == content
    _assert_port_is_free(port)


@BOTH_COMMANDS
def test_a_locked_database_gets_one_sentence(
    port: int, settings: Settings, window: list, capsys, argv: list[str]
) -> None:
    migrate_to_head(settings)
    with closing(sqlite3.connect(settings.db_path, isolation_level=None)) as other:
        other.execute("BEGIN EXCLUSIVE")
        assert main(argv) == 1
    _assert_one_message(capsys, _locked_message(settings.db_path))
    assert window == []
    _assert_port_is_free(port)


@IN_A_THREAD
@BOTH_COMMANDS
def test_a_database_another_program_is_writing_to_fails_inside_the_server(
    port: int, settings: Settings, window: list, capsys, argv: list[str]
) -> None:
    # A write lock lets the upgrade check read, so the app's own start hits it.
    migrate_to_head(settings)
    with closing(sqlite3.connect(settings.db_path, isolation_level=None)) as other:
        other.execute("BEGIN IMMEDIATE")
        assert main(argv) == 1
    _assert_one_message(capsys, _locked_message(settings.db_path))
    assert window == []
    _assert_port_is_free(port)


@IN_A_THREAD
@BOTH_COMMANDS
def test_an_unexpected_error_inside_the_server_shows_only_its_type(
    monkeypatch: pytest.MonkeyPatch,
    port: int,
    window: list,
    capsys,
    argv: list[str],
) -> None:
    def fail(engine: object) -> None:
        raise ValueError("made-up-secret")

    monkeypatch.setattr(app_module, "sweep_pending_messages", fail)
    assert main(argv) == 1
    out, err = capsys.readouterr()
    assert err.endswith(
        "MILES could not start: the server failed during startup (ValueError).\n"
    )
    assert "made-up-secret" not in out + err
    assert "Traceback" not in out + err
    assert window == []
    _assert_port_is_free(port)


def test_a_startup_failure_inside_uvicorn_is_reported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, port: int, capsys
) -> None:
    # The command's own upgrade passes, so the app's is the one that fails.
    monkeypatch.setattr(cli, "migrate_to_head", lambda settings: None)
    monkeypatch.setenv("MILES_DB_PATH", str(tmp_path))
    assert main(["serve"]) == 1
    out, err = capsys.readouterr()
    assert (
        f"MILES could not start: Could not set up the MILES database at {tmp_path}: "
        "the path is a directory, not a file. Check MILES_DB_PATH.\n"
    ) in err
    assert "Traceback" not in out + err
    _assert_port_is_free(port)


def test_serve_runs_until_interrupted_and_exits_cleanly(
    tmp_path: Path, free_port: int
) -> None:
    db_path = tmp_path / "data" / "miles.db"
    exit_code, text, _ = _serve_and_interrupt(tmp_path, db_path, free_port)
    assert exit_code == 0, text
    database_line = text.index(f"MILES database: {db_path}")
    address_line = text.index(f"MILES is starting at http://127.0.0.1:{free_port} ")
    assert database_line < address_line < text.index("Application startup complete")
    assert "Application shutdown complete" in text
    assert "Traceback" not in text
    assert db_path.is_file()
    _assert_port_is_free(free_port)


def test_a_lost_connection_does_not_hold_up_stopping_serve(
    tmp_path: Path, free_port: int
) -> None:
    exit_code, text, seconds = _serve_and_interrupt(
        tmp_path,
        tmp_path / "miles.db",
        free_port,
        setup=f"import sys; sys.path.insert(0, {str(Path(__file__).parent)!r}); "
        "import conftest, pytest; "
        "conftest.lose_connections(pytest.MonkeyPatch()); ",
    )
    assert exit_code == 0, text
    assert seconds < 10
    assert "timeout graceful shutdown exceeded" in text  # the wait was really forced
    assert "Application shutdown complete" in text
    _assert_port_is_free(free_port)


def test_the_serve_child_never_builds_a_client_from_an_env_file_key(
    tmp_path: Path, free_port: int
) -> None:
    # Stands in for the repo root's .env, which may hold the owner's real key.
    env_file = tmp_path / "invented.env"
    env_file.write_text(f"MILES_ANTHROPIC_API_KEY={FAKE_KEY}\n", encoding="utf-8")
    looked_up, built = tmp_path / "looked-up", tmp_path / "built"
    exit_code, text, _ = _serve_and_interrupt(
        tmp_path,
        tmp_path / "miles.db",
        free_port,
        setup="from pathlib import Path; import miles.config, miles.ai.service; "
        "miles.config.default_env_file = lambda: "
        f"(Path({str(looked_up)!r}).touch(), Path({str(env_file)!r}))[1]; "
        "miles.ai.service.AnthropicClaudeClient = lambda *args, **kwargs: "
        f"Path({str(built)!r}).touch(); ",
    )
    assert exit_code == 0, text
    assert looked_up.exists()  # the .env above really was the one in use
    assert not built.exists()
    assert FAKE_KEY not in text


def _serve_and_interrupt(
    tmp_path: Path, db_path: Path, port: int, setup: str = ""
) -> tuple[int, str, float]:
    """Run ``miles serve`` in a child process and interrupt it once it answers.

    ``setup`` is code the child runs first. Gives the exit code, the output and
    the seconds it took to stop.
    """
    # The child is outside the autouse isolation, so it needs these settings here.
    # The environment wins over the repo root's .env. The blank key means "no key",
    # so the child never holds the owner's real one.
    env = {
        "MILES_DB_PATH": str(db_path),
        "MILES_PRIVATE_DIR": str(tmp_path / "private"),
        "MILES_PORT": str(port),
        "MILES_ANTHROPIC_API_KEY": "",
    }
    for key in ("SYSTEMROOT", "PATH"):  # needed for Python to start on Windows
        if key in os.environ:
            env[key] = os.environ[key]
    if sys.platform == "win32":
        # Windows can interrupt another process only with Ctrl+Break, and only a
        # process group. A new group keeps it away from pytest itself.
        flags, interrupt = subprocess.CREATE_NEW_PROCESS_GROUP, signal.CTRL_BREAK_EVENT
    else:
        flags, interrupt = 0, signal.SIGINT

    log = tmp_path / "server.log"
    # Without "webview", a bug that starts desktop mode here can't open a window.
    code = setup + (
        "import sys; sys.modules['webview'] = None; "
        "from miles.cli import main; sys.exit(main(['serve']))"
    )
    with log.open("w") as output:
        process = subprocess.Popen(
            [sys.executable, "-c", code],
            env=env,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=flags,
        )
    try:
        _wait_for_health(process, port, log)
        start = time.monotonic()
        process.send_signal(interrupt)
        exit_code = process.wait(timeout=30)
        seconds = time.monotonic() - start
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()

    return exit_code, log.read_text(encoding="utf-8"), seconds


def _wait_for_health(process: subprocess.Popen, port: int, log: Path) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        assert process.poll() is None, log.read_text(encoding="utf-8")
        try:
            response = httpx.get(f"http://{HOST}:{port}/api/health", trust_env=False)
        except httpx.TransportError:
            time.sleep(0.1)
            continue
        assert response.status_code == 200
        return
    pytest.fail(f"the server did not start:\n{log.read_text(encoding='utf-8')}")


def test_importing_opens_nothing_and_needs_no_webview() -> None:
    code = """
import socket
import sys

import fastapi

import miles.config

sys.modules["webview"] = None  # any "import webview" now fails


def refuse(*args, **kwargs):
    raise AssertionError("done at import time")


miles.config.Settings.__init__ = refuse
fastapi.FastAPI.__init__ = refuse
socket.socket.bind = refuse

import miles.server
import miles.cli

loaded = [
    m
    for m in sys.modules
    if m == "miles.desktop" or m.startswith(("miles.desktop.", "webview."))
]
assert not loaded, loaded

import miles.desktop

loaded = [m for m in sys.modules if m.startswith("webview.")]
assert not loaded, loaded
assert sys.modules["webview"] is None
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


# Desktop mode: "miles" with no command


@pytest.fixture
def window(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, Path]]:
    """Replaces the window. Holds the arguments of each call."""
    calls = []
    monkeypatch.setattr(
        desktop, "open_window", lambda *args, **kwargs: calls.append(args)
    )
    return calls


def test_no_command_opens_the_window_and_exits_when_it_closes(
    port: int, settings: Settings, window: list, capsys
) -> None:
    assert main([]) == 0
    # uvicorn's own log follows.
    assert capsys.readouterr().out.startswith(
        f"MILES database: {settings.db_path}\n"
        f"MILES is opening its window at http://127.0.0.1:{port} "
        "(close the window to stop)\n"
    )
    assert window == [(f"http://127.0.0.1:{port}/", settings.private_dir / "webview")]
    assert settings.db_path.is_file()
    _assert_port_is_free(port)


def test_serve_opens_no_window(
    monkeypatch: pytest.MonkeyPatch, port: int, window: list
) -> None:
    class Server(SlowServer):
        config = type("Config", (), {"port": port})
        started = True
        should_exit = True

    monkeypatch.setattr(cli, "build_server", lambda settings: Server())
    assert main(["serve"]) == 0
    assert window == []


def test_desktop_mode_reports_a_port_in_use_before_the_database_is_opened(
    port: int, settings: Settings, window: list, capsys
) -> None:
    with socket.socket() as other:
        other.bind((HOST, port))
        other.listen()
        assert main([]) == 1
    out, err = capsys.readouterr()
    assert err.startswith(f"MILES could not start: port {port} ")
    assert out == ""
    assert window == []
    assert not settings.db_path.exists()


def test_desktop_mode_reports_a_server_that_is_not_ready_in_time(
    monkeypatch: pytest.MonkeyPatch, port: int, window: list, capsys
) -> None:
    monkeypatch.setattr(cli, "build_server", lambda settings: SlowServer())
    assert desktop.READY_TIMEOUT == 15
    monkeypatch.setattr(desktop, "READY_TIMEOUT", 0.2)
    assert main([]) == 1
    assert capsys.readouterr().err == (
        "MILES could not start: the server was not ready after 0.2 seconds. "
        'Run "uv run miles serve" to see whether it starts without the window.\n'
    )
    assert window == []
    _assert_port_is_free(port)


# uvicorn ends its thread with SystemExit, which Python ignores but pytest reports.
@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_desktop_mode_reports_a_startup_failure_inside_uvicorn(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, port: int, window: list, capsys
) -> None:
    monkeypatch.setattr(cli, "migrate_to_head", lambda settings: None)
    monkeypatch.setenv("MILES_DB_PATH", str(tmp_path))
    assert main([]) == 1
    out, err = capsys.readouterr()
    assert err.endswith(
        f"MILES could not start: Could not set up the MILES database at {tmp_path}: "
        "the path is a directory, not a file. Check MILES_DB_PATH.\n"
    )
    assert "Traceback" not in out + err
    assert window == []
    _assert_port_is_free(port)


def test_a_window_error_shows_only_its_type(
    monkeypatch: pytest.MonkeyPatch, port: int, capsys
) -> None:
    def fail(url: str, storage_dir: Path, **kwargs) -> None:
        raise ValueError("made-up-secret")

    monkeypatch.setattr(desktop, "open_window", fail)
    assert main([]) == 1
    out, err = capsys.readouterr()
    assert (
        "MILES could not start: the window could not be opened (ValueError). MILES "
        'still works in a browser: run "uv run miles serve".\n'
    ) in err
    assert "made-up-secret" not in out + err
    assert "Traceback" not in err
    _assert_port_is_free(port)


def test_a_missing_window_library_is_reported(port: int, capsys) -> None:
    # conftest.py blocks "webview", so this is the real open_window.
    assert main([]) == 1
    err = capsys.readouterr().err
    assert "the window could not be opened (ModuleNotFoundError)" in err
    _assert_port_is_free(port)


def test_a_storage_folder_that_is_not_ours_is_reported_and_kept(
    port: int, settings: Settings, window: list, capsys
) -> None:
    storage_dir = settings.private_dir / "webview"
    storage_dir.mkdir(parents=True)
    (storage_dir / "keep.txt").write_text("made-up", encoding="utf-8")
    assert main([]) == 1
    assert capsys.readouterr().err == (
        f"MILES could not start: the folder {storage_dir} is not MILES's own. MILES "
        "keeps the window's temporary data there and deletes the folder on exit. "
        "Move or delete it, then start MILES again.\n"
    )
    assert window == []
    assert (storage_dir / "keep.txt").read_text(encoding="utf-8") == "made-up"
    _assert_port_is_free(port)


@pytest.mark.parametrize("variable", ["MILES_DB_PATH", "MILES_PRIVATE_DIR"])
@pytest.mark.parametrize("argv", [[], ["serve"]])
def test_a_blank_path_setting_stops_the_start(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    window: list,
    capsys,
    variable: str,
    argv: list[str],
) -> None:
    monkeypatch.setattr(cli, "bind_socket", lambda port: pytest.fail("accepted"))
    monkeypatch.setenv(variable, " ")
    assert main(argv) == 1
    out, err = capsys.readouterr()
    assert err == (
        f"MILES could not start: {variable} is empty or blank. Give it a path, or "
        "remove it to use the default.\n"
        "Fix it in .env or in the environment.\n"
    )
    assert out == ""
    assert window == []
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def made_up_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A made-up repo root, so no test can write into the real one."""
    root = tmp_path.resolve() / "repo"
    root.mkdir()
    monkeypatch.setattr(cli, "find_repo_root", lambda: root)
    monkeypatch.setattr(config, "find_repo_root", lambda: root)
    return root


@pytest.fixture
def writing_window(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """A window that writes its data as WebView2 does. Holds each folder."""
    folders = []

    def open_window(url: str, storage_dir: Path, **kwargs) -> None:
        (storage_dir / desktop.WEBVIEW2_DIR_NAME).mkdir(parents=True)
        folders.append(storage_dir)

    monkeypatch.setattr(desktop, "open_window", open_window)
    return folders


@pytest.mark.parametrize("value", [".", "data", "data/exports", "private/../data"])
def test_an_unignored_private_folder_stops_the_window_before_anything_is_written(
    monkeypatch: pytest.MonkeyPatch,
    made_up_repo: Path,
    settings: Settings,
    writing_window: list,
    capsys,
    value: str,
) -> None:
    monkeypatch.setattr(cli, "bind_socket", lambda port: pytest.fail("accepted"))
    monkeypatch.setenv("MILES_PRIVATE_DIR", value)
    assert main([]) == 1
    out, err = capsys.readouterr()
    refusal = check_private_dir((made_up_repo / value).resolve(), made_up_repo)
    assert refusal is not None
    assert err == f"MILES could not start: {refusal}. Change MILES_PRIVATE_DIR.\n"
    assert out == ""
    assert writing_window == []
    assert list(made_up_repo.iterdir()) == []
    assert not settings.db_path.exists()


def test_from_a_shortcut_an_unsafe_folder_is_shown_before_the_claim(
    monkeypatch: pytest.MonkeyPatch, made_up_repo: Path
) -> None:
    monkeypatch.setattr(
        cli.instance, "claim", lambda private_dir: pytest.fail("claimed")
    )
    monkeypatch.setenv("MILES_PRIVATE_DIR", "data")
    shown = []
    assert main([], show_error=shown.append) == 1
    assert len(shown) == 1
    assert "Change MILES_PRIVATE_DIR." in shown[0]


def test_a_link_into_an_unignored_folder_stops_the_window(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    made_up_repo: Path,
    writing_window: list,
    capsys,
) -> None:
    (made_up_repo / "data").mkdir()
    link = tmp_path / "private"
    try:
        link.symlink_to(made_up_repo / "data", target_is_directory=True)
    except OSError:
        pytest.skip("links can't be made here")
    monkeypatch.setattr(cli, "bind_socket", lambda port: pytest.fail("accepted"))
    monkeypatch.setenv("MILES_PRIVATE_DIR", str(link))
    assert main([]) == 1
    assert "Change MILES_PRIVATE_DIR." in capsys.readouterr().err
    assert writing_window == []
    assert list((made_up_repo / "data").iterdir()) == []


def test_an_ignored_private_folder_in_the_repo_opens_the_window(
    monkeypatch: pytest.MonkeyPatch,
    made_up_repo: Path,
    port: int,
    writing_window: list,
) -> None:
    monkeypatch.setenv("MILES_PRIVATE_DIR", "private/mine")
    assert main([]) == 0
    assert writing_window == [made_up_repo / "private" / "mine" / "webview"]


def test_a_private_folder_that_cannot_be_checked_stops_the_window(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, window: list, capsys
) -> None:
    def fail(private_dir: Path, repo_root: Path) -> None:
        raise PermissionError(13, "made-up-secret")

    monkeypatch.setattr(cli, "check_private_dir", fail)
    monkeypatch.setattr(cli, "bind_socket", lambda port: pytest.fail("accepted"))
    assert main([]) == 1
    assert capsys.readouterr().err == (
        "MILES could not start: the private folder could not be checked "
        "(PermissionError). Check MILES_PRIVATE_DIR.\n"
    )
    assert window == []
    assert not settings.db_path.exists()


def test_serve_starts_with_an_unignored_private_folder(
    monkeypatch: pytest.MonkeyPatch, made_up_repo: Path, port: int
) -> None:
    class Server(SlowServer):
        config = type("Config", (), {"port": port})
        started = True
        should_exit = True

    monkeypatch.setattr(cli, "build_server", lambda settings: Server())
    monkeypatch.setenv("MILES_PRIVATE_DIR", "data")
    assert main(["serve"]) == 0
    assert list(made_up_repo.iterdir()) == []


def test_an_interrupt_while_the_window_is_open_exits_cleanly(
    monkeypatch: pytest.MonkeyPatch, port: int, capsys
) -> None:
    def interrupt(url: str, storage_dir: Path, **kwargs) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(desktop, "open_window", interrupt)
    assert main([]) == 0
    assert "Traceback" not in capsys.readouterr().err
    _assert_port_is_free(port)
