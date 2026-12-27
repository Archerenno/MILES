"""Tests for the app factory: startup, shutdown, the session dependency,
the settings dependency and the Host check."""

from pathlib import Path

import httpx
import pytest
from fastapi import APIRouter, FastAPI, WebSocket
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlmodel import Session
from starlette.testclient import WebSocketDenialResponse

from conftest import BASE_URL, head_revision, table_names, write_revision
from miles.api import app as app_module
from miles.api import create_app, host_check
from miles.api.deps import SessionDep, SettingsDep
from miles.config import Settings
from miles.db.migrate import DatabaseSetupError, current_revision


@pytest.fixture
def nested_settings(tmp_path: Path) -> Settings:
    """Settings whose database folder doesn't exist yet."""
    return Settings(db_path=tmp_path / "nested" / "deeper" / "miles.db")


@pytest.fixture
def startup_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Names of the startup steps the app has called, in order.

    Each step is recorded when it starts and, if it succeeds, when it ends.
    """
    calls: list[str] = []

    def spy(name: str) -> None:
        real = getattr(app_module, name)

        def wrapper(settings: Settings) -> object:
            calls.append(f"{name} starts")
            result = real(settings)
            calls.append(f"{name} ends")
            return result

        monkeypatch.setattr(app_module, name, wrapper)

    spy("migrate_to_head")
    spy("create_db_engine")
    return calls


def test_building_the_app_creates_nothing(
    nested_settings: Settings, tmp_path: Path
) -> None:
    assert isinstance(create_app(nested_settings), FastAPI)
    assert list(tmp_path.iterdir()) == []


def test_starting_creates_the_database_at_head(nested_settings: Settings) -> None:
    app = create_app(nested_settings)
    with TestClient(app, base_url=BASE_URL):
        assert nested_settings.db_path.is_file()
        assert current_revision(app.state.engine) == head_revision(nested_settings)


def test_starting_again_changes_nothing(settings: Settings, engine: Engine) -> None:
    with TestClient(create_app(settings), base_url=BASE_URL):
        pass
    revision, tables = current_revision(engine), table_names(engine)
    with TestClient(create_app(settings), base_url=BASE_URL) as client:
        assert client.get("/api/health").json()["db_revision"] == revision
    assert current_revision(engine) == revision
    assert table_names(engine) == tables


def test_migration_finishes_before_the_engine_is_created(
    app: FastAPI, startup_calls: list[str]
) -> None:
    with TestClient(app, base_url=BASE_URL):
        assert startup_calls == [
            "migrate_to_head starts",
            "migrate_to_head ends",
            "create_db_engine starts",
            "create_db_engine ends",
        ]


def _assert_startup_stops(app: FastAPI, error: type[Exception], match: str) -> None:
    with pytest.raises(error, match=match) as caught:
        with TestClient(app, base_url=BASE_URL):
            pytest.fail("the app started")
    assert caught.type is error


def test_startup_stops_on_a_database_setup_error(
    tmp_path: Path, startup_calls: list[str]
) -> None:
    app = create_app(Settings(db_path=tmp_path))
    _assert_startup_stops(app, DatabaseSetupError, "the path is a directory")
    assert startup_calls == ["migrate_to_head starts"]
    assert not hasattr(app.state, "engine")


def test_startup_stops_on_any_other_migration_error(
    app: FastAPI,
    settings: Settings,
    engine: Engine,
    migrations_copy: Path,
    startup_calls: list[str],
) -> None:
    baseline = head_revision(settings)
    with TestClient(create_app(settings), base_url=BASE_URL):
        pass
    startup_calls.clear()
    write_revision(migrations_copy, "broken", baseline, 'raise RuntimeError("boom")')
    _assert_startup_stops(app, RuntimeError, "boom")
    assert startup_calls == ["migrate_to_head starts"]
    assert not hasattr(app.state, "engine")
    assert current_revision(engine) == baseline


def test_a_shutdown_error_is_not_recorded_as_a_startup_error(
    app: FastAPI,
) -> None:
    def fail() -> None:
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        with TestClient(app, base_url=BASE_URL):
            app.state.calendar.stop = fail
    assert app.state.startup_error is None


def test_shutdown_disposes_the_engine(app: FastAPI, settings: Settings) -> None:
    with TestClient(app, base_url=BASE_URL) as client:
        assert client.get("/api/health").status_code == 200
        engine = app.state.engine
        assert engine.pool.checkedin() > 0
    assert engine.pool.checkedin() == 0
    # Windows refuses to delete a file that is still open.
    settings.db_path.unlink()
    assert not settings.db_path.exists()


def test_session_dependency(app: FastAPI) -> None:
    sessions: list[Session] = []
    router = APIRouter(prefix="/api")

    @router.get("/test-session")
    def use_session(session: SessionDep) -> dict[str, int]:
        sessions.append(session)
        connection = session.connection()
        return {
            "one": connection.scalar(text("SELECT 1")),
            "foreign_keys": connection.scalar(text("PRAGMA foreign_keys")),
            "checked_out": app.state.engine.pool.checkedout(),
        }

    app.include_router(router)
    with TestClient(app, base_url=BASE_URL) as client:
        for _ in range(2):
            response = client.get("/api/test-session")
            assert response.status_code == 200
            assert response.json() == {"one": 1, "foreign_keys": 1, "checked_out": 1}
            assert app.state.engine.pool.checkedout() == 0
    assert sessions[0] is not sessions[1]


def test_two_apps_have_separate_engines(tmp_path: Path) -> None:
    app_a = create_app(Settings(db_path=tmp_path / "a.db"))
    app_b = create_app(Settings(db_path=tmp_path / "b.db"))
    with TestClient(app_a, base_url=BASE_URL), TestClient(app_b, base_url=BASE_URL):
        assert app_a.state.engine is not app_b.state.engine


def test_settings_are_on_the_state_before_starting(settings: Settings) -> None:
    app = create_app(settings)
    assert app.state.settings is settings


def test_settings_dependency(tmp_path: Path) -> None:
    settings = Settings(db_path=tmp_path / "miles.db", port=8799)
    app = create_app(settings)
    received: list[Settings] = []
    router = APIRouter(prefix="/api")

    @router.get("/test-settings")
    def use_settings(given: SettingsDep) -> dict[str, int]:
        received.append(given)
        return {"port": given.port}

    app.include_router(router)
    with TestClient(app, base_url=BASE_URL) as client:
        assert client.get("/api/test-settings").json() == {"port": 8799}
    assert received == [settings]
    assert received[0] is app.state.settings


def test_two_apps_have_their_own_settings(tmp_path: Path) -> None:
    settings_a = Settings(db_path=tmp_path / "a.db")
    settings_b = Settings(db_path=tmp_path / "b.db")
    app_a, app_b = create_app(settings_a), create_app(settings_b)
    assert app_a.state.settings is settings_a
    assert app_b.state.settings is settings_b


# The Host check

REFUSED_HOSTS = [
    "evil.example",
    "evil.example:8765",
    "127.0.0.1.evil.example",
    "localhost.evil.example",
    "127.0.0.2",
    "[::1]",
    "localhost.",
    "testserver",
    "",
    ":8765",
]


def _assert_refused(response: httpx.Response) -> None:
    assert response.status_code == 400
    assert response.json() == {
        "detail": "MILES only answers at 127.0.0.1 or localhost.",
        "code": "host_not_allowed",
    }


def test_the_allowed_hosts_are_fixed() -> None:
    assert host_check.ALLOWED_HOSTS == ("127.0.0.1", "localhost")


def test_the_host_check_is_the_outermost_middleware(app: FastAPI) -> None:
    assert app.user_middleware[0].cls is host_check.HostCheckMiddleware


@pytest.mark.parametrize("host", REFUSED_HOSTS)
def test_a_foreign_host_is_refused(client: TestClient, host: str) -> None:
    _assert_refused(client.get("/api/health", headers={"host": host}))


@pytest.mark.parametrize("build", ["built", "not built"])
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/health"),
        ("GET", "/api/ai/budget"),
        ("GET", "/api/activity"),
        ("GET", "/openapi.json"),
        ("GET", "/"),
        ("GET", "/some/section"),
        ("POST", "/api/health"),
        ("GET", "/api/no-such-route"),
    ],
)
def test_the_host_check_runs_before_routing(
    settings: Settings, tmp_path: Path, build: str, method: str, path: str
) -> None:
    ui_dir = tmp_path / "dist"
    if build == "built":
        ui_dir.mkdir()
        (ui_dir / "index.html").write_text("<!doctype html>", encoding="utf-8")
    app = create_app(settings, ui_dir=ui_dir)
    with TestClient(app, base_url=BASE_URL) as client:
        assert client.request(method, path).status_code != 400
        _assert_refused(client.request(method, path, headers={"host": "evil.example"}))


@pytest.mark.parametrize(
    "host",
    ["127.0.0.1", "127.0.0.1:8765", "localhost", "localhost:5173", "LOCALHOST:8765"],
)
def test_a_local_host_is_served(client: TestClient, host: str) -> None:
    response = client.get("/api/health", headers={"host": host})
    assert response.status_code == 200
    assert response.json()["name"] == "MILES"


def test_a_client_with_the_default_host_starts_but_is_refused(app: FastAPI) -> None:
    with TestClient(app) as client:
        assert app.state.engine is not None
        _assert_refused(client.get("/api/health"))


def _app_with_route(settings: Settings, router: APIRouter) -> FastAPI:
    app = create_app(settings)
    # Ahead of the UI route, which takes every other GET.
    app.router.routes[:0] = router.routes
    return app


def test_a_websocket_with_a_foreign_host_is_refused(settings: Settings) -> None:
    reached: list[str] = []
    router = APIRouter()

    @router.websocket("/api/test-socket")
    async def socket_route(websocket: WebSocket) -> None:
        reached.append(websocket.headers["host"])
        await websocket.accept()
        await websocket.send_text("hello")

    app = _app_with_route(settings, router)
    with TestClient(app, base_url=BASE_URL) as client:
        # websocket_connect ignores base_url, so each connection names its host.
        local = {"host": "127.0.0.1"}
        with client.websocket_connect("/api/test-socket", headers=local) as socket:
            assert socket.receive_text() == "hello"
        foreign = {"host": "evil.example"}
        with pytest.raises(WebSocketDenialResponse) as refused:
            with client.websocket_connect("/api/test-socket", headers=foreign):
                pass
        _assert_refused(refused.value)
    assert reached == ["127.0.0.1"]


FORWARDED_HEADERS = [
    ("x-forwarded-host", "{}"),
    ("forwarded", "host={}"),
]


@pytest.mark.parametrize(("name", "value"), FORWARDED_HEADERS)
def test_a_forwarded_local_name_does_not_admit_a_foreign_host(
    client: TestClient, name: str, value: str
) -> None:
    headers = {"host": "evil.example", name: value.format("127.0.0.1")}
    _assert_refused(client.get("/api/health", headers=headers))


@pytest.mark.parametrize(("name", "value"), FORWARDED_HEADERS)
def test_a_forwarded_foreign_name_does_not_refuse_a_local_host(
    client: TestClient, name: str, value: str
) -> None:
    headers = {name: value.format("evil.example")}
    assert client.get("/api/health", headers=headers).status_code == 200


def test_a_routes_own_400_passes_through_unchanged(settings: Settings) -> None:
    router = APIRouter()

    @router.get("/api/test-bad-request")
    def bad_request() -> JSONResponse:
        return JSONResponse(
            {"detail": "The route's own.", "code": "made_up"},
            status_code=400,
            headers={"x-made-up": "kept"},
        )

    app = _app_with_route(settings, router)
    with TestClient(app, base_url=BASE_URL) as client:
        response = client.get("/api/test-bad-request")
    assert response.status_code == 400
    assert response.json() == {"detail": "The route's own.", "code": "made_up"}
    assert response.headers["x-made-up"] == "kept"
