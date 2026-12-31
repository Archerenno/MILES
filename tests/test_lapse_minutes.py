"""Minutes lost on a lapse, through the HTTP API (synthetic data only)."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlmodel import Session, select

from miles.api.activity import local_zone
from miles.db import base
from miles.db.activity import ActivityEntry
from miles.timer import runs

# A Wednesday, so there are two finished days in the week.
TODAY = date(2030, 1, 16)


def _at(hour: int, minute: int = 0, day: date = TODAY) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


class World:
    """A clock that the test moves, and the API as the UI uses it."""

    def __init__(self, client: TestClient, engine: Engine) -> None:
        self.client = client
        self.engine = engine
        self.now = _at(9)

    def post(self, path: str, **body: Any) -> dict[str, Any]:
        response = self.client.post(f"/api/timer/{path}", json=body)
        assert response.status_code == 200, response.text
        return response.json()

    def lapse(self, **body: Any) -> dict[str, Any]:
        response = self.client.post(
            "/api/activity/lapses", json={"cause": "tired"} | body
        )
        assert response.status_code == 201, response.text
        return response.json()

    def timer(self) -> dict[str, Any]:
        return self.client.get("/api/timer").json()

    def hours(self) -> tuple[int, int]:
        """Today's minutes on task and off task."""
        answer = self.client.get("/api/hours").json()
        return (
            answer["today_seconds"] // 60,
            answer["off_task_today_seconds"] // 60,
        )

    def lapses(self) -> list[ActivityEntry]:
        with Session(self.engine) as session:
            query = select(ActivityEntry).where(ActivityEntry.kind == "lapse")
            return list(session.exec(query))


@pytest.fixture
def world(app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> World:
    made = World(client, app.state.engine)
    app.dependency_overrides[local_zone] = lambda: UTC
    monkeypatch.setattr(base, "utc_now", lambda: made.now)
    return made


def test_a_lapse_during_a_run_moves_its_minutes_to_off_task(world: World) -> None:
    world.post("start")
    world.now = _at(10)
    assert world.hours() == (60, 0)

    stored = world.lapse(minutes=20)

    assert stored["duration_seconds"] == 1200
    assert stored["occurred_at"] == "2030-01-16T09:40:00Z"
    assert world.hours() == (40, 20)
    assert world.timer()["on_task_seconds"] == 40 * 60


def test_the_same_lapse_after_the_run_ended_gives_the_same_totals(
    world: World,
) -> None:
    world.post("start")
    world.now = _at(10)
    world.post("stop")
    world.now = _at(11)

    world.lapse(minutes=20, time="09:40")

    assert world.hours() == (40, 20)


def test_a_lapse_without_minutes_changes_no_total(world: World) -> None:
    world.post("start")
    world.now = _at(10)
    before = (world.hours(), world.timer()["interval_seconds"])

    assert world.lapse()["duration_seconds"] is None
    world.lapse(time="09:30")

    assert (world.hours(), world.timer()["interval_seconds"]) == before


@pytest.mark.parametrize(
    ("kind", "off_task"),
    [pytest.param("off_task", 30, id="off task"), pytest.param("needs", 10, id="need")],
)
def test_time_already_paused_is_not_taken_off_again(
    world: World, kind: str, off_task: int
) -> None:
    world.post("start")
    world.now = _at(9, 30)
    world.post("pause", kind=kind)
    world.now = _at(9, 50)
    world.post("resume")
    world.now = _at(10)

    # 9:40 to 10:00: ten minutes of it were paused.
    world.lapse(minutes=20)

    assert world.hours() == (30, off_task)


def test_a_lapse_during_an_open_pause_counts_once(world: World) -> None:
    world.post("start")
    world.now = _at(9, 30)
    world.post("pause", kind="off_task")
    world.now = _at(10)

    world.lapse(minutes=40)

    assert world.hours() == (20, 40)


def test_overlapping_lapses_count_once(world: World) -> None:
    world.post("start")
    world.now = _at(10)

    world.lapse(minutes=20, time="09:00")
    world.lapse(minutes=20, time="09:10")

    assert world.hours() == (30, 30)


def test_a_lapse_that_starts_before_the_run_is_taken_off_only_inside_it(
    world: World,
) -> None:
    world.post("start")
    world.now = _at(10)

    world.lapse(minutes=30, time="08:45")

    assert world.hours() == (45, 30)


def test_a_lapse_outside_any_run_adds_only_off_task_time(world: World) -> None:
    world.post("start")
    world.now = _at(10)
    world.post("stop")
    world.now = _at(12)

    world.lapse(minutes=20)

    assert world.hours() == (60, 20)


def test_the_week_and_the_average_lose_the_minutes(world: World) -> None:
    monday = TODAY - timedelta(days=2)
    world.now = _at(9, day=monday)
    world.post("start")
    world.now = _at(11, day=monday)
    world.post("stop")
    world.now = _at(12)

    world.lapse(minutes=30, day=monday.isoformat(), time="09:00")

    answer = world.client.get("/api/hours").json()
    assert answer["week_seconds"] == 90 * 60
    # Monday and Tuesday are the finished days.
    assert answer["average_seconds"] == 45 * 60
    assert world.hours() == (0, 0)


def test_an_earlier_day_with_no_time_keeps_its_length_and_changes_nothing(
    world: World,
) -> None:
    yesterday = TODAY - timedelta(days=1)
    world.now = _at(9, day=yesterday)
    world.post("start")
    world.now = _at(10, day=yesterday)
    world.post("stop")
    world.now = _at(12)
    before = world.client.get("/api/hours").json()

    stored = world.lapse(minutes=20, day=yesterday.isoformat())

    assert (stored["duration_seconds"], stored["occurred_at"]) == (1200, None)
    assert world.client.get("/api/hours").json() == before


def test_a_lapse_restarts_the_interval(world: World) -> None:
    world.post("start")
    world.now = _at(10)

    world.lapse(minutes=10, time="09:20")

    state = world.timer()
    assert state["interval_seconds"] == 30 * 60
    assert state["on_task_seconds"] == 50 * 60

    world.lapse(minutes=1)
    world.now = _at(10, 5)
    assert world.timer()["interval_seconds"] == 5 * 60


def test_the_history_entry_of_a_run_is_the_same_whenever_a_lapse_is_logged(
    world: World,
) -> None:
    world.post("start")
    world.now = _at(10)
    world.lapse(minutes=20)
    world.post("stop")

    entries = world.client.get("/api/activity", params={"kind": "work_run"}).json()

    # The run less its pauses: a lapse changes the totals, not the run's entry.
    assert entries["entries"][0]["duration_seconds"] == 60 * 60


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"minutes": 1}, id="shortest"),
        pytest.param({"minutes": 240}, id="longest"),
        pytest.param({"minutes": 30, "time": "09:30"}, id="ends now"),
    ],
)
def test_the_limits_are_accepted(world: World, body: dict[str, Any]) -> None:
    world.now = _at(10)

    assert world.lapse(**body)["duration_seconds"] == body["minutes"] * 60


def test_a_lapse_that_would_end_in_the_future_is_refused(world: World) -> None:
    world.now = _at(10)

    response = world.client.post(
        "/api/activity/lapses",
        json={"cause": "tired", "time": "09:30", "minutes": 31},
    )

    assert response.status_code == 422
    assert response.json()["errors"][0]["msg"] == (
        "The lapse would end in the future. Check the time and minutes lost."
    )
    assert world.lapses() == []


@pytest.mark.parametrize("minutes", [0, -5, 241, 1.5, 20.0, "20", True])
def test_minutes_that_are_not_1_to_240_are_refused(world: World, minutes: Any) -> None:
    response = world.client.post(
        "/api/activity/lapses", json={"cause": "tired", "minutes": minutes}
    )

    assert response.status_code == 422
    assert world.lapses() == []


def test_the_timer_counts_a_lapse_that_began_before_the_run(world: World) -> None:
    world.post("start")
    world.now = _at(10)

    world.lapse(minutes=30, time="08:45")

    assert world.timer()["on_task_seconds"] == 45 * 60


def test_a_block_with_a_lapse_has_not_just_started(world: World) -> None:
    world.post("start")
    world.now = _at(9, 10)
    with Session(world.engine) as session:
        assert runs.just_started(session)

    world.lapse(minutes=5)

    with Session(world.engine) as session:
        assert not runs.just_started(session)
