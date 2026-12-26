"""Tests for the tasks clock. No test depends on the real date or zone."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from conftest import FIXED_TODAY
from miles.db import base
from miles.tasks.clock import Clock, FixedClock

DAY_BEFORE = date(2031, 6, 2)
DAY = date(2031, 6, 3)
SECOND = timedelta(seconds=1)
NAIVE = datetime(2031, 6, 3, 9, 30)


def _set_utc_now(monkeypatch: pytest.MonkeyPatch, instant: datetime) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: instant)


@pytest.mark.parametrize(
    ("hours", "utc_date"), [(13, DAY_BEFORE), (-5, DAY)], ids=["+13", "-5"]
)
def test_today_changes_at_local_midnight_not_utc_midnight(
    monkeypatch: pytest.MonkeyPatch, hours: int, utc_date: date
) -> None:
    zone = timezone(timedelta(hours=hours))
    midnight = datetime(2031, 6, 3, tzinfo=zone).astimezone(UTC)
    before, after = midnight - SECOND, midnight + SECOND
    assert before.date() == after.date() == utc_date

    clock = Clock(zone)
    _set_utc_now(monkeypatch, before)
    assert clock.today() == DAY_BEFORE
    _set_utc_now(monkeypatch, after)
    assert clock.today() == DAY


def test_the_default_zone_is_the_computers(monkeypatch: pytest.MonkeyPatch) -> None:
    midnight = datetime(2031, 6, 3).astimezone().astimezone(UTC)
    clock = Clock()
    _set_utc_now(monkeypatch, midnight - SECOND)
    assert clock.today() == DAY_BEFORE
    _set_utc_now(monkeypatch, midnight + SECOND)
    assert clock.today() == DAY


@pytest.mark.parametrize("zone", [UTC, timezone(timedelta(hours=10))])
def test_now_is_the_patched_instant_in_utc(
    monkeypatch: pytest.MonkeyPatch, zone: timezone
) -> None:
    instant = datetime(2031, 6, 3, 9, 30, tzinfo=zone)
    _set_utc_now(monkeypatch, instant)
    now = Clock().now()
    assert now == instant
    assert now.utcoffset() == timedelta(0)


def test_a_naive_system_time_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_utc_now(monkeypatch, NAIVE)
    with pytest.raises(ValueError, match="naive datetime"):
        Clock().now()
    with pytest.raises(ValueError, match="naive datetime"):
        Clock().today()


def test_the_fixture_is_fixed_at_noon_utc_and_is_a_clock(
    fixed_clock: FixedClock,
) -> None:
    assert isinstance(fixed_clock, Clock)
    assert fixed_clock.today() == FIXED_TODAY
    assert fixed_clock.now() == datetime(2031, 6, 3, 12, tzinfo=UTC)


def test_fixed_clock_keeps_today_and_now_apart() -> None:
    now = datetime(2031, 6, 2, 23, 0, tzinfo=UTC)
    clock = FixedClock(DAY, now)
    assert (clock.today(), clock.now()) == (DAY, now)


def test_move_to_changes_both_answers(fixed_clock: FixedClock) -> None:
    fixed_clock.move_to(date(2031, 6, 10))
    assert fixed_clock.today() == date(2031, 6, 10)
    assert fixed_clock.now() == datetime(2031, 6, 10, 12, tzinfo=UTC)

    now = datetime(2031, 6, 11, 1, 0, tzinfo=UTC)
    fixed_clock.move_to(date(2031, 6, 11), now)
    assert (fixed_clock.today(), fixed_clock.now()) == (date(2031, 6, 11), now)


def test_fixed_clock_rejects_a_naive_now(fixed_clock: FixedClock) -> None:
    with pytest.raises(ValueError, match="naive datetime"):
        FixedClock(DAY, NAIVE)
    with pytest.raises(ValueError, match="naive datetime"):
        fixed_clock.move_to(date(2031, 6, 10), NAIVE)
    assert fixed_clock.today() == FIXED_TODAY


def test_fixed_clock_returns_an_aware_now_as_utc() -> None:
    local = datetime(2031, 6, 3, 9, 30, tzinfo=timezone(timedelta(hours=10)))
    now = FixedClock(DAY, local).now()
    assert now == local
    assert now.utcoffset() == timedelta(0)


def test_fixed_clock_never_reads_the_time(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse() -> datetime:
        raise AssertionError("read the system time")

    monkeypatch.setattr(base, "utc_now", refuse)
    clock = FixedClock(DAY)
    clock.move_to(DAY_BEFORE)
    assert clock.today() == DAY_BEFORE
    assert clock.now() == datetime(2031, 6, 2, 12, tzinfo=UTC)
