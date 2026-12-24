"""The calendar scheduler: when a source is due, and the task (#163)."""

import asyncio
import logging
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine
from sqlmodel import Session

from conftest import BASE_URL
from fake_calendar import FakeCalendarProvider
from miles.api import create_app
from miles.calendar import scheduler, store
from miles.calendar.coordinator import Coordinator
from miles.calendar.due import is_due
from miles.calendar.model import ProviderError
from miles.calendar.service import CalendarService
from miles.calendar.sources import SourceConfig
from miles.config import Settings
from miles.db import base
from miles.db.calendar import CalendarSource
from miles.db.migrate import migrate_to_head

NOW = datetime(2031, 3, 14, 12, 0, tzinfo=UTC)
SECOND = timedelta(seconds=1)
HOUR = timedelta(hours=1)
QUARTER = timedelta(minutes=15)
AHEAD = timedelta(days=30)


class Clock:
    def __init__(self) -> None:
        self.now = NOW


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(base, "utc_now", lambda: clock.now)
    return clock


@pytest.fixture
def migrated(settings: Settings, engine: Engine) -> Engine:
    migrate_to_head(settings)
    return engine


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    """The task checks every few milliseconds, not every minute."""
    monkeypatch.setattr(scheduler, "INTERVAL", 0.01)


def _service(
    settings: Settings,
    engine: Engine,
    *providers: FakeCalendarProvider,
    configured: bool = True,
) -> CalendarService:
    """A service as one run of MILES would hold it."""
    configs = {source: SourceConfig(False) for source in ("google", "icloud")}
    for provider in providers:
        configs[provider.source] = SourceConfig(configured)
    return CalendarService(settings, Coordinator(engine, providers), configs)


def _check(service: CalendarService, engine: Engine) -> bool:
    """One check, and the end of the pull it started."""
    with Session(engine) as session:
        started = service.pull_due(session)
    assert service.wait(5)
    return started


def _store(engine: Engine, attempted: datetime | None, succeeded: datetime | None):
    with Session(engine) as session:
        session.add(
            CalendarSource(
                source="google",
                last_attempt_at=attempted,
                last_success_at=succeeded,
            )
        )
        session.commit()


def _until(done: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 5
    while not done():
        assert time.monotonic() < deadline
        time.sleep(0.005)


def test_the_limits_are_an_hour_and_a_quarter_of_an_hour() -> None:
    assert scheduler.INTERVAL == 60
    assert is_due(NOW, None, None)
    assert not is_due(NOW, None, NOW - HOUR + SECOND)
    assert is_due(NOW, None, NOW - HOUR)
    assert not is_due(NOW, NOW - QUARTER + SECOND, None)
    assert is_due(NOW, NOW - QUARTER, None)


@pytest.mark.parametrize(
    ("attempted", "succeeded", "due"),
    [
        (None, None, True),
        # The hour since the last success.
        (NOW - HOUR, NOW - HOUR + SECOND, False),
        (NOW - HOUR, NOW - HOUR, True),
        # The quarter of an hour since the last attempt, never succeeded or old.
        (NOW - QUARTER + SECOND, None, False),
        (NOW - QUARTER, None, True),
        (NOW - QUARTER + SECOND, NOW - 2 * HOUR, False),
        (NOW - QUARTER, NOW - 2 * HOUR, True),
        # Times in the future, left by a clock that has since been set back.
        (NOW + AHEAD, NOW + AHEAD, True),
        (NOW + SECOND, NOW + SECOND, True),
        (NOW + AHEAD, None, True),
        (None, NOW + AHEAD, True),
        # The other time still applies.
        (NOW + AHEAD, NOW - HOUR + SECOND, False),
        (NOW + AHEAD, NOW - HOUR, True),
        (NOW - QUARTER + SECOND, NOW + AHEAD, False),
        (NOW - QUARTER, NOW + AHEAD, True),
        # A time of this very moment is not in the future.
        (NOW, None, False),
        (None, NOW, False),
    ],
)
def test_the_stored_times_decide_whether_a_source_is_pulled(
    settings: Settings,
    migrated: Engine,
    clock: Clock,
    attempted: datetime | None,
    succeeded: datetime | None,
    due: bool,
) -> None:
    google = FakeCalendarProvider("google")
    _store(migrated, attempted, succeeded)

    assert _check(_service(settings, migrated, google), migrated) is due
    assert len(google.windows) == int(due)


def test_a_source_that_is_not_configured_is_never_due(
    settings: Settings, migrated: Engine
) -> None:
    google = FakeCalendarProvider("google")
    service = _service(settings, migrated, google, configured=False)

    assert service.has_configured_source is False
    assert _check(service, migrated) is False
    assert google.windows == []


def test_only_the_due_source_is_pulled(
    settings: Settings, migrated: Engine, clock: Clock
) -> None:
    google = FakeCalendarProvider("google")
    icloud = FakeCalendarProvider("icloud")
    _store(migrated, NOW - HOUR, NOW - SECOND)

    assert _check(_service(settings, migrated, google, icloud), migrated)
    assert (len(google.windows), len(icloud.windows)) == (0, 1)


def test_a_failed_source_waits_a_quarter_of_an_hour(
    settings: Settings, migrated: Engine, clock: Clock
) -> None:
    google = FakeCalendarProvider("google", [ProviderError("unreachable", "Boom")])
    service = _service(settings, migrated, google)
    assert _check(service, migrated)

    clock.now = NOW + QUARTER - SECOND
    assert not _check(service, migrated)
    clock.now = NOW + QUARTER
    assert _check(service, migrated)
    assert len(google.windows) == 2


@pytest.mark.parametrize("category", ["needs_sign_in", "auth_failed"])
def test_a_refused_sign_in_is_tried_once_per_start(
    settings: Settings, migrated: Engine, clock: Clock, category: str
) -> None:
    refusal = ProviderError(category, "Boom")
    google = FakeCalendarProvider("google", [refusal, refusal, refusal])
    service = _service(settings, migrated, google)
    assert _check(service, migrated)

    clock.now = NOW + 24 * HOUR
    assert not _check(service, migrated)
    assert len(google.windows) == 1

    # A restart forgets, though the stored outcome stays.
    restarted = _service(settings, migrated, google)
    assert _check(restarted, migrated)
    clock.now += 24 * HOUR
    assert not _check(restarted, migrated)
    assert len(google.windows) == 2


def test_a_manual_refresh_that_works_ends_the_wait(
    settings: Settings, migrated: Engine, clock: Clock
) -> None:
    google = FakeCalendarProvider("google", [ProviderError("auth_failed", "Boom")])
    service = _service(settings, migrated, google)
    assert _check(service, migrated)

    assert service.refresh()
    assert service.wait(5)
    clock.now = NOW + HOUR

    assert _check(service, migrated)
    assert len(google.windows) == 3


def test_a_manual_refresh_refused_again_keeps_waiting(
    settings: Settings, migrated: Engine, clock: Clock
) -> None:
    refusal = ProviderError("auth_failed", "Boom")
    google = FakeCalendarProvider("google", [refusal, refusal])
    service = _service(settings, migrated, google)
    assert _check(service, migrated)

    assert service.refresh()
    assert service.wait(5)
    clock.now = NOW + HOUR

    assert not _check(service, migrated)
    assert len(google.windows) == 2


def test_a_refusal_that_cannot_be_stored_still_stops_the_tries(
    settings: Settings,
    migrated: Engine,
    clock: Clock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*args: object) -> None:
        raise RuntimeError("marker")

    monkeypatch.setattr(store, "_status", fail)
    google = FakeCalendarProvider("google", [ProviderError("auth_failed", "Boom")])
    service = _service(settings, migrated, google)
    assert _check(service, migrated)

    clock.now = NOW + HOUR

    assert not _check(service, migrated)
    assert len(google.windows) == 1


def test_an_attempt_that_cannot_be_stored_still_waits(
    settings: Settings,
    migrated: Engine,
    clock: Clock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*args: object) -> None:
        raise RuntimeError("marker")

    monkeypatch.setattr(store, "_status", fail)
    google = FakeCalendarProvider("google")
    service = _service(settings, migrated, google)
    assert _check(service, migrated)

    clock.now = NOW + QUARTER - SECOND
    assert not _check(service, migrated)
    clock.now = NOW + QUARTER
    assert _check(service, migrated)


def test_a_clock_set_back_while_miles_runs_does_not_stop_the_pulls(
    settings: Settings, migrated: Engine, clock: Clock
) -> None:
    google = FakeCalendarProvider("google")
    service = _service(settings, migrated, google)
    clock.now = NOW + AHEAD
    assert _check(service, migrated)

    clock.now = NOW
    assert _check(service, migrated)
    # The pull rewrote the times, so the usual limit applies again.
    clock.now = NOW + HOUR - SECOND
    assert not _check(service, migrated)
    clock.now = NOW + HOUR
    assert _check(service, migrated)
    assert len(google.windows) == 3


def test_a_future_stored_attempt_does_not_hide_this_runs_attempt(
    settings: Settings,
    migrated: Engine,
    clock: Clock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*args: object) -> None:
        raise RuntimeError("marker")

    monkeypatch.setattr(store, "_status", fail)
    _store(migrated, NOW + AHEAD, NOW + AHEAD)
    google = FakeCalendarProvider("google")
    service = _service(settings, migrated, google)
    assert _check(service, migrated)

    clock.now = NOW + QUARTER - SECOND
    assert not _check(service, migrated)
    clock.now = NOW + QUARTER
    assert _check(service, migrated)


def test_a_run_that_begins_during_the_check_is_not_taken_for_the_future(
    settings: Settings,
    migrated: Engine,
    clock: Clock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    google = FakeCalendarProvider("google")
    service = _service(settings, migrated, google)

    def just_attempted(self: Coordinator, source: str) -> datetime:
        clock.now += SECOND
        return clock.now

    monkeypatch.setattr(Coordinator, "last_attempt", just_attempted)

    assert not _check(service, migrated)


@pytest.mark.parametrize("category", ["needs_sign_in", "auth_failed"])
def test_a_refused_sign_in_still_waits_when_the_clock_is_set_back(
    settings: Settings, migrated: Engine, clock: Clock, category: str
) -> None:
    google = FakeCalendarProvider("google", [ProviderError(category, "Boom")])
    service = _service(settings, migrated, google)
    clock.now = NOW + AHEAD
    assert _check(service, migrated)

    clock.now = NOW
    assert not _check(service, migrated)
    assert len(google.windows) == 1


def test_no_second_pull_starts_while_one_runs(
    settings: Settings, migrated: Engine, clock: Clock
) -> None:
    google = FakeCalendarProvider("google")
    google.hold()
    service = _service(settings, migrated, google)
    with Session(migrated) as session:
        assert service.pull_due(session)
    assert google.entered.wait(5)
    clock.now = NOW + 24 * HOUR

    with Session(migrated) as session:
        assert not service.pull_due(session)

    google.release()
    assert service.wait(5)
    assert len(google.windows) == 1


@pytest.fixture
def google() -> Iterator[FakeCalendarProvider]:
    provider = FakeCalendarProvider("google")
    yield provider
    provider.release()


@pytest.mark.usefixtures("quick")
def test_an_overdue_source_is_pulled_straight_after_start_and_again_later(
    settings: Settings,
    migrated: Engine,
    clock: Clock,
    google: FakeCalendarProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Only the first check can be what pulls.
    monkeypatch.setattr(scheduler, "INTERVAL", 3600)
    _store(migrated, NOW - 24 * HOUR, NOW - 24 * HOUR)
    app = create_app(settings, calendar_providers=[google])

    with TestClient(app, base_url=BASE_URL):
        assert google.entered.wait(5)


@pytest.mark.usefixtures("quick")
def test_the_task_keeps_checking_the_clock(
    settings: Settings, clock: Clock, google: FakeCalendarProvider
) -> None:
    app = create_app(settings, calendar_providers=[google])

    with TestClient(app, base_url=BASE_URL):
        _until(lambda: len(google.windows) == 1)
        assert app.state.calendar.wait(5)
        time.sleep(0.1)
        assert len(google.windows) == 1
        clock.now = NOW + HOUR
        _until(lambda: len(google.windows) == 2)


@pytest.mark.usefixtures("quick")
def test_an_error_in_the_task_is_logged_by_class_and_it_carries_on(
    settings: Settings,
    google: FakeCalendarProvider,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    real = CalendarService.pull_due
    calls = []

    def flaky(self: CalendarService, session: Session) -> bool:
        calls.append(None)
        if len(calls) == 1:
            raise KeyError("marker-secret")
        return real(self, session)

    monkeypatch.setattr(CalendarService, "pull_due", flaky)
    app = create_app(settings, calendar_providers=[google])

    with caplog.at_level(logging.DEBUG), TestClient(app, base_url=BASE_URL) as client:
        assert google.entered.wait(5)
        assert client.get("/api/health").status_code == 200

    assert "KeyError" in caplog.text
    assert "marker-secret" not in caplog.text


def _record_runs(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    runs = []

    async def run(*args: object) -> None:
        runs.append("started")
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            runs.append("cancelled")
            raise

    monkeypatch.setattr(scheduler, "run", run)
    return runs


def test_no_task_is_started_with_no_source_configured(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = _record_runs(monkeypatch)

    with TestClient(app, base_url=BASE_URL) as client:
        client.get("/api/health")

    assert runs == []


def test_no_task_is_started_when_automatic_pulling_is_off(
    calendar_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = _record_runs(monkeypatch)

    with TestClient(calendar_app, base_url=BASE_URL) as client:
        client.get("/api/health")

    assert runs == []


def test_a_configured_source_starts_the_task(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = _record_runs(monkeypatch)
    secret = settings.model_copy(
        update={
            "icloud_username": SecretStr("marker@example.invalid"),
            "icloud_app_password": SecretStr("marker"),
        }
    )

    with TestClient(create_app(secret), base_url=BASE_URL) as client:
        client.get("/api/health")

    assert runs == ["started", "cancelled"]


def test_the_task_is_cancelled_before_the_pull_thread_is_stopped(
    settings: Settings,
    google: FakeCalendarProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runs = _record_runs(monkeypatch)
    app = create_app(settings, calendar_providers=[google])

    with TestClient(app, base_url=BASE_URL) as client:
        client.get("/api/health")
        monkeypatch.setattr(app.state.calendar, "stop", lambda: runs.append("stop"))

    assert runs == ["started", "cancelled", "stop"]


@pytest.mark.parametrize(("seconds", "finishes"), [(0.2, True), (3, False)])
def test_shutdown_gives_a_check_under_way_a_short_moment(
    settings: Settings,
    google: FakeCalendarProvider,
    monkeypatch: pytest.MonkeyPatch,
    seconds: float,
    finishes: bool,
) -> None:
    entered = threading.Event()
    release = threading.Event()
    events = []

    def slow(self: CalendarService, session: Session) -> bool:
        entered.set()
        release.wait(seconds)
        events.append("checked")
        return False

    monkeypatch.setattr(CalendarService, "pull_due", slow)
    app = create_app(settings, calendar_providers=[google])

    with TestClient(app, base_url=BASE_URL):
        assert entered.wait(5)
        engine = app.state.engine
        dispose = engine.dispose
        monkeypatch.setattr(
            engine, "dispose", lambda: (events.append("disposed"), dispose())
        )
        began = time.monotonic()

    # The client waits for the worker thread itself, so only the order is timed.
    assert events[0] == ("checked" if finishes else "disposed")
    release.set()
    assert time.monotonic() - began < 5


def test_the_check_does_not_run_on_the_event_loop(
    settings: Settings,
    migrated: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    threads = []
    checked = threading.Event()

    def pull_due(self: CalendarService, session: Session) -> bool:
        threads.append(threading.current_thread())
        checked.set()
        return False

    monkeypatch.setattr(CalendarService, "pull_due", pull_due)

    async def main() -> None:
        task = asyncio.create_task(
            scheduler.run(_service(settings, migrated), migrated)
        )
        while not checked.is_set():
            await asyncio.sleep(0.005)
        task.cancel()
        await asyncio.wait([task])

    asyncio.run(asyncio.wait_for(main(), 5))

    assert threads[0] is not threading.current_thread()
