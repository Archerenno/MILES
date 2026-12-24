"""Tests for logging a lapse without HTTP (synthetic data only)."""

import logging
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlmodel import Session, select

from miles.activity import lapses
from miles.activity.errors import InvalidEntry
from miles.activity.lapses import add_lapse
from miles.config import Settings
from miles.db import base
from miles.db.activity import ActivityEntry
from miles.db.migrate import migrate_to_head

AHEAD = timezone(timedelta(hours=13))
# 01:30:45 on 11 January in AHEAD, so the local day isn't the UTC day.
NOW = datetime(2030, 1, 10, 12, 30, 45, tzinfo=UTC)
TODAY = date(2030, 1, 11)
EARLIER = date(2030, 1, 8)
MARKER = "zq_marker"

FUTURE_DAY = "A lapse can't be on a future day."
FUTURE_TIME = "A lapse can't be at a future time."
OUT_OF_RANGE = "The date and time is outside the range MILES can store."
NOT_A_TIME = "time must be a 24-hour time written as HH:MM."


class DaylightZone(tzinfo):
    """UTC+13, but UTC+12 from 7 April to 6 October, in an invented 2030.

    7 April: 03:00 goes back to 02:00, so 02:00 to 03:00 happens twice.
    6 October: 02:00 goes forward to 03:00, so 02:00 to 03:00 is skipped.
    """

    def utcoffset(self, dt: datetime | None) -> timedelta:
        assert dt is not None
        # fold=0 keeps the old offset through the repeated or skipped hour.
        later = timedelta(hours=0 if dt.fold else 1)
        local = dt.replace(tzinfo=None, fold=0)
        start = datetime(2030, 4, 7, 2) + later
        end = datetime(2030, 10, 6, 2) + later
        return timedelta(hours=12 if start <= local < end else 13)

    def dst(self, dt: datetime | None) -> timedelta:
        return self.utcoffset(dt) - timedelta(hours=12)

    def fromutc(self, dt: datetime) -> datetime:
        utc = dt.replace(tzinfo=None)
        start, end = datetime(2030, 4, 6, 14), datetime(2030, 10, 5, 14)
        local = dt + timedelta(hours=12 if start <= utc < end else 13)
        return local.replace(fold=int(start <= utc < start + timedelta(hours=1)))


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_clock(monkeypatch, NOW)


def _set_clock(monkeypatch: pytest.MonkeyPatch, now: datetime) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: now)


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


def _refused(message: str, **values: Any) -> None:
    arguments = {"cause": "tired", "note": MARKER, "zone": AHEAD} | values
    with Session() as session:
        with pytest.raises(InvalidEntry) as caught:
            add_lapse(session, **arguments)
        assert not session.new
    # The whole text is fixed, so it can't hold any value.
    assert caught.value.args == (message,)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize("note", [None, "Synthetic note"])
@pytest.mark.parametrize(
    ("values", "day", "occurred_at"),
    [
        pytest.param({}, TODAY, NOW, id="A"),
        pytest.param(
            {"time": "00:15"}, TODAY, datetime(2030, 1, 10, 11, 15, tzinfo=UTC), id="B"
        ),
        pytest.param(
            {"day": TODAY, "time": "00:15"},
            TODAY,
            datetime(2030, 1, 10, 11, 15, tzinfo=UTC),
            id="B with today",
        ),
        pytest.param(
            {"day": EARLIER, "time": "23:05"},
            EARLIER,
            datetime(2030, 1, 8, 10, 5, tzinfo=UTC),
            id="C",
        ),
        pytest.param({"day": EARLIER}, EARLIER, None, id="D"),
        pytest.param({"day": TODAY}, TODAY, NOW, id="E"),
        pytest.param({"day": date.min}, date.min, None, id="very old day"),
    ],
)
def test_the_day_and_time_stored(
    db: Engine,
    values: dict[str, Any],
    day: date,
    occurred_at: datetime | None,
    note: str | None,
) -> None:
    with Session(db) as session:
        entry = add_lapse(session, "tired", note=note, zone=AHEAD, **values)
        assert list(session.new) == [entry]
        assert entry.id is None
        session.commit()
    with Session(db) as session:
        [row] = session.exec(select(ActivityEntry))
        assert row.kind == "lapse"
        assert row.reason == "tired"
        assert (row.day, row.occurred_at, row.note) == (day, occurred_at, note)


def test_now_exactly_is_accepted_and_a_minute_ahead_is_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 1, 10, 12, 30, tzinfo=UTC)
    _set_clock(monkeypatch, now)
    entry = add_lapse(Session(), "tired", time="01:30", zone=AHEAD)
    assert entry.occurred_at == now
    _refused(FUTURE_TIME, time="01:31")
    _refused(FUTURE_TIME, time="01:31", day=TODAY)


def test_the_current_minute_is_accepted() -> None:
    entry = add_lapse(Session(), "tired", time="01:30", zone=AHEAD)
    assert entry.occurred_at == NOW.replace(second=0)
    _refused(FUTURE_TIME, time="01:31")


@pytest.mark.parametrize("time", [None, "00:00"])
@pytest.mark.parametrize("day", [TODAY + timedelta(days=1), date.max])
def test_a_future_day_is_refused(day: date, time: str | None) -> None:
    _refused(FUTURE_DAY, day=day, time=time)


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"day": date.min, "time": "00:00"}, OUT_OF_RANGE),
        ({"time": ""}, NOT_A_TIME),
        ({"time": MARKER}, NOT_A_TIME),
        ({"day": EARLIER, "time": "24:00"}, NOT_A_TIME),
        ({"day": datetime(2030, 1, 8)}, "day must be a date with no time."),
        ({"cause": MARKER}, "A lapse's reason must be one of the lapse causes."),
        (
            {"day": EARLIER, "cause": "no_time"},
            "A lapse's reason must be one of the lapse causes.",
        ),
        ({"note": "n" * 501}, "note must be at most 500 characters."),
    ],
)
def test_other_refusals(
    caplog: pytest.LogCaptureFixture, values: dict[str, Any], message: str
) -> None:
    caplog.set_level(logging.DEBUG)
    _refused(message, **values)
    assert caplog.records == []


def test_just_after_midnight_a_late_time_needs_yesterday(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_clock(monkeypatch, datetime(2030, 1, 10, 11, 30, tzinfo=UTC))  # 00:30.
    _refused(FUTURE_TIME, time="23:00")
    yesterday = date(2030, 1, 10)
    entry = add_lapse(Session(), "tired", day=yesterday, time="23:00", zone=AHEAD)
    assert entry.day == yesterday
    assert entry.occurred_at == datetime(2030, 1, 10, 10, tzinfo=UTC)


def test_a_repeated_time_is_its_first_occurrence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = datetime(2030, 4, 6, 13, 30, tzinfo=UTC)
    _set_clock(monkeypatch, first)
    entry = add_lapse(Session(), "tired", time="02:30", zone=DaylightZone())
    assert (entry.day, entry.occurred_at) == (date(2030, 4, 7), first)


def test_a_skipped_time_moves_forward_and_is_then_compared_with_now(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    zone = DaylightZone()
    day = date(2030, 10, 6)
    moved = datetime(2030, 10, 5, 14, 30, tzinfo=UTC)  # 03:30.
    _set_clock(monkeypatch, moved)
    entry = add_lapse(Session(), "tired", day=day, time="02:30", zone=zone)
    assert (entry.day, entry.occurred_at) == (day, moved)
    _set_clock(monkeypatch, moved - timedelta(minutes=1))
    _refused(FUTURE_TIME, day=day, time="02:30", zone=zone)


@pytest.mark.parametrize(
    "values",
    [{}, {"time": "00:15"}, {"day": EARLIER, "time": "23:05"}, {"day": EARLIER}],
)
def test_the_clock_is_read_once(
    monkeypatch: pytest.MonkeyPatch, values: dict[str, Any]
) -> None:
    reads = []

    def clock() -> datetime:
        reads.append(None)
        return NOW

    passed: dict[str, Any] = {}
    monkeypatch.setattr(base, "utc_now", clock)
    # The stored row's own timestamps read the clock too, so leave out the write.
    monkeypatch.setattr(lapses, "add_entry", lambda *args, **kw: passed.update(kw))
    add_lapse(Session(), "tired", zone=AHEAD, **values)
    assert len(reads) == 1
    # One of them is always given, so add_entry never reads the clock itself.
    assert (passed.get("occurred_at") is None) != (passed.get("day") is None)
