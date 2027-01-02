"""The real-Claude start script (``npm run real-claude``). Nothing here is billed."""

import socket
import tempfile
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient
from pydantic import SecretStr

import real_claude_server as script
from conftest import BASE_URL
from miles.ai.budget import budget_status, month_spend_nzd_micros
from miles.db import create_db_engine

KEY = "sk-ant-invented-000"


@pytest.fixture
def env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stands in for the main checkout's file, and for the temporary folder."""
    folder = tmp_path / "temporary"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(folder))
    monkeypatch.delenv("MILES_ANTHROPIC_API_KEY", raising=False)
    path = tmp_path / ".env"
    monkeypatch.setattr(script, "main_checkout_env", lambda: path)
    return path


def _run(port: int, monkeypatch: pytest.MonkeyPatch, seen: list) -> int:
    def serve(server: uvicorn.Server, sockets: list[socket.socket]) -> None:
        assert sockets[0].getsockname() == ("127.0.0.1", port)
        with TestClient(server.config.app, base_url=BASE_URL) as client:
            seen.append(client.get("/api/chat/status").json())

    monkeypatch.setattr(uvicorn.Server, "run", serve)
    return script.main(["--port", str(port)])


def test_only_the_key_comes_from_the_env_file(
    env_file: Path,
    free_port: int,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    own = env_file.parent / "own"
    env_file.write_text(
        f"MILES_ANTHROPIC_API_KEY={KEY}\nMILES_DB_PATH={own / 'miles.db'}\n"
        f"MILES_PRIVATE_DIR={own}\nMILES_AI_MONTHLY_CAP_NZD=500\n"
        "MILES_AI_HARD_STOP=false\n",
        encoding="utf-8",
    )
    seen: list = []

    assert _run(free_port, monkeypatch, seen) == 0

    assert (seen[0]["ai"], seen[0]["document"]) == ("ready", "loaded")
    assert not own.exists()
    assert len(list(script.runs_folder().glob("*/miles.db"))) == 1
    output = capsys.readouterr()
    assert KEY not in output.out + output.err


def test_feedback_goes_to_the_fake_gh(
    env_file: Path, free_port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file.write_text(f"MILES_ANTHROPIC_API_KEY={KEY}\n", encoding="utf-8")
    sent: dict = {}

    def serve(server: uvicorn.Server, sockets: list[socket.socket]) -> None:
        with TestClient(server.config.app, base_url=BASE_URL) as client:
            body = {"text": "an invented note", "client_token": "f"}
            note = client.post("/api/feedback", json=body).json()
            url = f"/api/feedback/{note['id']}/send"
            sent.update(client.post(url, json={}).json())

    monkeypatch.setattr(uvicorn.Server, "run", serve)

    assert script.main(["--port", str(free_port)]) == 0
    # A real gh would be the suite's missing program, not an issue number.
    assert (sent["issue_number"], sent["failure_code"]) == (101, None)


def test_without_a_key_it_does_not_start(
    env_file: Path, free_port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file.write_text("MILES_ANTHROPIC_API_KEY=\n", encoding="utf-8")
    seen: list = []

    assert _run(free_port, monkeypatch, seen) == 2
    assert seen == []


def test_runs_share_one_budget_and_stop_when_it_is_used_up(env_file: Path) -> None:
    runs = script.runs_folder()
    cap = int(script.CAP_NZD * 1_000_000)
    for name, already, extra in [("first", 0, 1_000), ("second", 1_000, cap)]:
        assert script.spent_so_far(runs) == already
        settings = script.real_settings(runs / name, port=8775, key=SecretStr(KEY))
        script.prepare(settings, questions=False, spend=None)
        script.carry_over(settings, already)
        script.carry_over(settings, extra)
        engine = create_db_engine(settings)
        try:
            assert month_spend_nzd_micros(engine) == already + extra
            state = budget_status(settings, engine).state
        finally:
            engine.dispose()
        assert state == ("normal" if name == "first" else "stopped")

    assert script.spent_so_far(runs) == cap + 1_000


def test_the_main_checkout_is_found() -> None:
    path = script.main_checkout_env()
    assert path.name == ".env"
    assert path.parent.is_dir()
