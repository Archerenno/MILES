"""Tests for the ``miles`` command. Every server here runs on a temporary database."""

import os
import signal
import socket
import subprocess
import sys
import time
from importlib.metadata import entry_points
from pathlib import Path

import httpx
import pytest

from miles import cli, config
from miles.cli import main
from miles.config import Settings
from miles.server import HOST, bind_socket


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


@pytest.mark.parametrize("argv", [[], ["nope"]])
def test_no_command_or_an_unknown_one_is_a_usage_error(argv, capsys) -> None:
    with pytest.raises(SystemExit) as caught:
        main(argv)
    assert caught.value.code == 2
    assert "usage: miles" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [["--help"], ["serve", "--help"]])
def test_help_exits_with_0(argv, capsys) -> None:
    with pytest.raises(SystemExit) as caught:
        main(argv)
    assert caught.value.code == 0
    assert "usage: miles" in capsys.readouterr().out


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
    assert main(["serve"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("MILES could not start: ")
    assert "ValueError" in err
    assert "npm run alembic -- upgrade head" in err
    assert "made-up-secret" not in err
    assert "Traceback" not in err
    _assert_port_is_free(port)


def test_a_startup_failure_inside_uvicorn_is_reported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, port: int, capsys
) -> None:
    # The command's own upgrade passes, so the app's is the one that fails.
    monkeypatch.setattr(cli, "migrate_to_head", lambda settings: None)
    monkeypatch.setenv("MILES_DB_PATH", str(tmp_path))
    assert main(["serve"]) == 1
    assert "MILES could not start: the server failed" in capsys.readouterr().err
    _assert_port_is_free(port)


def test_serve_runs_until_interrupted_and_exits_cleanly(
    tmp_path: Path, free_port: int
) -> None:
    db_path = tmp_path / "data" / "miles.db"
    # The child is outside the autouse isolation, so it needs all three settings
    # here. The environment wins over the repo root's .env.
    env = {
        "MILES_DB_PATH": str(db_path),
        "MILES_PRIVATE_DIR": str(tmp_path / "private"),
        "MILES_PORT": str(free_port),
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
    code = "import sys; from miles.cli import main; sys.exit(main(['serve']))"
    with log.open("w") as output:
        process = subprocess.Popen(
            [sys.executable, "-c", code],
            env=env,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=flags,
        )
    try:
        _wait_for_health(process, free_port, log)
        process.send_signal(interrupt)
        exit_code = process.wait(timeout=30)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()

    text = log.read_text(encoding="utf-8")
    assert exit_code == 0, text
    database_line = text.index(f"MILES database: {db_path}")
    address_line = text.index(f"MILES is starting at http://127.0.0.1:{free_port} ")
    assert database_line < address_line < text.index("Application startup complete")
    assert "Application shutdown complete" in text
    assert "Traceback" not in text
    assert db_path.is_file()
    _assert_port_is_free(free_port)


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
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
