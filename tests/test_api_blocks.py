"""Tests for the blocks added or corrected by hand, through ``/api/hours``.

Synthetic data only.
"""

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

from miles.db.timer import WorkPause, WorkRun
from miles.timer import manual
from test_timer_totals import MONDAY, TUESDAY, WEDNESDAY, World

ZONE = ZoneInfo("Pacific/Auckland")


@pytest.fixture
def world(app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> World:
    return World(app, client, monkeypatch, ZONE)


def add(world: World, minutes: int, **body: Any) -> int:
    response = world.client.post("/api/hours/blocks", json={"minutes": minutes, **body})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def change(world: World, block_id: int, **body: Any) -> None:
    response = world.client.post(f"/api/hours/blocks/{block_id}", json=body)
    assert response.status_code == 200, response.text


def at(day: date, time: str) -> dict[str, str]:
    return {"day": day.isoformat(), "time": time}


def blocks(world: World) -> list[dict[str, Any]]:
    response = world.client.get("/api/hours/blocks")
    assert response.status_code == 200
    return response.json()["blocks"]


def history(world: World) -> list[dict[str, Any]]:
    response = world.client.get("/api/activity", params={"kind": "work_run"})
    return response.json()["entries"]


def totals(world: World) -> tuple[int, int, int]:
    """Today's and the week's on-task minutes, and today's off-task minutes."""
    found = world.hours()
    keys = ("today_seconds", "week_seconds", "off_task_today_seconds")
    return tuple(found[key] // 60 for key in keys)


def stored(world: World) -> list[Any]:
    with Session(world.engine) as session:
        return [
            [row.model_dump() for row in session.exec(select(table).order_by(table.id))]
            for table in (WorkRun, WorkPause)
        ] + [history(world)]


def off_pauses(world: World) -> list[tuple[datetime, datetime]]:
    with Session(world.engine) as session:
        rows = session.exec(
            select(WorkPause)
            .where(WorkPause.kind == "off_task")
            .order_by(col(WorkPause.started_at))
        )
        return [(row.started_at, row.ended_at) for row in rows]


def lapse(world: World, time: str, minutes: int) -> None:
    body = {"cause": "tired", "time": time, "minutes": minutes}
    assert world.client.post("/api/activity/lapses", json=body).status_code == 201


def refused(world: World, url: str, body: dict[str, Any], words: str) -> None:
    before = stored(world)
    response = world.client.post(url, json=body)
    assert response.status_code == 422, response.text
    [error] = response.json()["errors"]
    assert error["type"] == "invalid_block"
    assert words in error["msg"]
    assert stored(world) == before


# Adding. The clock is Wednesday 18:00.


def test_minutes_alone_end_now_and_raise_today_and_the_week(world: World) -> None:
    run_id = add(world, 90)

    assert totals(world) == (90, 90, 0)
    [block] = blocks(world)
    assert block == {
        "id": run_id,
        "start_day": "2030-01-16",
        "start_time": "16:30",
        "end_day": "2030-01-16",
        "end_time": "18:00",
        "on_task_seconds": 5400,
        "off_task_seconds": 0,
        "by_hand": True,
    }
    [entry] = history(world)
    assert entry["item"] == {"type": "work_run", "id": str(run_id)}
    assert entry["duration_seconds"] == 5400
    assert entry["day"] == "2030-01-16"
    assert datetime.fromisoformat(entry["occurred_at"]) == world.at(WEDNESDAY, 16, 30)


def test_off_task_minutes_come_off_at_the_end_of_the_block(world: World) -> None:
    add(world, 90, off_task_minutes=20)

    assert totals(world) == (70, 70, 20)
    assert off_pauses(world) == [(world.at(WEDNESDAY, 17, 40), world.now)]
    assert history(world)[0]["duration_seconds"] == 70 * 60


def test_a_block_can_be_all_off_task_but_not_more(world: World) -> None:
    refused(
        world,
        "/api/hours/blocks",
        {"minutes": 30, "off_task_minutes": 31},
        "off-task time is longer",
    )
    add(world, 30, off_task_minutes=30)
    assert totals(world) == (0, 0, 30)


def test_a_logged_lapse_is_not_counted_twice(world: World) -> None:
    lapse(world, "17:00", 20)
    add(world, 90, off_task_minutes=20)

    assert totals(world) == (70, 70, 20)
    assert off_pauses(world) == []


def test_only_what_the_lapses_lack_is_added_as_a_pause(world: World) -> None:
    lapse(world, "17:50", 10)
    add(world, 90, off_task_minutes=25)

    assert totals(world) == (65, 65, 25)
    assert off_pauses(world) == [
        (world.at(WEDNESDAY, 17, 35), world.at(WEDNESDAY, 17, 50))
    ]


def test_lapses_longer_than_the_typed_number_still_count(world: World) -> None:
    lapse(world, "17:00", 20)
    add(world, 90, off_task_minutes=5)
    assert totals(world) == (70, 70, 20)


def test_an_earlier_block_can_cross_midnight(world: World) -> None:
    add(world, 90, day=WEDNESDAY.isoformat(), time="00:30")

    assert totals(world) == (30, 90, 0)
    [block] = blocks(world)
    assert (block["start_day"], block["start_time"]) == ("2030-01-15", "23:00")
    assert history(world)[0]["day"] == TUESDAY.isoformat()
    # Yesterday is a finished working day, so the average holds its part.
    assert world.hours()["average_seconds"] == 30 * 60


def test_an_end_alone_is_today(world: World) -> None:
    add(world, 60, time="09:00")
    assert blocks(world)[0]["end_day"] == WEDNESDAY.isoformat()
    assert blocks(world)[0]["end_time"] == "09:00"


def test_blocks_that_only_touch_are_allowed(world: World) -> None:
    add(world, 60, time="10:00")
    add(world, 60, time="11:00")
    add(world, 60, time="09:00")
    assert totals(world) == (180, 180, 0)


@pytest.mark.parametrize(
    ("body", "words"),
    [
        ({"minutes": 60, "time": "18:01"}, "end in the future"),
        ({"minutes": 60, "day": "2030-01-17", "time": "09:00"}, "end in the future"),
        ({"minutes": 60, "day": "9999-12-31", "time": "23:59"}, "end in the future"),
        ({"minutes": 60, "day": "0001-01-01", "time": "00:00"}, "too far back"),
        ({"minutes": 60, "day": "2030-01-15"}, "Give the time"),
        ({"minutes": 0}, "from 1 to 1440"),
        ({"minutes": 1441}, "from 1 to 1440"),
        ({"minutes": 10**30}, "from 1 to 1440"),
        ({"minutes": 60, "off_task_minutes": -1}, "below 0"),
        ({"minutes": 60, "off_task_minutes": 10**30}, "off-task time is longer"),
        # 10:00 to 11:00 is taken.
        ({"minutes": 60, "time": "10:30"}, "overlaps another block"),
        ({"minutes": 60, "time": "11:59"}, "overlaps another block"),
        ({"minutes": 600, "time": "14:00"}, "overlaps another block"),
    ],
)
def test_a_refused_block_changes_nothing(
    world: World, body: dict[str, Any], words: str
) -> None:
    add(world, 60, time="11:00")
    refused(world, "/api/hours/blocks", body, words)


@pytest.mark.parametrize("paused", [False, True])
@pytest.mark.parametrize("hours_ago", [1, 6])
def test_the_open_block_counts_as_taken(
    world: World, paused: bool, hours_ago: int
) -> None:
    start = world.now - timedelta(hours=hours_ago)
    world.run(start, None, *([("needs", start, None)] if paused else []))
    refused(world, "/api/hours/blocks", {"minutes": 5}, "the timer has open")
    # A block that ends where it starts is fine.
    ended = start.astimezone(ZONE)
    add(world, 30, time=f"{ended:%H:%M}")


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"minutes": "90"},
        {"minutes": 90.0},
        {"minutes": True},
        {"minutes": 90, "off_task_minutes": None},
        {"minutes": 90, "time": "9:00"},
        {"minutes": 90, "time": "24:00"},
        {"minutes": 90, "day": "2030-1-1"},
        {"minutes": 90, "offtask": 20},
    ],
)
def test_a_malformed_block_is_refused(world: World, body: dict[str, Any]) -> None:
    assert world.client.post("/api/hours/blocks", json=body).status_code == 422
    assert stored(world) == [[], [], []]


# Correcting.


def timed(world: World, *pauses: tuple[str, datetime, datetime]) -> int:
    """A timed block from 09:00 to 11:00 today, with its entry."""
    world.run(world.at(WEDNESDAY, 9), world.at(WEDNESDAY, 11), *pauses)
    return blocks(world)[0]["id"]


def test_a_new_end_updates_the_totals_and_the_history(world: World) -> None:
    run_id = add(world, 90, time="11:00")
    [first] = history(world)

    change(world, run_id, end=at(WEDNESDAY, "10:30"))

    assert totals(world) == (60, 60, 0)
    [entry] = history(world)
    assert entry["id"] == first["id"]
    assert entry["duration_seconds"] == 3600


def test_a_new_start_moves_the_entry_s_day(world: World) -> None:
    run_id = add(world, 30, time="00:30")

    change(world, run_id, start=at(TUESDAY, "23:30"))

    assert totals(world) == (30, 60, 0)
    [entry] = history(world)
    assert entry["day"] == TUESDAY.isoformat()
    assert entry["duration_seconds"] == 3600


def test_a_timed_block_gets_an_entry_and_the_mark(world: World) -> None:
    run_id = timed(world)
    assert blocks(world)[0]["by_hand"] is False
    assert history(world) == []

    change(world, run_id, off_task_minutes=15)

    assert totals(world) == (105, 105, 15)
    assert blocks(world)[0]["by_hand"] is True
    assert history(world)[0]["duration_seconds"] == 105 * 60
    assert off_pauses(world) == [(world.at(WEDNESDAY, 10, 45), world.at(WEDNESDAY, 11))]


def test_more_off_task_keeps_the_timed_pause(world: World) -> None:
    at_ = world.at
    run_id = timed(
        world,
        ("off_task", at_(WEDNESDAY, 9, 30), at_(WEDNESDAY, 9, 40)),
        ("needs", at_(WEDNESDAY, 10, 50), at_(WEDNESDAY, 11)),
    )

    change(world, run_id, off_task_minutes=25)

    assert totals(world) == (85, 85, 25)
    # The added part goes as late as the need pause allows.
    assert off_pauses(world) == [
        (at_(WEDNESDAY, 9, 30), at_(WEDNESDAY, 9, 40)),
        (at_(WEDNESDAY, 10, 35), at_(WEDNESDAY, 10, 50)),
    ]


def test_less_off_task_takes_from_the_latest_pause(world: World) -> None:
    at_ = world.at
    run_id = timed(
        world,
        ("off_task", at_(WEDNESDAY, 9, 30), at_(WEDNESDAY, 9, 40)),
        ("off_task", at_(WEDNESDAY, 10), at_(WEDNESDAY, 10, 20)),
    )

    change(world, run_id, off_task_minutes=15)
    assert totals(world) == (105, 105, 15)
    assert off_pauses(world)[1] == (at_(WEDNESDAY, 10), at_(WEDNESDAY, 10, 5))

    change(world, run_id, off_task_minutes=0)
    assert totals(world) == (120, 120, 0)
    assert off_pauses(world) == []


def test_a_lapse_in_the_block_is_part_of_the_number(world: World) -> None:
    run_id = timed(world)
    lapse(world, "09:30", 20)
    assert blocks(world)[0]["off_task_seconds"] == 20 * 60

    change(world, run_id, off_task_minutes=30)
    assert totals(world) == (90, 90, 30)

    url = f"/api/hours/blocks/{run_id}"
    refused(world, url, {"off_task_minutes": 19}, "Lapses logged in this block")
    change(world, run_id, off_task_minutes=20)
    assert totals(world) == (100, 100, 20)
    assert off_pauses(world) == []


def test_a_lapse_s_odd_seconds_don_t_refuse_the_shown_number(world: World) -> None:
    run_id = timed(world)
    # Starts 30 seconds before the block, so 19 and a half minutes lie inside.
    world.now = world.at(WEDNESDAY, 9, 19, 30)
    assert (
        world.client.post(
            "/api/activity/lapses", json={"cause": "tired", "minutes": 20}
        ).status_code
        == 201
    )
    world.now = world.at(WEDNESDAY, 18)
    assert blocks(world)[0]["off_task_seconds"] == 19 * 60 + 30

    change(world, run_id, off_task_minutes=19)
    assert blocks(world)[0]["off_task_seconds"] == 19 * 60 + 30


def test_moving_a_block_keeps_its_own_off_task_time(world: World) -> None:
    run_id = add(world, 90, off_task_minutes=20, time="12:00")

    change(world, run_id, start=at(WEDNESDAY, "09:00"), end=at(WEDNESDAY, "10:30"))

    assert totals(world) == (70, 70, 20)
    assert off_pauses(world) == [
        (world.at(WEDNESDAY, 10, 10), world.at(WEDNESDAY, 10, 30))
    ]


def test_a_block_moved_off_a_lapse_does_not_take_it_along(world: World) -> None:
    lapse(world, "11:00", 20)
    run_id = add(world, 60, time="12:00")

    change(world, run_id, start=at(WEDNESDAY, "13:00"), end=at(WEDNESDAY, "14:00"))

    # The lapse stays off task where it was, and the block is all on task.
    assert totals(world) == (60, 60, 20)


def test_an_unchanged_time_keeps_its_seconds(world: World) -> None:
    world.run(world.at(WEDNESDAY, 9, 0, 40), world.at(WEDNESDAY, 11, 0, 20))
    run_id = blocks(world)[0]["id"]

    change(world, run_id, end=at(WEDNESDAY, "10:00"))

    assert world.hours()["today_seconds"] == 59 * 60 + 20


def test_a_typed_number_is_exact(world: World) -> None:
    run_id = timed(
        world, ("off_task", world.at(WEDNESDAY, 9), world.at(WEDNESDAY, 9, 10, 30))
    )

    change(world, run_id, off_task_minutes=10)

    assert off_pauses(world) == [(world.at(WEDNESDAY, 9), world.at(WEDNESDAY, 9, 10))]


def test_a_change_of_nothing_writes_nothing(world: World) -> None:
    run_id = timed(
        world, ("off_task", world.at(WEDNESDAY, 9), world.at(WEDNESDAY, 9, 10))
    )
    before = stored(world)

    change(world, run_id)
    change(world, run_id, off_task_minutes=10, end=at(WEDNESDAY, "11:00"))

    assert stored(world) == before
    assert blocks(world)[0]["by_hand"] is False


@pytest.mark.parametrize(
    ("body", "words"),
    [
        ({"end": at(WEDNESDAY, "18:01")}, "end in the future"),
        ({"end": at(WEDNESDAY, "13:01")}, "overlaps another block"),
        ({"start": at(WEDNESDAY, "07:00")}, "overlaps another block"),
        ({"end": at(WEDNESDAY, "09:00")}, "from 1 to 1440"),
        ({"start": at(MONDAY, "09:00")}, "from 1 to 1440"),
        ({"off_task_minutes": 121}, "off-task time is longer"),
        # 110 minutes fit the block, but not beside its need pause.
        ({"off_task_minutes": 111}, "off-task time is longer"),
        # The untouched off-task time no longer fits.
        ({"end": at(WEDNESDAY, "09:05")}, "off-task time is longer"),
    ],
)
def test_a_refused_correction_changes_nothing(
    world: World, body: dict[str, Any], words: str
) -> None:
    at_ = world.at
    run_id = timed(
        world,
        ("off_task", at_(WEDNESDAY, 9, 10), at_(WEDNESDAY, 9, 20)),
        ("needs", at_(WEDNESDAY, 10), at_(WEDNESDAY, 10, 10)),
    )
    world.run(at_(WEDNESDAY, 13), at_(WEDNESDAY, 14))
    world.run(at_(WEDNESDAY, 6), at_(WEDNESDAY, 8))
    refused(world, f"/api/hours/blocks/{run_id}", body, words)


def test_a_correction_can_t_reach_into_the_open_block(world: World) -> None:
    run_id = timed(world)
    world.run(world.at(WEDNESDAY, 17), None)
    url = f"/api/hours/blocks/{run_id}"
    refused(world, url, {"end": at(WEDNESDAY, "17:30")}, "the timer has open")


def test_only_a_finished_block_can_be_corrected(world: World) -> None:
    world.run(world.at(WEDNESDAY, 17), None)
    for block_id in (1, 99):
        response = world.client.post(
            f"/api/hours/blocks/{block_id}", json={"off_task_minutes": 0}
        )
        assert response.status_code == 404
    assert blocks(world) == []


def test_the_recent_blocks_are_the_last_to_end(world: World) -> None:
    for hour in range(manual.RECENT + 1):
        world.run(
            world.at(MONDAY, 0) + timedelta(hours=hour),
            world.at(MONDAY, 0) + timedelta(hours=hour, minutes=30),
        )

    found = blocks(world)

    assert len(found) == manual.RECENT
    assert [block["id"] for block in found] == list(range(manual.RECENT + 1, 1, -1))
