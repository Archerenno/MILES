"""The fake-Claude start script (``npm run fake-claude``)."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import httpx2
import pytest
import uvicorn
from fastapi.testclient import TestClient

import fake_claude_server as script
from conftest import BASE_URL, SRC, imported_names

REPO_ROOT = Path(__file__).resolve().parent.parent

# Runs the script as "python tests/fake_claude_server.py" would, with the suite's
# guard against outside connections installed, which a child doesn't inherit.
LAUNCHER = """
import runpy, sys
import pytest
sys.path.insert(0, sys.argv[1])
import conftest

def refused(self, host, port):
    print(f"OUTSIDE {host}:{port}", flush=True)

conftest.OutsideConnectionRefused.__init__ = refused
conftest._refuse_outside_connections(pytest.MonkeyPatch())
sys.argv = [sys.argv[1] + "/fake_claude_server.py", *sys.argv[2:]]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


@pytest.fixture
def temporary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stands in for the computer's temporary folder.

    So "outside it" is still inside ``tmp_path``, and a broken check can't write
    anywhere that matters.
    """
    folder = tmp_path / "temporary"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(folder))
    return folder


Run = Callable[..., int]


@pytest.fixture
def run(
    temporary: Path, free_port: int, monkeypatch: pytest.MonkeyPatch
) -> Callable[[list[str], Callable[[TestClient], None]], int]:
    """Call the script's ``main`` and use its app instead of serving it."""

    def start(args: list[str], use: Callable[[TestClient], None]) -> int:
        def serve(server: uvicorn.Server, sockets: list[socket.socket]) -> None:
            assert server.config.host == "127.0.0.1"
            assert sockets[0].getsockname() == ("127.0.0.1", free_port)
            with TestClient(server.config.app, base_url=BASE_URL) as client:
                use(client)

        monkeypatch.setattr(uvicorn.Server, "run", serve)
        return script.main(["--port", str(free_port), *args])

    return start


def _status(client: TestClient) -> dict:
    return client.get("/api/chat/status").json()


def _send(client: TestClient, text: str, token: str = "t1") -> httpx2.Response:
    body = {"text": text, "client_token": token}
    return client.post("/api/chat/messages", json=body)


def test_the_script_serves_a_canned_reply_and_connects_nowhere(
    free_port: int, tmp_path: Path
) -> None:
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    log = tmp_path / "server.log"
    env = dict(os.environ, PYTHONUTF8="1")
    env.update(dict.fromkeys(["TMP", "TEMP", "TMPDIR"], str(temporary)))
    env.update({"ANTHROPIC_API_KEY": "sk-ant-invented-000"})
    url = f"http://127.0.0.1:{free_port}"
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
            with httpx2.Client(base_url=url, trust_env=False, timeout=10) as http:
                _wait_for_health(http, process, log)
                status = http.get("/api/chat/status").json()
                sent = http.post(
                    "/api/chat/messages",
                    json={"text": "what gear am I in?", "client_token": "t1"},
                )
        finally:
            process.kill()
            process.wait(timeout=30)

    assert (status["ai"], status["document"]) == ("ready", "loaded")
    assert sent.status_code == 200
    assert sent.json()["reply"]["text"] == script.CANNED_REPLY
    assert any("Gears" in h for h in sent.json()["reply"]["context_headings"])
    [folder] = temporary.glob("miles-fake-*")
    assert (folder / "miles.db").is_file()
    assert (folder / "private" / "systems" / "active-system.md").is_file()
    text = log.read_text()
    assert f"Folder: {folder.resolve()}" in text
    assert "OUTSIDE" not in text


def _wait_for_health(http: httpx2.Client, process: subprocess.Popen, log: Path) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and process.poll() is None:
        try:
            if http.get("/api/health").status_code == 200:
                return
        except httpx2.TransportError:
            time.sleep(0.1)
    pytest.fail(f"the script did not start:\n{log.read_text()}")


def test_without_options_nothing_waits_and_nothing_is_spent(run: Run) -> None:
    def use(client: TestClient) -> None:
        budget = _status(client)["budget"]
        assert (budget["percent_used"], budget["state"]) == (0, "normal")
        assert budget["hard_stop"] is False
        pending = client.get("/api/questions?status=pending").json()
        assert pending["questions"] == []

    assert run([], use) == 0


def test_bad_key(run: Run) -> None:
    def use(client: TestClient) -> None:
        assert _status(client)["ai"] == "bad_key"

    assert run(["--bad-key"], use) == 0


def test_no_key(run: Run) -> None:
    def use(client: TestClient) -> None:
        assert _status(client)["ai"] == "no_key"
        refused = _send(client, "hello")
        assert (refused.status_code, refused.json()["code"]) == (409, "no_api_key")

    assert run(["--no-key"], use) == 0


def test_questions(run: Run) -> None:
    def use(client: TestClient) -> None:
        listed = client.get("/api/questions?status=pending").json()["questions"]
        choice, free, short = listed
        assert (choice["kind"], choice["expires_at"]) == ("choice", None)
        assert (free["kind"], free["expires_at"]) == ("free_text", None)
        assert (short["kind"], short["default_value"]) == ("choice", "no")
        lasts = datetime.fromisoformat(short["expires_at"]) - datetime.fromisoformat(
            short["created_at"]
        )
        assert timedelta(seconds=59) < lasts < timedelta(seconds=61)

    assert run(["--questions"], use) == 0


@pytest.mark.parametrize(
    ("percent", "hard_stop", "state", "refusal"),
    [
        (14, False, "normal", None),
        (14, True, "normal", None),
        (80, False, "warning", None),
        (80, True, "warning", None),
        (100, False, "degraded", None),
        (100, True, "stopped", "budget_hard_stop"),
    ],
)
def test_spend(
    run: Run, percent: int, hard_stop: bool, state: str, refusal: str | None
) -> None:
    def use(client: TestClient) -> None:
        budget = _status(client)["budget"]
        assert budget["percent_used"] == percent
        assert (budget["state"], budget["hard_stop"]) == (state, hard_stop)
        sent = _send(client, "hello")
        assert sent.json().get("code") == refusal
        assert sent.status_code == (200 if refusal is None else 409)

    args = ["--spend", str(percent)] + (["--hard-stop"] if hard_stop else [])
    assert run(args, use) == 0


@pytest.mark.parametrize(
    ("args", "waited"), [([], 0), (["--delay", "2.5"], 2.5)], ids=["default", "set"]
)
def test_delay_waits_before_each_canned_reply(
    run: Run, monkeypatch: pytest.MonkeyPatch, args: list[str], waited: float
) -> None:
    waits: list[float] = []
    monkeypatch.setattr(script.time, "sleep", waits.append)

    def use(client: TestClient) -> None:
        for token in ("t1", "t2"):
            waits.clear()
            sent = _send(client, "hello", token).json()
            assert sent["reply"]["text"] == script.CANNED_REPLY
            assert waits.count(waited) == 1

    assert run(args, use) == 0


def test_a_please_fail_message_fails_and_its_retry_succeeds(run: Run) -> None:
    def use(client: TestClient) -> None:
        for token in ("t1", "t2"):
            failed = _send(client, "Please FAIL this one", token).json()
            assert (failed["failure_code"], failed["reply"]) == ("ai_unreachable", None)
            retry = f"/api/chat/messages/{failed['owner_message']['id']}/retry"
            retried = client.post(retry, json={}).json()
            assert retried["reply"]["text"] == script.CANNED_REPLY
        assert _send(client, "hello", "t3").json()["failure_code"] is None

    assert run([], use) == 0


def test_the_environment_can_not_change_the_data_the_key_or_the_budget(
    run: Run, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    elsewhere = tmp_path / "elsewhere"
    for name, value in {
        "MILES_DB_PATH": str(elsewhere / "miles.db"),
        "MILES_PRIVATE_DIR": str(elsewhere / "private"),
        "MILES_ANTHROPIC_API_KEY": "sk-ant-invented-000",
        "MILES_AI_MONTHLY_CAP_NZD": "1000",
        "MILES_AI_HARD_STOP": "true",
    }.items():
        monkeypatch.setenv(name, value)

    def use(client: TestClient) -> None:
        budget = _status(client)["budget"]
        assert (budget["cap_nzd"], budget["hard_stop"]) == ("30", False)
        assert client.app.state.settings.anthropic_api_key is None
        assert _send(client, "hello").json()["reply"]["text"] == script.CANNED_REPLY

    assert run([], use) == 0
    assert not elsewhere.exists()


def _never(client: TestClient) -> None:
    pytest.fail("the script started")


def test_a_named_empty_folder_is_used(run: Run, temporary: Path) -> None:
    folder = temporary / "mine"
    folder.mkdir()
    assert run(["--folder", str(folder)], lambda client: None) == 0
    assert (folder / "miles.db").is_file()


@pytest.mark.parametrize(
    "folder",
    ["{outside}", "{temporary}", "{temporary}/../outside"],
    ids=["outside", "the temporary folder itself", "back out with dots"],
)
def test_a_folder_that_is_not_temporary_is_refused(
    run: Run,
    temporary: Path,
    tmp_path: Path,
    folder: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    outside = tmp_path / "outside"
    named = folder.format(outside=outside, temporary=temporary)
    assert run(["--folder", named], _never) == 2
    assert "is not inside the temporary folder" in capsys.readouterr().err
    assert not outside.exists()
    assert list(temporary.iterdir()) == []


def test_a_folder_inside_the_checkout_is_refused_even_if_temp_holds_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(REPO_ROOT.parent))
    with pytest.raises(script.UnsafeFolder, match="inside this checkout"):
        script.check_temporary(REPO_ROOT / "private")


@pytest.mark.parametrize("name", ["miles.db", "a-file"])
def test_a_used_folder_is_refused_and_left_alone(
    run: Run, temporary: Path, name: str
) -> None:
    folder = temporary / "used"
    folder.mkdir()
    (folder / name).write_bytes(b"kept")
    assert run(["--folder", str(folder)], _never) == 2
    assert run(["--folder", str(folder / name)], _never) == 2
    assert [path.name for path in folder.iterdir()] == [name]
    assert (folder / name).read_bytes() == b"kept"


@pytest.mark.parametrize("which", ["database", "private folder"])
def test_a_database_or_private_folder_outside_temp_is_refused(
    temporary: Path, tmp_path: Path, which: str
) -> None:
    db_path, private_dir = temporary / "miles.db", temporary / "private"
    if which == "database":
        db_path = tmp_path / "miles.db"
    else:
        private_dir = tmp_path / "private"
    with pytest.raises(script.UnsafeFolder):
        script.fake_settings(db_path, private_dir, port=8765)


def _link(link: Path, target: Path) -> None:
    """A folder link: a junction on Windows, which needs no extra rights."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


@pytest.mark.parametrize("linked", ["data", "data/private", "data/private/systems"])
def test_a_link_out_of_the_temporary_folder_is_refused(
    temporary: Path, tmp_path: Path, linked: str
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    link = temporary / linked
    link.parent.mkdir(parents=True, exist_ok=True)
    _link(link, outside)
    data = temporary / "data"
    with pytest.raises(script.UnsafeFolder):
        script.fake_settings(data / "miles.db", data / "private", port=8765)


def test_fake_settings_ignore_real_backup_settings(
    temporary: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MILES_BACKUP_DIR", str(temporary / "backups"))
    monkeypatch.setenv("MILES_BACKUP_PASSPHRASE", "invented passphrase")
    settings = script.fake_settings(
        temporary / "miles.db", temporary / "private", port=8765
    )
    assert settings.backup_dir is None
    assert settings.backup_passphrase is None


def test_fake_settings_ignore_real_garmin_settings(
    temporary: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MILES_GARMIN_API_KEY", "invented-garmin-key")
    monkeypatch.setenv("MILES_GARMIN_KEY_EXPIRES", "2031-01-01")
    settings = script.fake_settings(
        temporary / "miles.db", temporary / "private", port=8765
    )
    assert settings.garmin_api_key is None
    assert settings.garmin_key_expires is None


def test_a_private_folder_outside_temp_is_refused_even_if_its_document_is_inside(
    temporary: Path, tmp_path: Path
) -> None:
    private_dir = tmp_path / "private"
    private_dir.mkdir()
    _link(private_dir / "systems", temporary)
    with pytest.raises(script.UnsafeFolder):
        script.fake_settings(temporary / "miles.db", private_dir, port=8765)


def test_a_taken_port_is_reported_before_anything_is_written(
    temporary: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = temporary / "mine"
    with socket.create_server(("127.0.0.1", 0)) as taken:
        port = taken.getsockname()[1]
        assert script.main(["--port", str(port), "--folder", str(folder)]) == 2
    assert f"port {port}" in capsys.readouterr().err
    assert list(folder.iterdir()) == []


def test_nothing_under_src_imports_the_script() -> None:
    files = list(SRC.rglob("*.py"))
    assert files
    for path in files:
        parts = {part for name in imported_names(path) for part in name.split(".")}
        assert not parts & {"fake_claude_server", "fake_claude"}, path
        assert "fake_claude" not in path.read_text(encoding="utf-8"), path


def test_npm_run_starts_the_script_without_shell_syntax() -> None:
    package = json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))
    command = package["scripts"]["fake-claude"]
    assert command == "uv run python tests/fake_claude_server.py"


def _feedback(client: TestClient) -> dict:
    note = client.post(
        "/api/feedback", json={"text": "an invented note", "client_token": "f"}
    ).json()
    return client.post(f"/api/feedback/{note['id']}/send", json={}).json()


@pytest.mark.parametrize(
    ("options", "number", "code"),
    [
        ([], 101, None),
        (["--gh", "missing"], None, "gh_missing"),
        (["--gh", "signed-out"], None, "gh_signed_out"),
        (["--gh", "offline"], None, "offline"),
    ],
)
def test_feedback_goes_to_the_fake_gh(
    run: Run, options: list[str], number: int | None, code: str | None
) -> None:
    def use(client: TestClient) -> None:
        # A real gh would be the suite's missing program, not an issue number.
        sent = _feedback(client)
        assert (sent["issue_number"], sent["failure_code"]) == (number, code)

    assert run(options, use) == 0
