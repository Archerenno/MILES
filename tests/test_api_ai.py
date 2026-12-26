"""The AI service inside the app, and ``GET /api/ai/budget``.

Every client is a fake or a stand-in, every key is invented, and nothing here
builds the real SDK client.
"""

import ast
import logging
import traceback
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import anthropic
import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, text
from sqlmodel import Session, select

from conftest import SRC, head_revision, imported_names
from fake_claude import FakeClaudeClient
from miles import __version__, server
from miles.ai import service
from miles.ai.client import AnthropicClaudeClient, Reply, Turn
from miles.ai.service import AIRequest, ClientBuildFailed, NoApiKey
from miles.api import app as app_module
from miles.api import create_app
from miles.api.deps import AIServiceDep
from miles.config import Settings
from miles.db.ai_call import AICall
from miles.db.migrate import migrate_to_head

KEY = "sk-ant-invented-wiring-000"
BAD_KEY = "sk-ant-invented wiring-001"
NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
BUDGET = "/api/ai/budget"


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("miles.db.base.utc_now", lambda: NOW)


@pytest.fixture(autouse=True)
def _no_sdk_client(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: Any, **kwargs: Any) -> None:
        pytest.fail("the real SDK client was built")

    monkeypatch.setattr(anthropic, "Anthropic", refuse)


@pytest.fixture
def built(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Replaces the real client class. Holds ``(key, client)`` for each one built."""
    made: list[Any] = []

    class StandIn(FakeClaudeClient):
        def __init__(self, api_key: SecretStr) -> None:
            super().__init__()
            made.append((api_key, self))

    monkeypatch.setattr(service, "AnthropicClaudeClient", StandIn)
    return made


def _started(app: FastAPI) -> TestClient:
    return TestClient(app, base_url="http://127.0.0.1")


def _add(engine: Engine, micros: int = 0, outcome: str = "ok") -> None:
    with Session(engine) as session:
        session.add(
            AICall(
                request_type="earlier",
                origin="owner",
                essential=True,
                model="synthetic-model",
                outcome=outcome,
                cost_usd_micros=0,
                cost_nzd_micros=micros,
                cost_is_estimate=outcome == "started",
                nzd_per_usd=Decimal("1.90"),
            )
        )
        session.commit()


def _rows(engine: Engine) -> list[tuple[str, int]]:
    with Session(engine) as session:
        rows = session.exec(select(AICall).order_by(AICall.id))
        return [(row.outcome, row.cost_nzd_micros) for row in rows]


def _request() -> AIRequest:
    return AIRequest(
        request_type="test_caller",
        origin="owner",
        essential=True,
        quality="standard",
        system="",
        messages=(Turn("user", "Hi"),),
        max_output_tokens=10,
    )


# Startup


def test_startup_order(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    steps: list[str] = []

    def spy(name: str) -> None:
        real: Callable[..., Any] = getattr(app_module, name)

        def logged(*args: Any, **kwargs: Any) -> Any:
            steps.append(name)
            return real(*args, **kwargs)

        monkeypatch.setattr(app_module, name, logged)

    names = [
        "migrate_to_head",
        "create_db_engine",
        "sweep_started_calls",
        "sweep_pending_messages",
        "build_ai_service",
    ]
    for name in names:
        spy(name)
    app = create_app(settings)
    assert steps == []
    with _started(app) as client:
        assert steps == names
        client.get("/api/health")
    assert steps == names


def test_a_call_cut_off_before_the_start_is_unknown_afterwards(
    settings: Settings, engine: Engine, ai_app: FastAPI
) -> None:
    migrate_to_head(settings)
    _add(engine, 7, "started")
    _add(engine, 8, "ok")
    with _started(ai_app):
        assert _rows(engine) == [("unknown", 7), ("ok", 8)]


@pytest.mark.parametrize("sweep", ["sweep_started_calls", "sweep_pending_messages"])
def test_a_failing_startup_sweep_stops_the_start(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, sweep: str
) -> None:
    def fail(engine: Engine) -> int:
        raise RuntimeError("made up")

    monkeypatch.setattr(app_module, sweep, fail)
    app = create_app(settings)
    with pytest.raises(RuntimeError, match="made up"), _started(app):
        pytest.fail("the app started")
    assert not hasattr(app.state, "ai_service")
    # Windows refuses this while the engine still holds the file.
    settings.db_path.unlink()


def test_building_the_app_opens_nothing_and_builds_no_client(
    tmp_path: Path, built: list[Any]
) -> None:
    app = create_app(Settings(anthropic_api_key=KEY))
    assert not hasattr(app.state, "ai_service")
    assert built == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("miles_key", [None, "", "   "])
def test_with_no_miles_key_no_client_exists(
    monkeypatch: pytest.MonkeyPatch,
    engine: Engine,
    built: list[Any],
    miles_key: str | None,
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-invented-other-000")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "sk-ant-oat-invented-000")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    if miles_key is not None:
        monkeypatch.setenv("MILES_ANTHROPIC_API_KEY", miles_key)
    app = create_app(Settings())
    with _started(app) as client:
        assert app.state.ai_service.has_client is False
        with pytest.raises(NoApiKey):
            app.state.ai_service.call(_request())
        assert client.get(BUDGET).status_code == 200
        assert _rows(engine) == []
    assert built == []


def test_a_malformed_key_starts_the_app_with_no_client_and_is_never_shown(
    caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    caplog.set_level(logging.DEBUG)
    app = create_app(Settings(anthropic_api_key=BAD_KEY))
    with _started(app) as client:
        assert app.state.ai_service.has_client is False
        body = client.get(BUDGET).text
    out, err = capfd.readouterr()
    shown = out + err + caplog.text + body + repr(vars(app.state))
    assert "sk-ant-invented" not in shown
    assert "wiring-001" not in shown


def test_a_key_builds_the_real_client_once(built: list[Any]) -> None:
    settings = Settings(anthropic_api_key=KEY)
    app = create_app(settings)
    with _started(app) as client:
        client.get(BUDGET)
        client.get(BUDGET)
        [(key, made)] = built
        assert key is settings.anthropic_api_key
        assert app.state.ai_service._client is made
        assert made.requests == []


def test_a_given_client_replaces_the_real_one(
    built: list[Any], fake_claude: FakeClaudeClient
) -> None:
    app = create_app(Settings(anthropic_api_key=KEY), claude_client=fake_claude)
    with _started(app):
        assert app.state.ai_service._client is fake_claude
    assert built == []


def test_a_failed_build_stops_the_start_and_shows_only_a_class_name(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)

    def fail(api_key: SecretStr) -> None:
        raise RuntimeError(f"made-up detail {api_key.get_secret_value()}")

    monkeypatch.setattr(service, "AnthropicClaudeClient", fail)
    app = create_app(Settings(anthropic_api_key=KEY))
    with pytest.raises(ClientBuildFailed) as raised, _started(app):
        pytest.fail("the app started")
    error = raised.value
    assert str(error) == "the Claude client could not be built (RuntimeError)"
    assert error.__cause__ is None
    assert error.__context__ is None
    out, err = capfd.readouterr()
    shown = out + err + caplog.text + "".join(traceback.format_exception(error))
    assert KEY not in shown
    assert "made-up detail" not in shown
    assert not hasattr(app.state, "ai_service")
    # Windows refuses this while the engine still holds the file.
    settings.db_path.unlink()


def test_the_shared_fixtures_never_hold_a_real_client(
    app: FastAPI,
    client: TestClient,
    ai_app: FastAPI,
    ai_client: TestClient,
    fake_claude: FakeClaudeClient,
) -> None:
    assert app.state.ai_service.has_client is False
    assert ai_app.state.ai_service.has_client is True
    assert ai_app.state.ai_service._client is fake_claude
    assert not isinstance(fake_claude, AnthropicClaudeClient)


def test_the_dependency_gives_each_app_its_own_service(
    app: FastAPI, ai_app: FastAPI
) -> None:
    seen: list[Any] = []
    router = APIRouter()

    @router.get("/api/test-service")
    def read(ai: AIServiceDep) -> None:
        seen.append(ai)

    for each in (app, ai_app):
        # Ahead of the UI route, which takes every other GET.
        each.router.routes[:0] = router.routes
        with _started(each) as client:
            assert client.get("/api/test-service").status_code == 200
        assert seen[-1] is each.state.ai_service
    assert seen[0] is not seen[1]


def test_nothing_in_the_product_passes_a_client() -> None:
    paths = sorted((SRC / "miles").rglob("*.py"))
    assert paths
    passing = [
        path.name
        for path in paths
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.keyword) and node.arg == "claude_client"
    ]
    assert passing == []


def test_the_server_builds_its_app_without_a_fake(settings: Settings) -> None:
    app = server.build_server(settings).config.app
    with _started(app):
        assert app.state.ai_service.has_client is False


# The budget route


CASES = [
    (0, False, "0.000000", 0, "normal"),
    (23_700_000, False, "23.700000", 79, "normal"),
    (24_000_000, False, "24.000000", 80, "warning"),
    (30_000_000, False, "30.000000", 100, "degraded"),
    (30_000_000, True, "30.000000", 100, "stopped"),
    (45_300_001, False, "45.300001", 151, "degraded"),
]


class NeverSends(FakeClaudeClient):
    def send(
        self, *, model: str, system: str, messages: Sequence[Turn], max_tokens: int
    ) -> Reply:
        pytest.fail("a Claude call was made")


@pytest.mark.parametrize(("micros", "hard_stop", "spend", "percent", "state"), CASES)
@pytest.mark.parametrize("with_client", [True, False])
def test_the_budget_is_reported_and_never_costs_anything(
    engine: Engine,
    with_client: bool,
    micros: int,
    hard_stop: bool,
    spend: str,
    percent: int,
    state: str,
) -> None:
    fake = NeverSends() if with_client else None
    app = create_app(Settings(ai_hard_stop=hard_stop), claude_client=fake)
    with _started(app) as client:
        if micros:
            _add(engine, micros)
        before = _rows(engine)
        response = client.get(BUDGET)
        assert _rows(engine) == before
    assert response.status_code == 200
    assert response.json() == {
        "month": "2026-12",
        "spend_nzd": spend,
        "cap_nzd": "30",
        "percent_used": percent,
        "state": state,
        "hard_stop": hard_stop,
    }


def test_a_database_error_is_a_plain_500(
    engine: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    app = create_app(Settings(anthropic_api_key=KEY), claude_client=NeverSends())
    with TestClient(
        app, base_url="http://127.0.0.1", raise_server_exceptions=False
    ) as client:
        with engine.begin() as connection:
            connection.execute(text("DROP TABLE ai_call"))
        response = client.get(BUDGET)
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert KEY not in caplog.text


def test_a_cap_is_never_sent_with_an_exponent() -> None:
    with _started(create_app(Settings(ai_monthly_cap_nzd=Decimal("1e2")))) as client:
        assert client.get(BUDGET).json()["cap_nzd"] == "100"


def test_the_budget_module_cannot_reach_a_client() -> None:
    names = imported_names(SRC / "miles" / "api" / "ai.py")
    assert "miles.ai.budget.budget_status" in names
    banned = ("miles.ai.service", "miles.ai.client", "miles.api.deps.AIServiceDep")
    assert [name for name in names if name.startswith(banned)] == []


def test_the_budget_is_read_only(
    ai_client: TestClient, engine: Engine, fake_claude: FakeClaudeClient
) -> None:
    assert ai_client.post(BUDGET).status_code == 405
    assert _rows(engine) == []
    assert fake_claude.requests == []


def test_no_answer_holds_a_setting(
    tmp_path: Path, fake_claude: FakeClaudeClient
) -> None:
    settings = Settings(
        anthropic_api_key=KEY, ai_nzd_per_usd=Decimal("1.2345"), port=54321
    )
    with _started(create_app(settings, claude_client=fake_claude)) as client:
        answers = [
            client.get(BUDGET),
            client.get("/api/health"),
            client.get("/api/no-such-route"),
            client.post(BUDGET),
        ]
    assert [answer.status_code for answer in answers] == [200, 200, 404, 405]
    for answer in answers:
        shown = answer.text + str(answer.headers)
        for hidden in (KEY, "1.2345", "54321", tmp_path.name, "miles.db"):
            assert hidden not in shown


@pytest.mark.parametrize("fixture", ["client", "ai_client"])
def test_health_is_unchanged(
    request: pytest.FixtureRequest, settings: Settings, fixture: str
) -> None:
    response = request.getfixturevalue(fixture).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "name": "MILES",
        "version": __version__,
        "db_revision": head_revision(settings),
    }
