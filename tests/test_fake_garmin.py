"""Tests for the fake Garmin provider (invented data)."""

import threading
from datetime import UTC, date, datetime

import pytest

from fake_garmin import FakeGarminProvider
from miles.garmin.model import (
    GarminError,
    GarminProvider,
    PulledRun,
    PulledRuns,
    pull_window,
)

WINDOW = pull_window(date(2031, 4, 15))
RUN = PulledRun(
    activity_id=1,
    started_local="2031-04-14T07:00:00",
    started_at=datetime(2031, 4, 13, 19, tzinfo=UTC),
)
EMPTY = PulledRuns(runs=(), complete=True, skipped=0)


def test_the_fake_follows_the_contract() -> None:
    assert isinstance(FakeGarminProvider(), GarminProvider)


def test_pull_gives_the_queue_in_order_and_records_windows() -> None:
    first = PulledRuns(runs=(RUN,), complete=False, skipped=2)
    error = GarminError("unreachable", "TimeoutError", 30)
    fake = FakeGarminProvider([first])
    fake.queue(error)
    assert fake.pull(WINDOW) == first
    with pytest.raises(GarminError) as caught:
        fake.pull(WINDOW)
    assert caught.value is error
    assert fake.pull(WINDOW) == EMPTY
    assert fake.windows == [WINDOW, WINDOW, WINDOW]


def test_look_up_answers_from_the_table() -> None:
    error = GarminError("rejected", "ValueError")
    fake = FakeGarminProvider(look_ups={1: "gone", 2: "not_a_run", 3: error})
    assert [fake.look_up(1), fake.look_up(2), fake.look_up(9)] == [
        "gone",
        "not_a_run",
        "run",
    ]
    with pytest.raises(GarminError):
        fake.look_up(3)
    assert fake.looked_up == [1, 2, 9, 3]


def test_key_expiry_hint_is_what_was_set() -> None:
    fake = FakeGarminProvider()
    assert fake.key_expiry_hint() is None
    fake.expiry_hint = datetime(2031, 4, 16, tzinfo=UTC)
    assert fake.key_expiry_hint() == fake.expiry_hint


def test_a_held_pull_waits_for_release() -> None:
    fake = FakeGarminProvider()
    fake.hold()
    answers: list[PulledRuns] = []
    thread = threading.Thread(target=lambda: answers.append(fake.pull(WINDOW)))
    thread.start()
    assert fake.entered.wait(5)
    thread.join(0.2)
    assert thread.is_alive() and answers == []
    fake.release()
    thread.join(5)
    assert answers == [EMPTY]
