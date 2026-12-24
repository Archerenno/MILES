"""The fake-calendar start script (``npm run fake-calendar``)."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx2
import pytest
import uvicorn
from fastapi.testclient import TestClient

import fake_calendar_server as script
from conftest import BASE_URL, SRC, imported_names
from miles.db import base

REPO_ROOT = Path(__file__).resolve().parent.parent

# Runs the script as "python tests/fake_calendar_server.py" would, with the
# suite's guard against outside connections, which a child doesn't inherit.
LAUNCHER = """
import runpy, sys
import pytest
sys.path.insert(0, sys.argv[1])
import conftest

def refused(self, host, port):
    print(f"OUTSIDE {host}:{port}", flush=True)

conftest.OutsideConnectionRefused.__init__ = refused
conftest._refuse_outside_connections(pytest.MonkeyPatch())
sys.argv = [sys.argv[1] + "/fake_calendar_server.py", *sys.argv[2:]]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


@pytest.fixture
def temporary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stands in for the computer's temporary folder, and the variables name it."""
    folder = tmp_path / "temporary"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(folder))
    monkeypatch.setenv("MILES_DB_PATH", str(folder / "miles.db"))
    monkeypatch.setenv("MILES_PRIVATE_DIR", str(folder / "private"))
    return folder


Run = Callable[[Callable[[TestClient], None]], int]


@pytest.fixture
def run(temporary: Path, free_port: int, monkeypatch: pytest.MonkeyPatch) -> Run:
    """Call the script's ``main`` and use its app instead of serving it."""

    def start(use: Callable[[TestClient], None]) -> int:
        def serve(server: uvicorn.Server, sockets: list[socket.socket]) -> None:
            assert server.config.host == "127.0.0.1"
            assert sockets[0].getsockname() == ("127.0.0.1", free_port)
            with TestClient(server.config.app, base_url=BASE_URL) as client:
                use(client)

        monkeypatch.setattr(uvicorn.Server, "run", serve)
        return script.main(["--port", str(free_port)])

    return start


def _never(client: TestClient) -> None:
    pytest.fail("the script started")


def _pull(http: httpx2.Client) -> None:
    """Refresh, then wait until nothing is being pulled."""
    assert http.post("/api/calendar/refresh", json={}).status_code == 202
    deadline = time.monotonic() + 30
    while http.get("/api/calendar/status").json()["pulling"]:
        assert time.monotonic() < deadline, "the pull didn't end"
        time.sleep(0.05)


def _week(http: httpx2.Client, today: date) -> list[dict]:
    monday = today - timedelta(days=today.weekday())
    query = f"start={monday}&end={monday + timedelta(days=7)}"
    return http.get(f"/api/calendar/events?{query}").json()["events"]


def _check_events(events: list[dict], today: date) -> None:
    """Every kind of event the script promises is among ``events``."""
    assert len(events) == 14
    assert {(e["source"], e["workspace"]) for e in events} == {
        ("google", "work"),
        ("icloud", "personal"),
    }
    timed = [e for e in events if not e["all_day"]]
    all_day = [e for e in events if e["all_day"]]
    assert timed and all_day
    days = [
        date.fromisoformat(e["end"]) - date.fromisoformat(e["start"]) for e in all_day
    ]
    assert min(days) == timedelta(days=1) and max(days) > timedelta(days=1)
    assert any(e["start"][:10] != e["end"][:10] for e in timed)
    assert any(e["shows_as"] == "free" for e in events)
    assert {"tentative", "needs_action"} <= {e["response"] for e in events}
    assert any(len(e["title"]) > 100 for e in events)
    assert any(e["title"] == "" for e in events)
    assert any(e["start"][:10] == today.isoformat() for e in events)


def test_the_script_serves_the_invented_week_and_connects_nowhere(
    free_port: int, tmp_path: Path
) -> None:
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    log = tmp_path / "server.log"
    env = dict(os.environ, PYTHONUTF8="1")
    env.update(dict.fromkeys(["TMP", "TEMP", "TMPDIR"], str(temporary)))
    env["MILES_DB_PATH"] = str(temporary / "miles.db")
    env["MILES_PRIVATE_DIR"] = str(temporary / "private")
    with log.open("w") as output:
        process = subprocess.Popen(
            [sys.executable, "-c", LAUNCHER, str(REPO_ROOT / "tests")]
            + ["--port", str(free_port)],
            env=env,
            cwd=tmp_path,
            stdout=output,
            stderr=subprocess.STDOUT,
        )
        try:
            url = f"http://127.0.0.1:{free_port}"
            with httpx2.Client(base_url=url, trust_env=False, timeout=10) as http:
                _wait_for_health(http, process, log)
                _pull(http)
                today = date.fromisoformat(
                    http.get("/api/calendar/status").json()["today"]
                )
                events = _week(http, today)
        finally:
            process.kill()
            process.wait(timeout=30)

    _check_events(events, today)
    assert (temporary / "miles.db").is_file()
    assert "OUTSIDE" not in log.read_text()


def _wait_for_health(http: httpx2.Client, process: subprocess.Popen, log: Path) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and process.poll() is None:
        try:
            if http.get("/api/health").status_code == 200:
                return
        except httpx2.TransportError:
            time.sleep(0.1)
    pytest.fail(f"the script did not start:\n{log.read_text()}")


@pytest.mark.parametrize("day", range(21, 28), ids=lambda d: f"2026-12-{d}")
def test_every_event_is_in_this_week_on_any_weekday(
    run: Run, monkeypatch: pytest.MonkeyPatch, day: int
) -> None:
    # Local noon, so the date is the same in every zone.
    now = datetime(2026, 12, day, 12).astimezone(UTC)
    monkeypatch.setattr(base, "utc_now", lambda: now)
    today = date(2026, 12, day)

    def use(client: TestClient) -> None:
        _pull(client)
        _check_events(_week(client, today), today)

    assert run(use) == 0


def test_feedback_goes_to_the_fake_gh(run: Run) -> None:
    def use(client: TestClient) -> None:
        body = {"text": "an invented note", "client_token": "f"}
        note = client.post("/api/feedback", json=body).json()
        sent = client.post(f"/api/feedback/{note['id']}/send", json={}).json()
        assert sent["issue_number"] == 101

    assert run(use) == 0


def test_a_second_pull_keeps_the_events(run: Run) -> None:
    def use(client: TestClient) -> None:
        today = date.fromisoformat(client.get("/api/calendar/status").json()["today"])
        _pull(client)
        first = _week(client, today)
        _pull(client)
        assert _week(client, today) == first
        _check_events(first, today)

    assert run(use) == 0


def test_no_key_or_password_is_taken_from_the_environment(
    run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in (
        "MILES_ANTHROPIC_API_KEY",
        "MILES_ICLOUD_USERNAME",
        "MILES_ICLOUD_APP_PASSWORD",
    ):
        monkeypatch.setenv(name, "invented-000")

    def use(client: TestClient) -> None:
        settings = client.app.state.settings
        assert settings.anthropic_api_key is None
        assert settings.icloud_username is None
        assert settings.icloud_app_password is None

    assert run(use) == 0


@pytest.mark.parametrize("value", [None, "", "  "], ids=["unset", "empty", "blank"])
@pytest.mark.parametrize(
    "names",
    [("MILES_DB_PATH",), ("MILES_PRIVATE_DIR",), script.VARIABLES],
    ids=["database", "private folder", "both"],
)
def test_it_refuses_to_start_without_the_variables(
    run: Run,
    temporary: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    names: tuple[str, ...],
    value: str | None,
) -> None:
    for name in names:
        if value is None:
            monkeypatch.delenv(name)
        else:
            monkeypatch.setenv(name, value)
    assert run(_never) == 2
    error = capsys.readouterr().err
    assert [name for name in script.VARIABLES if name in error] == list(names)
    assert list(temporary.iterdir()) == []


@pytest.mark.parametrize("name", script.VARIABLES)
def test_a_path_outside_the_temporary_folder_is_refused(
    run: Run, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setenv(name, str(tmp_path / "outside"))
    assert run(_never) == 2
    assert not (tmp_path / "outside").exists()


def test_a_relative_path_is_used_where_it_was_checked(
    run: Run, temporary: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(temporary)
    monkeypatch.setenv("MILES_DB_PATH", "relative/miles.db")
    monkeypatch.setenv("MILES_PRIVATE_DIR", "relative/private")

    def use(client: TestClient) -> None:
        settings = client.app.state.settings
        assert settings.db_path == (temporary / "relative" / "miles.db").resolve()
        assert settings.private_dir == (temporary / "relative" / "private").resolve()

    # Only reached with temporary paths: a repo-root one would be inside the checkout.
    assert run(use) == 0


def test_a_taken_port_is_reported_before_anything_is_written(
    temporary: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with socket.create_server(("127.0.0.1", 0)) as taken:
        port = taken.getsockname()[1]
        assert script.main(["--port", str(port)]) == 2
    assert f"port {port}" in capsys.readouterr().err
    assert list(temporary.iterdir()) == []


def test_nothing_under_src_imports_the_script() -> None:
    files = list(SRC.rglob("*.py"))
    assert files
    for path in files:
        parts = {part for name in imported_names(path) for part in name.split(".")}
        assert not parts & {"fake_calendar_server", "fake_calendar"}, path
        assert "fake_calendar" not in path.read_text(encoding="utf-8"), path


def test_npm_run_starts_the_script_without_shell_syntax() -> None:
    package = json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))
    command = package["scripts"]["fake-calendar"]
    assert command == "uv run python tests/fake_calendar_server.py"
