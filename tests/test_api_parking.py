"""Tests for ``/api/parking``: parking and the flow block (synthetic data only)."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from conftest import BASE_URL
from miles.api import create_app
from miles.api.activity import local_zone
from miles.config import Settings
from miles.db import base

# Local midnight in AHEAD is 11:00 UTC. T0 is 09:00 local on 3 January.
AHEAD = timezone(timedelta(hours=13))
T0 = datetime(2030, 1, 2, 20, 0, tzinfo=UTC)
TASK = "Invented tax return"


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def at(self, days: int = 0, **since_start: float) -> None:
        self.now = T0 + timedelta(days=days, **since_start)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(base, "utc_now", lambda: clock.now)
    return clock


@pytest.fixture(autouse=True)
def _zone(app: FastAPI) -> None:
    app.dependency_overrides[local_zone] = lambda: AHEAD


def status(client: TestClient) -> dict[str, Any]:
    response = client.get("/api/parking")
    assert response.status_code == 200, response.text
    return response.json()


def park(client: TestClient, name: str = TASK, reason: str = "boring", **more: str):
    return client.post(
        "/api/parking/parks", json={"name": name, "reason": reason, **more}
    )


def parked(client: TestClient, name: str = TASK, **more: str) -> dict[str, Any]:
    response = park(client, name, **more)
    assert response.status_code == 200, response.text
    return response.json()


def timer(client: TestClient, action: str, **body: Any) -> dict[str, Any]:
    response = client.post(f"/api/timer/{action}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def flow(client: TestClient):
    return client.post("/api/parking/flow-blocks", json={})


def waiting(client: TestClient) -> list[tuple[str, float]]:
    return [(t["name"], t["remaining_seconds"]) for t in status(client)["waiting"]]


def entries(client: TestClient, kind: str) -> list[dict[str, Any]]:
    response = client.get("/api/activity", params={"kind": kind})
    return response.json()["entries"]


def rows(client: TestClient, sql: str) -> list[tuple]:
    with client.app.state.engine.connect() as connection:
        return [tuple(row) for row in connection.execute(text(sql))]


def test_a_park_stores_the_task_and_adds_to_the_debt(client, clock) -> None:
    assert status(client)["debt_seconds"] == 0
    first = parked(client, "  " + TASK + " ", reason=" boring ")
    assert first["debt_seconds"] == 900
    assert first["tasks"] == [TASK]
    assert parked(client, "Invented email")["debt_seconds"] == 1800
    assert rows(client, "SELECT name, reason, price_seconds, change FROM park") == [
        (TASK, "boring", 900, None),
        ("Invented email", "boring", 900, None),
    ]
    [_, entry] = entries(client, "task_parked")
    assert entry["item"] == {"type": "park", "id": "1"}
    assert entry["note"] is None


@pytest.mark.parametrize("state", ["idle", "running", "paused"])
def test_parking_leaves_the_timer_as_it_is(client, clock, state) -> None:
    if state != "idle":
        timer(client, "start")
    if state == "paused":
        timer(client, "pause", kind="needs")
    parked(client)
    assert client.get("/api/timer").json()["state"] == state


def test_a_task_comes_back_the_next_day_and_returns_after_its_time(
    client, clock
) -> None:
    parked(client)
    timer(client, "start")
    assert waiting(client) == []  # Not on the day it was parked.
    timer(client, "stop")

    clock.at(days=1)
    assert waiting(client) == []  # Not before the timer is started.
    timer(client, "start")
    assert waiting(client) == [(TASK, 900)]
    assert status(client)["counting"] is True

    clock.at(days=1, minutes=5)
    timer(client, "pause", kind="needs")
    clock.at(days=1, minutes=65)
    assert waiting(client) == [(TASK, 600)]
    assert status(client)["counting"] is False

    timer(client, "resume")
    clock.at(days=1, minutes=74, seconds=59)
    assert waiting(client) == [(TASK, 1)]
    assert entries(client, "task_returned") == []
    clock.at(days=1, minutes=75)
    assert waiting(client) == []
    [entry] = entries(client, "task_returned")
    assert entry["item"] == {"type": "park", "id": "1"}
    assert entry["duration_seconds"] == 900

    timer(client, "stop")
    timer(client, "start")
    assert waiting(client) == []
    clock.at(days=2)
    assert waiting(client) == []
    assert len(entries(client, "task_returned")) == 1


def lapsed(client: TestClient, minutes: int) -> None:
    response = client.post(
        "/api/activity/lapses", json={"cause": "distracted", "minutes": minutes}
    )
    assert response.status_code == 201, response.text


def test_a_lapses_minutes_do_not_count_towards_a_return(client, clock) -> None:
    parked(client)
    clock.at(days=1)
    timer(client, "start")
    clock.at(days=1, minutes=10)
    lapsed(client, 4)
    assert waiting(client) == [(TASK, 540)]
    clock.at(days=1, minutes=18, seconds=59)
    assert waiting(client) == [(TASK, 1)]
    clock.at(days=1, minutes=19)
    assert waiting(client) == []
    [entry] = entries(client, "task_returned")
    assert entry["duration_seconds"] == 900


def test_a_stop_and_start_on_the_same_day_carries_on_the_countdown(
    client, clock
) -> None:
    parked(client)
    clock.at(days=1)
    timer(client, "start")
    clock.at(days=1, minutes=10)
    timer(client, "stop")
    assert waiting(client) == [(TASK, 300)]
    assert status(client)["counting"] is False
    clock.at(days=1, hours=3)
    timer(client, "start")
    assert waiting(client) == [(TASK, 300)]


def test_tasks_get_their_time_one_after_another_oldest_first(client, clock) -> None:
    parked(client, "First")
    clock.at(minutes=1)
    parked(client, "Second")
    clock.at(days=1)
    timer(client, "start")
    assert waiting(client) == [("First", 900), ("Second", 900)]
    clock.at(days=1, minutes=20)
    assert waiting(client) == [("Second", 600)]
    clock.at(days=1, minutes=30)
    assert waiting(client) == []


def test_time_short_at_the_end_of_the_day_brings_the_task_back(client, clock) -> None:
    parked(client)
    clock.at(days=1)
    timer(client, "start")
    clock.at(days=1, minutes=14)
    timer(client, "stop")
    clock.at(days=2)
    assert waiting(client) == []
    timer(client, "start")
    assert waiting(client) == [(TASK, 900)]


def test_time_earned_while_nothing_looked_still_counts(client, clock) -> None:
    parked(client)
    clock.at(days=1)
    timer(client, "start")
    clock.at(days=1, minutes=20)
    timer(client, "stop")
    clock.at(days=2)
    timer(client, "start")
    assert waiting(client) == []
    [entry] = entries(client, "task_returned")
    assert entry["day"] == "2030-01-04"


def test_time_after_midnight_does_not_count_for_the_day_before(client, clock) -> None:
    parked(client)
    # 23:50 local on the next day.
    clock.at(days=1, hours=14, minutes=50)
    timer(client, "start")
    clock.at(days=1, hours=15, minutes=30)
    timer(client, "stop")
    assert rows(client, "SELECT returned_at FROM park") == [(None,)]
    status(client)
    assert rows(client, "SELECT returned_at FROM park") == [(None,)]


def test_a_run_carried_over_midnight_brings_nothing_back(client, clock) -> None:
    parked(client)
    clock.at(hours=14)
    timer(client, "start")
    clock.at(hours=16)
    assert waiting(client) == []


def test_the_stretch_that_flagged_a_run_does_not_count(client, clock) -> None:
    parked(client)
    clock.at(days=1)
    timer(client, "start")
    clock.at(days=1, hours=5)
    assert waiting(client) == [(TASK, 900)]
    assert status(client)["counting"] is False


def returns(client: TestClient) -> list[str]:
    """The ids of the parks the history says have returned, oldest first."""
    return sorted(e["item"]["id"] for e in entries(client, "task_returned"))


@pytest.mark.parametrize("change", ["dropped", "split"])
def test_a_park_closed_while_the_run_was_flagged_never_returns(
    client, clock, change
) -> None:
    for name in ("First", "Second", "Third"):
        parked(client, name)
    clock.at(days=1)
    timer(client, "start")
    clock.at(days=1, hours=5)
    parked(client, "Second", change=change)  # Nothing counts until it is fixed.
    timer(client, "fix", minutes=40)

    # The closed park still had its turn, so the third has had 10 minutes.
    assert waiting(client) == [("Third", 300)]
    assert returns(client) == ["1"]
    assert rows(client, "SELECT returned_at, returned_day FROM park WHERE id = 2") == [
        (None, None)
    ]


@pytest.mark.parametrize("change", ["dropped", "split"])
def test_a_closed_park_never_returns_after_the_return_time_is_lowered(
    client, clock, settings: Settings, change
) -> None:
    for name in ("First", "Second", "Third"):
        parked(client, name)
    clock.at(days=1)
    timer(client, "start")
    clock.at(days=1, minutes=10)
    parked(client, "Second", change=change)

    app = create_app(settings.model_copy(update={"park_return_minutes": 5}))
    app.dependency_overrides[local_zone] = lambda: AHEAD
    with TestClient(app, base_url=BASE_URL) as restarted:
        assert waiting(restarted) == [("Third", 300)]
        assert returns(restarted) == ["1"]
        clock.at(days=1, minutes=15)
        assert waiting(restarted) == []
        assert returns(restarted) == ["1", "3"]
        assert rows(
            restarted, "SELECT returned_at, returned_day FROM park WHERE id = 2"
        ) == [(None, None)]


def returned_then_fixed(client: TestClient, clock: Clock, minutes: int) -> None:
    """First returns in a run left going, which is then fixed and started again."""
    parked(client, "First")
    parked(client, "Second")
    clock.at(days=1)
    timer(client, "start")
    clock.at(days=1, minutes=16)
    assert waiting(client) == [("Second", 840)]
    clock.at(days=1, hours=5)
    timer(client, "fix", minutes=minutes)
    timer(client, "start")


@pytest.mark.parametrize("kept", [0, 10])
def test_a_fix_that_removes_a_returns_time_does_not_delay_the_next(
    client, clock, kept
) -> None:
    returned_then_fixed(client, clock, kept)

    assert waiting(client) == [("Second", 900)]
    clock.at(days=1, hours=5, minutes=5)
    assert waiting(client) == [("Second", 600)]
    clock.at(days=1, hours=5, minutes=15)
    assert waiting(client) == []
    assert returns(client) == ["1", "2"]


def test_dropping_a_returned_task_after_a_fix_leaves_the_next_counting(
    client, clock
) -> None:
    returned_then_fixed(client, clock, 0)
    clock.at(days=1, hours=5, minutes=10)
    assert waiting(client) == [("Second", 300)]

    parked(client, "First", change="dropped")

    assert waiting(client) == [("Second", 300)]


@pytest.mark.parametrize(
    ("length", "left"),
    [
        # First had 15 minutes, so Second has had 1 of its 20.
        (20, [("Second", 1140)]),
        # First takes one turn of 5, so Second has had its own 5.
        (5, []),
    ],
)
def test_a_return_takes_one_turn_of_what_it_had_after_the_return_time_changes(
    client, clock, settings: Settings, length, left
) -> None:
    parked(client, "First")
    parked(client, "Second")
    clock.at(days=1)
    timer(client, "start")
    clock.at(days=1, minutes=16)
    assert waiting(client) == [("Second", 840)]

    app = create_app(settings.model_copy(update={"park_return_minutes": length}))
    app.dependency_overrides[local_zone] = lambda: AHEAD
    with TestClient(app, base_url=BASE_URL) as restarted:
        assert waiting(restarted) == left


def test_the_same_task_needs_a_change_to_be_parked_again(client, clock) -> None:
    parked(client)
    refused = park(client, f"  {TASK.upper()} ")
    assert refused.status_code == 409
    assert refused.json()["code"] == "park_needs_change"
    assert TASK not in refused.text and TASK.upper() not in refused.text
    assert status(client)["debt_seconds"] == 900
    assert len(entries(client, "task_parked")) == 1

    assert parked(client, TASK.upper(), change="split")["debt_seconds"] == 1800
    assert rows(client, "SELECT change, closed_as FROM park ORDER BY id") == [
        (None, "replaced"),
        ("split", None),
    ]
    # It is one task, so it comes back once.
    clock.at(days=1)
    timer(client, "start")
    assert waiting(client) == [(TASK.upper(), 900)]


def test_a_task_still_needs_a_change_after_it_has_returned(client, clock) -> None:
    parked(client)
    clock.at(days=1)
    timer(client, "start")
    clock.at(days=1, minutes=15)
    assert park(client).status_code == 409
    parked(client, change="next_action")
    assert waiting(client) == []
    assert len(entries(client, "task_returned")) == 1


def test_parking_again_after_the_time_was_earned_keeps_the_return(client, clock):
    parked(client)
    clock.at(days=1)
    timer(client, "start")
    clock.at(days=1, minutes=16)
    parked(client, change="split")  # Nothing has read the status since.
    assert len(entries(client, "task_returned")) == 1


def test_parking_one_that_is_counting_down_gives_the_next_no_head_start(
    client, clock
) -> None:
    parked(client, "First")
    clock.at(minutes=1)
    parked(client, "Second")
    clock.at(days=1)
    timer(client, "start")
    clock.at(days=1, minutes=5)
    parked(client, "First", change="rescheduled")
    assert waiting(client) == [("Second", 900)]


def test_a_dropped_task_does_not_come_back(client, clock) -> None:
    parked(client)
    dropped = park(client, reason="", change="dropped")
    assert dropped.status_code == 200
    assert dropped.json()["debt_seconds"] == 900
    assert dropped.json()["tasks"] == []
    assert rows(client, "SELECT closed_as FROM park") == [("dropped",)]
    assert len(entries(client, "task_dropped")) == 1
    clock.at(days=1)
    timer(client, "start")
    assert waiting(client) == []
    assert park(client).json()["code"] == "park_needs_change"


def test_only_a_parked_task_can_be_dropped(client, clock) -> None:
    refused = park(client, change="dropped")
    assert refused.json()["code"] == "park_unknown_task"
    assert rows(client, "SELECT COUNT(*) FROM park") == [(0,)]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"name": "  ", "reason": "boring"}, "name"),
        ({"name": "x" * 201, "reason": "boring"}, "name"),
        ({"name": "SyntheticMarker", "reason": ""}, "reason"),
        ({"name": "SyntheticMarker", "reason": "two words"}, "reason"),
        ({"name": "SyntheticMarker", "reason": "x" * 41}, "reason"),
        ({"name": "SyntheticMarker", "reason": "a", "change": "no"}, "change"),
    ],
)
def test_a_value_that_is_not_accepted_stores_nothing(client, body, field) -> None:
    response = client.post("/api/parking/parks", json=body)
    assert response.status_code == 422
    assert response.json()["errors"][0]["loc"] == [field]
    assert "SyntheticMarker" not in response.text
    assert rows(client, "SELECT COUNT(*) FROM park") == [(0,)]


def test_a_flow_block_starts_an_idle_timer_and_counts_on_task_time(
    client, clock
) -> None:
    response = flow(client)
    assert response.status_code == 200
    assert response.json()["state"] == "running"
    assert status(client)["flow"] == {
        "block_id": 1,
        "remaining_seconds": 7200,
        "counting": True,
    }
    clock.at(minutes=30)
    timer(client, "pause", kind="needs")
    clock.at(minutes=90)
    assert status(client)["flow"]["remaining_seconds"] == 5400
    assert status(client)["flow"]["counting"] is False
    timer(client, "resume")
    clock.at(minutes=180)
    assert status(client)["flow"]["remaining_seconds"] == 0
    assert client.get("/api/timer").json()["state"] == "running"
    [entry] = entries(client, "flow_block")
    assert entry["duration_seconds"] == 7200


def test_a_lapses_minutes_do_not_count_towards_a_flow_block(client, clock) -> None:
    assert flow(client).status_code == 200
    clock.at(minutes=30)
    lapsed(client, 10)
    assert status(client)["flow"]["remaining_seconds"] == 6000


def test_a_flow_block_counts_from_its_own_start(client, clock) -> None:
    timer(client, "start")
    clock.at(minutes=45)
    assert flow(client).status_code == 200
    clock.at(minutes=55)
    assert status(client)["flow"]["remaining_seconds"] == 6600


def test_a_flow_block_leaves_a_paused_timer_paused(client, clock) -> None:
    timer(client, "start")
    timer(client, "pause", kind="needs")
    assert flow(client).json()["state"] == "paused"


def test_stopping_the_timer_ends_the_flow_block(client, clock) -> None:
    flow(client)
    timer(client, "stop")
    assert status(client)["flow"] is None
    timer(client, "start")
    assert status(client)["flow"] is None


def test_a_second_flow_block_waits_for_the_next_day(client, clock) -> None:
    flow(client)
    timer(client, "stop")
    refused = flow(client)
    assert refused.status_code == 409
    assert refused.json()["code"] == "flow_limit_reached"
    assert status(client)["flow_refusal"] == "flow_limit_reached"
    # A refused block doesn't start the timer either.
    assert client.get("/api/timer").json()["state"] == "idle"
    assert len(entries(client, "flow_block")) == 1
    # Just before and just after local midnight.
    clock.at(hours=14, minutes=59)
    assert flow(client).status_code == 409
    clock.at(hours=15)
    assert status(client)["flow_refusal"] is None
    assert flow(client).status_code == 200


def test_a_flagged_run_refuses_a_flow_block(client, clock) -> None:
    timer(client, "start")
    clock.at(hours=5)
    assert flow(client).json()["code"] == "timer_needs_fix"


@pytest.fixture
def changed(settings: Settings) -> Iterator[TestClient]:
    other = settings.model_copy(
        update={
            "park_price_minutes": 20,
            "park_return_minutes": 5,
            "flow_block_minutes": 30,
            "flow_blocks_per_day": 2,
        }
    )
    app = create_app(other)
    app.dependency_overrides[local_zone] = lambda: AHEAD
    with TestClient(app, base_url=BASE_URL) as client:
        yield client


def test_the_settings_change_every_number(changed, clock) -> None:
    assert parked(changed)["debt_seconds"] == 1200
    clock.at(days=1)
    assert flow(changed).status_code == 200
    assert waiting(changed) == [(TASK, 300)]
    assert status(changed)["flow"]["remaining_seconds"] == 1800
    refused = flow(changed)
    assert refused.json()["code"] == "flow_already_running"
    timer(changed, "stop")
    assert flow(changed).status_code == 200
    timer(changed, "stop")
    assert flow(changed).json()["code"] == "flow_limit_reached"


def test_the_settings_are_read_from_the_environment(monkeypatch) -> None:
    monkeypatch.setenv("MILES_PARK_PRICE_MINUTES", "25")
    monkeypatch.setenv("MILES_FLOW_BLOCKS_PER_DAY", "3")
    assert Settings().park_price_minutes == 25
    assert Settings().flow_blocks_per_day == 3
