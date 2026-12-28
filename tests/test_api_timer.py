"""Tests for ``/api/timer`` (synthetic data only)."""

import sqlite3
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, col, select

from conftest import BASE_URL
from miles.api import create_app
from miles.api.activity import local_zone
from miles.api.deps import get_session
from miles.config import Settings
from miles.db import base
from miles.db.timer import WorkPause, WorkRun
from miles.timer import rules

# 20:00 UTC, which is the next day in AHEAD.
T0 = datetime(2030, 1, 2, 20, 0, tzinfo=UTC)
AHEAD = timezone(timedelta(hours=13))
BEHIND = timezone(timedelta(hours=-11))
MARKER = "SyntheticMarker"

IDLE_FIELDS = {
    "run_id": None,
    "started_at": None,
    "pause_kind": None,
    "stretch_started_at": None,
    "on_task_seconds": None,
    "interval_seconds": None,
    "warn_in_seconds": None,
    "flag_in_seconds": None,
    "fix_max_minutes": rules.FIX_MAX_MINUTES,
}
# Every write, with a body it accepts.
WRITES = {
    "start": {},
    "pause": {"kind": "needs"},
    "resume": {},
    "stop": {},
    "fix": {"minutes": 0},
}


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def at(self, **since_start: float) -> None:
        self.now = T0 + timedelta(**since_start)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(base, "utc_now", lambda: clock.now)
    return clock


@pytest.fixture(autouse=True)
def _zone(app: FastAPI) -> None:
    app.dependency_overrides[local_zone] = lambda: AHEAD


def post(client: TestClient, action: str, **body: Any) -> dict[str, Any]:
    response = client.post(f"/api/timer/{action}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def get(client: TestClient) -> dict[str, Any]:
    response = client.get("/api/timer")
    assert response.status_code == 200
    return response.json()


def entries(client: TestClient) -> list[dict[str, Any]]:
    response = client.get("/api/activity", params={"kind": "work_run"})
    assert response.status_code == 200
    return response.json()["entries"]


def stored(app: FastAPI) -> list[list[dict[str, Any]]]:
    with Session(app.state.engine) as session:
        return [
            [row.model_dump() for row in session.exec(select(t).order_by(col(t.id)))]
            for t in (WorkRun, WorkPause)
        ]


def when(value: str) -> datetime:
    return datetime.fromisoformat(value)


def times(state: dict[str, Any]) -> dict[str, Any]:
    """The state with its instants parsed, to compare them as instants."""
    return {
        key: when(value)
        if key in ("as_of", "started_at", "stretch_started_at") and value
        else value
        for key, value in state.items()
    }


def test_a_run_from_start_to_stop(client: TestClient, clock: Clock) -> None:
    assert times(get(client)) == {"state": "idle", "as_of": T0, **IDLE_FIELDS}

    started = post(client, "start")
    run_id = started["run_id"]
    open_run = {
        "run_id": run_id,
        "started_at": T0,
        "fix_max_minutes": rules.FIX_MAX_MINUTES,
    }
    assert times(started) == {
        "state": "running",
        "as_of": T0,
        **open_run,
        "pause_kind": None,
        "stretch_started_at": T0,
        "on_task_seconds": 0,
        "interval_seconds": 0,
        "warn_in_seconds": 12600,
        "flag_in_seconds": 14400,
    }

    clock.at(minutes=10)
    paused = post(client, "pause", kind="off_task")
    assert times(paused) == {
        "state": "paused",
        "as_of": clock.now,
        **open_run,
        "pause_kind": "off_task",
        "stretch_started_at": clock.now,
        "on_task_seconds": 600,
        "interval_seconds": 600,
        "warn_in_seconds": 12600,
        "flag_in_seconds": 14400,
    }
    assert get(client) == paused

    clock.at(minutes=15)
    resumed = post(client, "resume")
    assert (resumed["state"], resumed["pause_kind"]) == ("running", None)
    assert (resumed["on_task_seconds"], resumed["interval_seconds"]) == (600, 0)
    assert entries(client) == []  # A pause writes no entry.

    clock.at(minutes=20)
    stopped = post(client, "stop")
    assert times(stopped) == {"state": "idle", "as_of": clock.now, **IDLE_FIELDS}
    assert get(client)["state"] == "idle"

    [entry] = entries(client)
    assert entry["item"] == {"type": "work_run", "id": str(run_id)}
    assert entry["duration_seconds"] == 900
    assert when(entry["occurred_at"]) == T0
    assert entry["day"] == "2030-01-03"  # The route's zone, not UTC.


@pytest.mark.parametrize(
    ("after", "state", "warn_in", "flag_in"),
    [
        ({"hours": 3, "minutes": 29, "seconds": 59}, "running", 1, 1801),
        ({"hours": 3, "minutes": 30}, "running", 0, 1800),
        ({"hours": 4}, "running", -1800, 0),
        ({"hours": 4, "microseconds": 1}, "flagged", None, None),
    ],
)
def test_the_countdown_to_the_warning_and_the_flag(
    client: TestClient,
    clock: Clock,
    after: dict[str, int],
    state: str,
    warn_in: int | None,
    flag_in: int | None,
) -> None:
    post(client, "start")

    clock.at(**after)
    answer = get(client)

    assert answer["state"] == state
    assert (answer["warn_in_seconds"], answer["flag_in_seconds"]) == (warn_in, flag_in)


@pytest.mark.parametrize(
    ("before", "action", "code"),
    [
        ([], "pause", "timer_not_running"),
        ([], "resume", "timer_not_running"),
        ([], "stop", "timer_not_running"),
        ([], "fix", "timer_not_running"),
        (["start"], "start", "timer_already_running"),
        (["start"], "resume", "timer_not_paused"),
        (["start"], "fix", "timer_not_flagged"),
        (["start", "pause"], "pause", "timer_already_paused"),
        (["start", "wait"], "start", "timer_needs_fix"),
        (["start", "wait"], "pause", "timer_needs_fix"),
        (["start", "wait"], "resume", "timer_needs_fix"),
        (["start", "wait"], "stop", "timer_needs_fix"),
    ],
)
def test_a_refused_action(
    client: TestClient,
    app: FastAPI,
    clock: Clock,
    before: list[str],
    action: str,
    code: str,
) -> None:
    for step in before:
        if step == "wait":
            clock.at(hours=5)
        else:
            post(client, step, **WRITES[step])
    rows, recorded = stored(app), entries(client)

    response = client.post(f"/api/timer/{action}", json=WRITES[action])

    assert response.status_code == 409
    body = response.json()
    assert set(body) == {"detail", "code"}
    assert body["code"] == code
    assert stored(app) == rows
    assert entries(client) == recorded == []


@pytest.mark.parametrize("action", WRITES)
def test_a_body_takes_no_extra_field_and_must_be_sent(
    client: TestClient, app: FastAPI, clock: Clock, action: str
) -> None:
    path = f"/api/timer/{action}"

    extra = client.post(path, json={**WRITES[action], "started_at": MARKER})
    missing = client.post(path)

    for response in (extra, missing):
        assert response.status_code == 422
        assert response.json()["code"] == "validation_failed"
        assert MARKER not in response.text
    assert stored(app) == [[], []]


@pytest.mark.parametrize(
    ("action", "body"),
    [
        ("pause", {}),
        ("pause", {"kind": MARKER}),
        ("fix", {}),
        ("fix", {"minutes": MARKER}),
        ("fix", {"minutes": "5"}),
        ("fix", {"minutes": 5.0}),
        ("fix", {"minutes": True}),
        ("fix", {"minutes": -1}),
        ("fix", {"minutes": 241}),
    ],
)
def test_a_bad_value_is_refused_without_being_repeated(
    client: TestClient,
    app: FastAPI,
    clock: Clock,
    action: str,
    body: dict[str, Any],
) -> None:
    post(client, "start")
    if action == "fix":
        clock.at(hours=5)
    rows = stored(app)

    response = client.post(f"/api/timer/{action}", json=body)

    assert response.status_code == 422
    assert MARKER not in response.text
    assert "241" not in response.text
    assert stored(app) == rows


@pytest.mark.parametrize("paused", [False, True])
def test_a_run_past_the_cap_reads_as_flagged(
    client: TestClient, clock: Clock, paused: bool
) -> None:
    post(client, "start")
    clock.at(minutes=10)
    if paused:
        post(client, "pause", kind="needs")
    clock.at(hours=4, minutes=11)

    state = get(client)

    assert state["state"] == "flagged"
    assert state["pause_kind"] == ("needs" if paused else None)
    assert when(state["stretch_started_at"]) == (
        T0 + timedelta(minutes=10) if paused else T0
    )
    assert state["on_task_seconds"] == (600 if paused else 0)
    assert entries(client) == []


@pytest.mark.parametrize("minutes", [0, 25, 240])
def test_a_run_fixed_days_later_is_recorded(
    client: TestClient, app: FastAPI, clock: Clock, minutes: int
) -> None:
    # Another zone than in the stop's test, so one of the two differs from the
    # computer's wherever the tests run.
    app.dependency_overrides[local_zone] = lambda: BEHIND
    run_id = post(client, "start")["run_id"]
    clock.at(days=3)

    fixed = post(client, "fix", minutes=minutes)

    assert times(fixed) == {"state": "idle", "as_of": clock.now, **IDLE_FIELDS}
    [entry] = entries(client)
    assert entry["item"] == {"type": "work_run", "id": str(run_id)}
    assert entry["duration_seconds"] == minutes * 60
    assert when(entry["occurred_at"]) == T0
    assert entry["day"] == "2030-01-02"


def test_a_refusal_releases_the_write_lock(
    client: TestClient, app: FastAPI, settings: Settings, clock: Clock
) -> None:
    # A session that stays open after the request, so only the route can roll back.
    with Session(app.state.engine) as session:
        app.dependency_overrides[get_session] = lambda: session
        response = client.post("/api/timer/stop", json={})
        assert response.status_code == 409

        other = sqlite3.connect(settings.db_path, timeout=0, isolation_level=None)
        try:
            other.execute("BEGIN IMMEDIATE")
            other.execute("ROLLBACK")
        finally:
            other.close()


@pytest.mark.parametrize("action", ["stop", "fix"])
def test_a_lost_entry_does_not_fail_the_action(
    client: TestClient, app: FastAPI, clock: Clock, action: str
) -> None:
    post(client, "start")
    if action == "fix":
        clock.at(hours=5)
    with app.state.engine.begin() as connection:
        connection.execute(text("DROP TABLE activity_entry"))

    assert post(client, action, **WRITES[action])["state"] == "idle"

    [run], _ = stored(app)
    assert run["ended_at"] is not None


@pytest.mark.parametrize("action", WRITES)
def test_a_failed_commit_stores_nothing_and_leaves_no_lock(
    client: TestClient,
    app: FastAPI,
    settings: Settings,
    clock: Clock,
    action: str,
) -> None:
    before = {
        "start": [],
        "pause": ["start"],
        "resume": ["start", "pause"],
        "stop": ["start"],
        "fix": ["start"],
    }[action]
    for step in before:
        post(client, step, **WRITES[step])
    if action == "fix":
        clock.at(hours=5)
    rows = stored(app)

    def wait_briefly(connection: Any, *_: Any) -> None:
        connection.execute("PRAGMA busy_timeout = 50")

    event.listen(app.state.engine, "checkout", wait_briefly)
    # Another connection in the middle of a read, so no commit can go through.
    reader = sqlite3.connect(settings.db_path, isolation_level=None)
    try:
        reader.execute("BEGIN")
        reader.execute("SELECT * FROM work_run").fetchall()
        with pytest.raises(OperationalError):
            client.post(f"/api/timer/{action}", json=WRITES[action])
    finally:
        reader.close()

    other = sqlite3.connect(settings.db_path, timeout=0, isolation_level=None)
    try:
        other.execute("BEGIN IMMEDIATE")
        other.execute("ROLLBACK")
    finally:
        other.close()
    assert stored(app) == rows
    assert entries(client) == []


@pytest.mark.parametrize("paused", [False, True])
def test_an_open_run_survives_a_restart(
    settings: Settings, clock: Clock, paused: bool
) -> None:
    with TestClient(create_app(settings), base_url=BASE_URL) as first:
        post(first, "start")
        if paused:
            clock.at(minutes=5)
            post(first, "pause", kind="needs")
        clock.at(minutes=10)
        before = get(first)

    with TestClient(create_app(settings), base_url=BASE_URL) as second:
        assert get(second) == before
    assert before["state"] == ("paused" if paused else "running")


def test_three_runs_reach_the_hours_and_the_history(
    client: TestClient, app: FastAPI, clock: Clock
) -> None:
    # 09:00 on Wednesday 2 January 2030 in the route's zone.
    wednesday = {"days": -1}
    ids = []
    steps: list[tuple[int, str, dict[str, Any]]] = [
        (0, "start", {}),
        (60, "pause", {"kind": "needs"}),
        (70, "resume", {}),
        (100, "stop", {}),  # 90 minutes on task.
        (120, "start", {}),
        (150, "pause", {"kind": "off_task"}),
        (175, "resume", {}),
        (200, "stop", {}),  # 55 minutes.
        (240, "start", {}),
        (275, "stop", {}),  # 35 minutes.
    ]
    for minute, action, body in steps:
        clock.at(**wednesday, minutes=minute)
        state = post(client, action, **body)
        if action == "start":
            ids.append(state["run_id"])

    today = client.get("/api/hours").json()
    assert (today["today_seconds"], today["off_task_today_seconds"]) == (
        180 * 60,
        25 * 60,
    )

    # On Thursday the finished days are Monday to Wednesday. Tuesday is off.
    clock.at()
    before = client.get("/api/hours").json()
    day = {"start": "2030-01-01", "end": "2030-01-01"}
    assert client.post("/api/days-off", json=day).status_code == 200
    after = client.get("/api/hours").json()

    assert (before["working_days"], before["average_seconds"]) == (3, 60 * 60)
    assert (after["working_days"], after["average_seconds"]) == (2, 90 * 60)
    assert after["week_seconds"] == 180 * 60
    assert sorted(
        (entry["item"]["id"], entry["duration_seconds"]) for entry in entries(client)
    ) == sorted(zip(map(str, ids), [90 * 60, 55 * 60, 35 * 60], strict=True))
