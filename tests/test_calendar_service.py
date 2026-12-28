"""The calendar service, its pull thread and its place in the app (#162)."""

import json
import logging
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine
from sqlmodel import Session, select

from conftest import BASE_URL
from fake_calendar import FakeCalendarProvider
from miles.api import create_app
from miles.api.deps import CalendarDep
from miles.calendar import store
from miles.calendar.coordinator import Coordinator
from miles.calendar.model import ProviderError, PulledCalendar, Window
from miles.calendar.service import CalendarService, CalendarStatus
from miles.calendar.sources import (
    READONLY_SCOPE,
    SourceConfig,
    client_file_path,
    token_file_path,
)
from miles.config import Settings
from miles.db import base
from miles.db.calendar import Calendar, CalendarSource

ZONE = ZoneInfo("Pacific/Auckland")
# 12:30 UTC on 14 March is 01:30 on 15 March in ZONE.
NOW = datetime(2031, 3, 14, 12, 30, tzinfo=UTC)

Fakes = dict[str, FakeCalendarProvider]


def _status(app: FastAPI) -> CalendarStatus:
    with Session(app.state.engine) as session:
        return app.state.calendar.status(session, zone=ZONE)


def _states(app: FastAPI) -> list[str]:
    return [source.state for source in _status(app).sources]


def _pull(app: FastAPI) -> None:
    service: CalendarService = app.state.calendar
    assert service.refresh() is True
    assert service.wait(5) is True


def _rows(engine: Engine) -> list[CalendarSource]:
    with Session(engine) as session:
        return list(session.exec(select(CalendarSource)))


def _calendar(name: str = "Invented", complete: bool = True) -> PulledCalendar:
    return PulledCalendar(external_id="one", name=name, complete=complete)


def _pull_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == "miles-calendar-pull"]


@contextmanager
def _started(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url=BASE_URL) as client:
        yield client


@pytest.fixture
def at_now(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: NOW)


def test_two_refreshes_while_a_pull_runs_start_one_pull(
    calendar_app: FastAPI,
    calendar_client: TestClient,
    calendar_providers: Fakes,
) -> None:
    google = calendar_providers["google"]
    google.hold()
    service: CalendarService = calendar_app.state.calendar

    assert service.refresh() is True
    assert google.entered.wait(5)
    assert service.refresh() is False
    assert _status(calendar_app).pulling is True
    assert len(_pull_threads()) == 1
    assert _pull_threads()[0].daemon

    google.release()
    assert service.wait(5) is True
    assert len(google.windows) == 1
    assert len(calendar_providers["icloud"].windows) == 1
    assert _status(calendar_app).pulling is False
    # Once a run has ended, the next one can start.
    _pull(calendar_app)
    assert len(google.windows) == 2


def test_sources_are_pulled_one_after_another(
    calendar_app: FastAPI, calendar_client: TestClient, calendar_providers: Fakes
) -> None:
    calendar_providers["google"].hold()

    assert calendar_app.state.calendar.refresh()
    assert calendar_providers["google"].entered.wait(5)

    assert not calendar_providers["icloud"].entered.wait(0.1)


@pytest.mark.usefixtures("at_now")
def test_a_pull_uses_the_window_of_today_and_the_status_shows_it(
    calendar_app: FastAPI, calendar_client: TestClient, calendar_providers: Fakes
) -> None:
    calendar_providers["google"].queue([_calendar()])

    _pull(calendar_app)

    status = _status(calendar_app)
    assert status.today == date(2031, 3, 15)
    assert status.window == Window(date(2031, 2, 15), date(2031, 9, 15))
    google, icloud = status.sources
    assert (google.source, google.workspace) == ("google", "work")
    assert (icloud.source, icloud.workspace) == ("icloud", "personal")
    assert google.state == "ok"
    assert google.sign_in_failed is False
    assert (google.missing, google.reason) == ((), None)
    assert google.last_attempt_at.isoformat() == "2031-03-15T01:30:00+13:00"
    assert google.last_success_at.isoformat() == "2031-03-15T01:30:00+13:00"
    assert google.covered_start is not None
    assert google.covered_end is not None
    # The pull itself reads today in the computer's zone.
    today = NOW.astimezone().date()
    window = calendar_providers["google"].windows[0]
    assert window.start == date(2031, 2, today.day)
    assert window.end == date(2031, 9, today.day)


def test_without_secrets_both_sources_are_not_configured(
    app: FastAPI, client: TestClient
) -> None:
    google, icloud = _status(app).sources

    assert (google.state, google.reason) == ("not_configured", "missing")
    assert google.missing == ("google_oauth_client.json",)
    assert (icloud.state, icloud.reason) == ("not_configured", "missing")
    assert icloud.missing == ("MILES_ICLOUD_USERNAME", "MILES_ICLOUD_APP_PASSWORD")
    assert google.last_attempt_at is None
    assert google.covered_start is None


def test_an_injected_source_never_pulled(
    calendar_app: FastAPI, calendar_client: TestClient
) -> None:
    assert _states(calendar_app) == ["never_pulled", "never_pulled"]


def test_a_source_without_an_injected_provider_keeps_its_own_state(
    settings: Settings,
) -> None:
    google = FakeCalendarProvider("google")
    app = create_app(settings, calendar_providers=[google], calendar_auto_pull=False)

    with _started(app):
        _pull(app)
        assert _states(app) == ["ok", "not_configured"]
    assert len(google.windows) == 1


@pytest.mark.parametrize(
    "category", ["needs_sign_in", "auth_failed", "unreachable", "rejected"]
)
def test_a_provider_error_is_the_state_and_the_next_source_still_runs(
    calendar_app: FastAPI,
    calendar_client: TestClient,
    calendar_providers: Fakes,
    category: str,
) -> None:
    calendar_providers["google"].queue(ProviderError(category, "BoomError"))

    _pull(calendar_app)

    assert _states(calendar_app) == [category, "ok"]


def test_a_calendar_read_in_part_is_partial(
    calendar_app: FastAPI, calendar_client: TestClient, calendar_providers: Fakes
) -> None:
    calendar_providers["google"].queue([_calendar(complete=False)])

    _pull(calendar_app)

    assert _states(calendar_app)[0] == "partial"


def test_a_failed_write_is_storage_failed(
    calendar_app: FastAPI,
    calendar_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*args: object) -> None:
        raise RuntimeError("marker")

    monkeypatch.setattr(store, "_reconcile", fail)

    _pull(calendar_app)

    assert _states(calendar_app) == ["storage_failed", "storage_failed"]


class _Broken(FakeCalendarProvider):
    def pull(self, window: Window) -> list[PulledCalendar]:
        raise KeyError("marker-secret")


def test_an_unexpected_error_is_logged_by_class_and_the_app_carries_on(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    icloud = FakeCalendarProvider("icloud")
    app = create_app(
        settings,
        calendar_providers=[_Broken("google"), icloud],
        calendar_auto_pull=False,
    )
    escaped = []
    hook, threading.excepthook = threading.excepthook, escaped.append

    try:
        with _started(app) as client, caplog.at_level(logging.DEBUG):
            _pull(app)
            assert client.get("/api/health").status_code == 200
            assert _states(app) == ["rejected", "ok"]
            assert _status(app).sources[0].last_attempt_at is not None
            assert _status(app).sources[0].last_success_at is None
    finally:
        threading.excepthook = hook

    assert escaped == []
    assert len(icloud.windows) == 1
    assert "KeyError" in caplog.text
    assert "marker-secret" not in caplog.text


def _write(path: Path, content: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")


def test_configured_google_without_a_token_needs_sign_in(settings: Settings) -> None:
    client_file = {
        "installed": {
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    }
    _write(client_file_path(settings.private_dir), client_file)
    app = create_app(settings, calendar_auto_pull=False)

    with _started(app):
        assert _states(app)[0] == "needs_sign_in"
        # A token written while MILES runs is seen without a restart.
        _write(token_file_path(settings.private_dir), {"scopes": [READONLY_SCOPE]})
        assert _states(app)[0] == "never_pulled"
        # The token is unusable, so the real provider's pull ends before any call.
        _write(token_file_path(settings.private_dir), {})
        assert app.state.calendar.refresh() is True
        assert app.state.calendar.wait(10)
        assert _states(app)[0] == "needs_sign_in"


def test_configured_icloud_is_pulled_by_the_real_provider(settings: Settings) -> None:
    secret = settings.model_copy(
        update={
            "icloud_username": SecretStr("marker-user@example.invalid"),
            "icloud_app_password": SecretStr("marker-password"),
        }
    )
    app = create_app(secret, calendar_auto_pull=False)

    with _started(app):
        assert _states(app) == ["not_configured", "never_pulled"]
        # The suite's guard stops the connection before it leaves this computer.
        assert app.state.calendar.refresh() is True
        assert app.state.calendar.wait(10)
        assert _states(app)[1] == "rejected"
        assert "marker" not in repr(_status(app))


def test_refresh_leaves_an_unconfigured_source_alone(
    settings: Settings, engine: Engine
) -> None:
    google = FakeCalendarProvider("google")
    service = CalendarService(
        settings,
        Coordinator(engine, [google]),
        {"google": SourceConfig(False), "icloud": SourceConfig(False)},
    )

    assert service.refresh() is False
    assert google.windows == []


def test_the_status_holds_no_calendar_name(
    calendar_app: FastAPI, calendar_client: TestClient, calendar_providers: Fakes
) -> None:
    calendar_providers["google"].queue([_calendar(name="marker-name")])

    _pull(calendar_app)

    with Session(calendar_app.state.engine) as session:
        assert session.exec(select(Calendar.name)).all() == ["marker-name"]
    assert "marker" not in repr(asdict(_status(calendar_app)))


def test_shutdown_with_a_blocked_pull_returns_in_time_and_writes_nothing(
    calendar_app: FastAPI, calendar_providers: Fakes, engine: Engine
) -> None:
    google, icloud = calendar_providers["google"], calendar_providers["icloud"]
    google.queue([_calendar()])
    google.hold()

    with _started(calendar_app):
        service: CalendarService = calendar_app.state.calendar
        assert service.refresh()
        assert google.entered.wait(5)
        began = time.monotonic()

    assert time.monotonic() - began < 2
    google.release()
    assert service.wait(5)
    assert _rows(engine) == []
    assert icloud.windows == []
    assert service.refresh() is False


def test_shutdown_after_a_blocked_pull_raises_writes_nothing(
    settings: Settings, engine: Engine
) -> None:
    release = threading.Event()
    entered = threading.Event()

    class Broken(FakeCalendarProvider):
        def pull(self, window: Window) -> list[PulledCalendar]:
            entered.set()
            release.wait(10)
            raise KeyError("marker")

    app = create_app(
        settings, calendar_providers=[Broken("google")], calendar_auto_pull=False
    )
    with _started(app):
        service: CalendarService = app.state.calendar
        assert service.refresh()
        assert entered.wait(5)

    release.set()
    assert service.wait(5)
    assert _rows(engine) == []


def test_shutdown_waits_for_a_pull_that_ends_at_once(
    calendar_app: FastAPI, calendar_providers: Fakes
) -> None:
    google = calendar_providers["google"]
    google.hold()

    with _started(calendar_app):
        service: CalendarService = calendar_app.state.calendar
        assert service.refresh()
        assert google.entered.wait(5)
        threading.Timer(0.2, google.release).start()

    assert _pull_threads() == []


def test_the_pull_is_stopped_before_the_engine_is_disposed(
    calendar_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    with _started(calendar_app):
        engine = calendar_app.state.engine
        dispose = engine.dispose
        monkeypatch.setattr(
            calendar_app.state.calendar, "stop", lambda: calls.append("stop")
        )
        monkeypatch.setattr(
            engine, "dispose", lambda: (calls.append("dispose"), dispose())
        )

    assert calls == ["stop", "dispose"]


def test_a_route_gets_the_service(settings: Settings, tmp_path: Path) -> None:
    app = create_app(settings, calendar_providers=[], calendar_auto_pull=False)
    seen = []

    @app.post("/api/probe")
    def probe(calendar: CalendarDep, request: Request) -> None:
        seen.append(calendar is request.app.state.calendar)

    with _started(app) as client:
        assert client.post("/api/probe").status_code == 200
    assert seen == [True]


def test_with_isolated_settings_nothing_is_built_or_imported(tmp_path: Path) -> None:
    code = """
import sys
import threading
from pathlib import Path

from fastapi.testclient import TestClient

from miles.api import create_app
from miles.config import Settings

settings = Settings(db_path=Path(sys.argv[1]), private_dir=Path(sys.argv[2]))
app = create_app(settings)
with TestClient(app, base_url="http://127.0.0.1"):
    assert app.state.calendar.refresh() is False
    names = [thread.name for thread in threading.enumerate()]
    assert "miles-calendar-pull" not in names

libraries = ("google", "google_auth_oauthlib", "caldav", "icalendar",
             "recurring_ical_events")
loaded = [m for m in sys.modules if m.split(".")[0] in libraries]
assert not loaded, loaded
"""
    result = subprocess.run(
        [sys.executable, "-c", code, tmp_path / "miles.db", tmp_path / "private"],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
