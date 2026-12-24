"""Tests for the productive hours, through ``GET /api/hours`` (synthetic data only)."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlmodel import Session

from miles.api.activity import local_zone
from miles.db import base
from miles.db.timer import DayOff, WorkPause, WorkRun
from miles.timer.localday import midnight

AUCKLAND = ZoneInfo("Pacific/Auckland")
LONDON = ZoneInfo("Europe/London")
ZONES = [AUCKLAND, LONDON]
HOUR = 3600
# A Wednesday in a week with no change of the clock in either zone.
MONDAY = date(2030, 1, 14)
TUESDAY = date(2030, 1, 15)
WEDNESDAY = date(2030, 1, 16)


class World:
    """One zone, a clock, and rows written at local times."""

    def __init__(
        self,
        app: FastAPI,
        client: TestClient,
        monkeypatch: pytest.MonkeyPatch,
        zone: tzinfo,
    ) -> None:
        self.client = client
        self.engine: Engine = app.state.engine
        self.zone = zone
        self.now = self.at(WEDNESDAY, 18)
        app.dependency_overrides[local_zone] = lambda: self.zone
        monkeypatch.setattr(base, "utc_now", lambda: self.now)

    def at(self, day: date, hour: int, minute: int = 0, second: int = 0) -> datetime:
        local = datetime(
            day.year, day.month, day.day, hour, minute, second, tzinfo=self.zone
        )
        return local.astimezone(UTC)

    def run(
        self,
        start: datetime,
        end: datetime | None,
        *pauses: tuple[str, datetime, datetime | None],
    ) -> None:
        with Session(self.engine) as session:
            run = WorkRun(started_at=start, ended_at=end, end_kind=end and "stopped")
            session.add(run)
            session.flush()
            assert run.id is not None
            for kind, began, ended in pauses:
                session.add(
                    WorkPause(
                        run_id=run.id, kind=kind, started_at=began, ended_at=ended
                    )
                )
            session.commit()

    def day_off(self, *days: date) -> None:
        with Session(self.engine) as session:
            session.add_all([DayOff(day=day) for day in days])
            session.commit()

    def hours(self) -> dict[str, Any]:
        response = self.client.get("/api/hours")
        assert response.status_code == 200
        return response.json()


@pytest.fixture(params=ZONES, ids=str)
def world(
    request: pytest.FixtureRequest,
    app: FastAPI,
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[World]:
    yield World(app, client, monkeypatch, request.param)


def test_nothing_stored(world: World) -> None:
    assert world.hours() == {
        "day": "2030-01-16",
        "week_start": "2030-01-14",
        "today_seconds": 0,
        "week_seconds": 0,
        "working_days": 2,
        "average_seconds": 0,
        "off_task_today_seconds": 0,
        "flagged": False,
    }


def test_a_day_of_three_runs_and_two_pauses(world: World) -> None:
    day, at = WEDNESDAY, world.at
    world.run(
        at(day, 9),
        at(day, 11),
        ("needs", at(day, 9, 30), at(day, 9, 40)),
    )
    world.run(
        at(day, 12),
        at(day, 13),
        ("off_task", at(day, 12, 15), at(day, 12, 35)),
    )
    world.run(at(day, 14), at(day, 14, 45))

    answer = world.hours()

    # 110, 40 and 45 minutes.
    assert answer["today_seconds"] == 195 * 60
    assert answer["week_seconds"] == 195 * 60
    assert answer["average_seconds"] == 0
    assert answer["off_task_today_seconds"] == 20 * 60
    assert answer["flagged"] is False


def test_a_run_and_a_pause_across_midnight(world: World) -> None:
    at = world.at
    world.run(
        at(TUESDAY, 22),
        at(WEDNESDAY, 2),
        ("off_task", at(TUESDAY, 23, 30), at(WEDNESDAY, 0, 45)),
    )

    answer = world.hours()

    assert answer["today_seconds"] == 75 * 60
    assert answer["week_seconds"] == (90 + 75) * 60
    assert answer["off_task_today_seconds"] == 45 * 60
    # Only the part before midnight, over Monday and Tuesday.
    assert (answer["working_days"], answer["average_seconds"]) == (2, 45 * 60)


def test_a_run_across_sunday_night(world: World) -> None:
    sunday = MONDAY - timedelta(days=1)
    world.run(world.at(sunday, 23), world.at(MONDAY, 1))

    assert world.hours()["week_seconds"] == HOUR

    world.now = world.at(sunday, 23, 59)
    before = world.hours()
    assert (before["day"], before["week_start"]) == ("2030-01-13", "2030-01-07")
    # Its Monday part is in the week after.
    assert before["week_seconds"] == before["today_seconds"] == HOUR


def test_a_run_before_the_week_adds_nothing(world: World) -> None:
    sunday = MONDAY - timedelta(days=1)
    world.run(world.at(sunday, 22), world.at(MONDAY, 0))

    assert world.hours()["week_seconds"] == 0


def test_an_open_run_counts_up_to_now(world: World) -> None:
    at = world.at
    world.run(
        at(WEDNESDAY, 16),
        None,
        ("needs", at(WEDNESDAY, 17), at(WEDNESDAY, 17, 10)),
    )

    answer = world.hours()

    assert answer["today_seconds"] == 110 * 60
    assert answer["week_seconds"] == 110 * 60
    assert answer["flagged"] is False


def test_an_open_off_task_pause_counts_up_to_now(world: World) -> None:
    at = world.at
    world.run(
        at(WEDNESDAY, 16),
        None,
        ("off_task", at(WEDNESDAY, 17, 30), None),
    )

    answer = world.hours()

    assert answer["today_seconds"] == 90 * 60
    assert answer["off_task_today_seconds"] == 30 * 60


def test_an_open_needs_pause_is_not_off_task(world: World) -> None:
    world.run(
        world.at(WEDNESDAY, 17),
        None,
        ("needs", world.at(WEDNESDAY, 17, 30), None),
    )

    answer = world.hours()

    assert answer["today_seconds"] == 30 * 60
    assert answer["off_task_today_seconds"] == 0


@pytest.mark.parametrize("paused", [False, True], ids=["running", "paused"])
def test_a_flagged_run_adds_nothing(world: World, paused: bool) -> None:
    at = world.at
    world.run(at(MONDAY, 9), at(MONDAY, 10))
    stretch = at(WEDNESDAY, 13)
    pause = ("off_task", stretch, None if paused else at(WEDNESDAY, 13, 30))
    world.run(at(WEDNESDAY, 12), None, pause)

    answer = world.hours()

    assert answer["flagged"] is True
    assert answer["today_seconds"] == 0
    assert answer["week_seconds"] == HOUR
    assert answer["off_task_today_seconds"] == 0


def test_a_stretch_of_exactly_the_cap_is_not_flagged(world: World) -> None:
    world.run(world.at(WEDNESDAY, 14), None)

    answer = world.hours()

    assert (answer["flagged"], answer["today_seconds"]) == (False, 4 * HOUR)

    world.now += timedelta(microseconds=1)
    assert world.hours()["flagged"] is True


def test_a_flagged_run_from_an_earlier_week_is_still_reported(world: World) -> None:
    world.run(world.at(MONDAY - timedelta(days=5), 9), None)

    answer = world.hours()

    assert (answer["flagged"], answer["week_seconds"]) == (True, 0)


def test_days_off_leave_the_average_but_not_the_totals(world: World) -> None:
    at = world.at
    world.run(at(MONDAY, 9), at(MONDAY, 11))
    world.run(at(TUESDAY, 9), at(TUESDAY, 10))
    # The days outside the week so far change nothing.
    world.day_off(TUESDAY, MONDAY - timedelta(days=1), WEDNESDAY + timedelta(days=1))

    answer = world.hours()

    assert answer["working_days"] == 1
    assert answer["week_seconds"] == 3 * HOUR
    assert answer["average_seconds"] == 2 * HOUR


def test_today_is_in_the_totals_but_not_the_average(world: World) -> None:
    world.run(world.at(MONDAY, 9), world.at(MONDAY, 11))
    world.run(world.at(WEDNESDAY, 9), world.at(WEDNESDAY, 14))

    answer = world.hours()

    assert (answer["today_seconds"], answer["week_seconds"]) == (5 * HOUR, 7 * HOUR)
    # Tuesday had no runs and still counts.
    assert (answer["working_days"], answer["average_seconds"]) == (2, HOUR)


def test_a_monday_has_no_average(world: World) -> None:
    sunday = MONDAY - timedelta(days=1)
    world.run(world.at(sunday, 9), world.at(sunday, 10))
    world.run(world.at(MONDAY, 9), world.at(MONDAY, 10))
    world.now = world.at(MONDAY, 18)

    answer = world.hours()

    assert (answer["working_days"], answer["average_seconds"]) == (0, None)
    assert (answer["today_seconds"], answer["week_seconds"]) == (HOUR, HOUR)


def test_today_as_a_day_off_changes_nothing(world: World) -> None:
    world.run(world.at(MONDAY, 9), world.at(MONDAY, 11))
    world.run(world.at(WEDNESDAY, 9), world.at(WEDNESDAY, 10))
    before = world.hours()
    world.day_off(WEDNESDAY)

    assert world.hours() == before
    assert (before["working_days"], before["average_seconds"]) == (2, HOUR)


def test_every_finished_day_off_gives_no_average(world: World) -> None:
    world.run(world.at(MONDAY, 9), world.at(MONDAY, 10))
    world.run(world.at(WEDNESDAY, 9), world.at(WEDNESDAY, 10))
    world.day_off(MONDAY, TUESDAY)

    answer = world.hours()

    assert (answer["working_days"], answer["average_seconds"]) == (0, None)
    assert (answer["today_seconds"], answer["week_seconds"]) == (HOUR, 2 * HOUR)


def test_lengths_are_rounded_down_only_at_the_end(world: World) -> None:
    for day in (TUESDAY, WEDNESDAY):
        for minute in (0, 1):
            start = world.at(day, 9, minute)
            world.run(start, start + timedelta(seconds=1.5))

    answer = world.hours()

    assert answer["today_seconds"] == 3
    assert answer["week_seconds"] == 6
    # 3 seconds over Monday and Tuesday.
    assert answer["average_seconds"] == 1


def test_overlapping_runs_count_once(world: World) -> None:
    """The clock was set back an hour between two runs."""
    at = world.at
    world.run(
        at(WEDNESDAY, 9),
        at(WEDNESDAY, 11),
        ("off_task", at(WEDNESDAY, 10), at(WEDNESDAY, 10, 30)),
    )
    world.run(
        at(WEDNESDAY, 10),
        at(WEDNESDAY, 12),
        ("off_task", at(WEDNESDAY, 10, 15), at(WEDNESDAY, 10, 45)),
    )
    # Wholly inside the first run.
    world.run(at(WEDNESDAY, 9, 15), at(WEDNESDAY, 9, 45))

    answer = world.hours()

    # 09:00 to 10:15, then 10:30 to 12:00.
    assert answer["today_seconds"] == 165 * 60
    assert answer["off_task_today_seconds"] == 45 * 60


def test_a_clock_set_back_keeps_the_earlier_stretches(world: World) -> None:
    at = world.at
    world.run(
        at(WEDNESDAY, 16),
        None,
        ("needs", at(WEDNESDAY, 17), at(WEDNESDAY, 17, 10)),
    )
    world.now = at(WEDNESDAY, 16, 30)

    assert world.hours()["today_seconds"] == HOUR


@pytest.mark.parametrize(
    ("zone", "day", "length"),
    [
        (AUCKLAND, date(2030, 9, 29), 23),
        (AUCKLAND, date(2030, 4, 7), 25),
        (LONDON, date(2030, 3, 31), 23),
        (LONDON, date(2030, 10, 27), 25),
    ],
    ids=str,
)
def test_both_clock_changes(
    app: FastAPI,
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    zone: ZoneInfo,
    day: date,
    length: int,
) -> None:
    world = World(app, client, monkeypatch, zone)
    after = day + timedelta(days=1)
    assert midnight(after, zone) - midnight(day, zone) == timedelta(hours=length)
    world.run(world.at(day, 0), world.at(after, 0))
    world.now = world.at(day, 23, 30)

    answer = world.hours()

    assert answer["day"] == day.isoformat()
    # The whole day is stored; the split keeps all of it in this one day.
    assert answer["today_seconds"] == length * HOUR
    assert answer["week_seconds"] == length * HOUR

    world.now = world.at(after, 12)
    # ``day`` is a Sunday, so none of it is in the week after.
    assert world.hours()["week_seconds"] == 0


def test_today_is_the_zone_s_day(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = World(app, client, monkeypatch, AUCKLAND)
    world.now = datetime(2030, 1, 15, 12, 0, tzinfo=UTC)
    assert world.hours()["day"] == "2030-01-16"
    world.zone = LONDON
    assert world.hours()["day"] == "2030-01-15"


def test_no_zone_means_the_computer_s() -> None:
    expected = datetime(2030, 1, 16).astimezone(UTC)
    assert midnight(WEDNESDAY, None) == expected
