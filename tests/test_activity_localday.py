"""Tests for the local-day helper (synthetic data only)."""

import time
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from typing import Any

import pytest

from miles.activity.errors import InvalidEntry
from miles.activity.localday import local_day, local_instant

HOUR = timedelta(hours=1)
MICROSECOND = timedelta(microseconds=1)
AHEAD = timezone(timedelta(hours=13))
BEHIND = timezone(timedelta(hours=-11))

OUT_OF_RANGE = "The date and time is outside the range MILES can store."
NOT_AWARE = "occurred_at must be a datetime with a time zone."
NOT_A_DAY = "day must be a date with no time."
NOT_A_TIME = "time must be a 24-hour time written as HH:MM."


class DaylightZone(tzinfo):
    """UTC+13 with daylight saving and UTC+12 without, in an invented 2030.

    7 April: 03:00 goes back to 02:00, so 02:00 to 03:00 happens twice.
    6 October: 02:00 goes forward to 03:00, so 02:00 to 03:00 is skipped.
    """

    OVERLAP = datetime(2030, 4, 7, 2)
    GAP = datetime(2030, 10, 6, 2)
    ENDS_UTC = datetime(2030, 4, 6, 14)
    STARTS_UTC = datetime(2030, 10, 5, 14)

    def utcoffset(self, dt: datetime | None) -> timedelta:
        assert dt is not None
        # fold=0 keeps the old offset through the repeated or skipped hour.
        later = timedelta(0) if dt.fold else HOUR
        local = dt.replace(tzinfo=None, fold=0)
        standard = self.OVERLAP + later <= local < self.GAP + later
        return timedelta(hours=12 if standard else 13)

    def dst(self, dt: datetime | None) -> timedelta:
        return self.utcoffset(dt) - timedelta(hours=12)

    def fromutc(self, dt: datetime) -> datetime:
        utc = dt.replace(tzinfo=None)
        standard = self.ENDS_UTC <= utc < self.STARTS_UTC
        repeated = self.ENDS_UTC <= utc < self.ENDS_UTC + HOUR
        local = dt + timedelta(hours=12 if standard else 13)
        return local.replace(fold=int(repeated))


def _refused(message: str, call: Any, *args: Any, **kwargs: Any) -> None:
    with pytest.raises(InvalidEntry) as caught:
        call(*args, **kwargs)
    assert caught.value.args == (message,)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("instant", "zone", "expected"),
    [
        # Local midnight, ahead of UTC: 11:00 UTC the day before.
        (datetime(2030, 1, 1, 11, tzinfo=UTC) - MICROSECOND, AHEAD, date(2030, 1, 1)),
        (datetime(2030, 1, 1, 11, tzinfo=UTC), AHEAD, date(2030, 1, 2)),
        # Local midnight, behind UTC: 11:00 UTC the same day.
        (datetime(2030, 1, 2, 11, tzinfo=UTC) - MICROSECOND, BEHIND, date(2030, 1, 1)),
        (datetime(2030, 1, 2, 11, tzinfo=UTC), BEHIND, date(2030, 1, 2)),
        # The instant's own zone doesn't matter.
        (datetime(2030, 1, 2, 0, tzinfo=AHEAD), UTC, date(2030, 1, 1)),
    ],
)
def test_local_day(instant: datetime, zone: tzinfo, expected: date) -> None:
    assert local_day(instant, zone=zone) == expected


@pytest.mark.parametrize(
    ("start", "hours", "day"),
    [
        (datetime(2030, 4, 6, 11, tzinfo=UTC), 25, date(2030, 4, 7)),
        (datetime(2030, 10, 5, 12, tzinfo=UTC), 23, date(2030, 10, 6)),
    ],
)
def test_a_day_with_a_clock_change_runs_from_midnight_to_midnight(
    start: datetime, hours: int, day: date
) -> None:
    zone = DaylightZone()
    end = start + hours * HOUR
    assert local_instant(day, "00:00", zone=zone) == start
    assert local_day(start - MICROSECOND, zone=zone) == day - timedelta(days=1)
    assert local_day(start, zone=zone) == day
    assert local_day(end - MICROSECOND, zone=zone) == day
    assert local_day(end, zone=zone) == day + timedelta(days=1)


@pytest.mark.parametrize("instant", [datetime(2030, 1, 2), date(2030, 1, 2), "now", 5])
def test_local_day_refuses_anything_but_an_aware_datetime(instant: Any) -> None:
    _refused(NOT_AWARE, local_day, instant, zone=UTC)


@pytest.mark.parametrize(
    ("instant", "zone"),
    [
        (datetime.min.replace(tzinfo=AHEAD), UTC),
        (datetime.max.replace(tzinfo=BEHIND), UTC),
        (datetime.min.replace(tzinfo=UTC), BEHIND),
        (datetime.max.replace(tzinfo=UTC), AHEAD),
    ],
)
def test_local_day_refuses_an_instant_it_cannot_convert(
    instant: datetime, zone: tzinfo
) -> None:
    _refused(OUT_OF_RANGE, local_day, instant, zone=zone)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("00:00", datetime(2030, 1, 1, 11, tzinfo=UTC)),
        ("09:05", datetime(2030, 1, 1, 20, 5, tzinfo=UTC)),
        ("23:59", datetime(2030, 1, 2, 10, 59, tzinfo=UTC)),
    ],
)
def test_local_instant(text: str, expected: datetime) -> None:
    instant = local_instant(date(2030, 1, 2), text, zone=AHEAD)
    assert instant == expected
    assert instant.tzinfo is UTC
    assert local_day(instant, zone=AHEAD) == date(2030, 1, 2)


def test_a_repeated_time_is_its_first_occurrence() -> None:
    instant = local_instant(date(2030, 4, 7), "02:30", zone=DaylightZone())
    assert instant == datetime(2030, 4, 6, 13, 30, tzinfo=UTC)


def test_a_skipped_time_uses_the_offset_from_before_the_change() -> None:
    zone = DaylightZone()
    instant = local_instant(date(2030, 10, 6), "02:30", zone=zone)
    assert instant == datetime(2030, 10, 5, 14, 30, tzinfo=UTC)
    assert instant.astimezone(zone).strftime("%H:%M") == "03:30"


def test_no_time_gives_no_instant() -> None:
    assert local_instant(date(2030, 1, 2), None, zone=UTC) is None
    assert local_instant(date(2030, 1, 2), None) is None


@pytest.mark.parametrize(
    "text",
    [
        "",
        "24:00",
        "09:60",
        "9:00",
        "09:00:00",
        "09:00\n",
        " 09:00",
        "0900",
        "\u0660\u0669:\u0660\u0660",
        "0\u0669:00",
        900,
    ],
)
def test_local_instant_refuses_a_malformed_time(text: Any) -> None:
    _refused(NOT_A_TIME, local_instant, date(2030, 1, 2), text, zone=UTC)


@pytest.mark.parametrize("text", ["09:00", None])
@pytest.mark.parametrize(
    "day",
    [datetime(2030, 1, 2), datetime(2030, 1, 2, tzinfo=UTC), "2030-01-02", None],
)
def test_local_instant_refuses_anything_but_a_plain_date(
    day: Any, text: str | None
) -> None:
    _refused(NOT_A_DAY, local_instant, day, text, zone=UTC)


def test_local_instant_refuses_a_day_it_cannot_convert() -> None:
    _refused(OUT_OF_RANGE, local_instant, date.min, "00:00", zone=AHEAD)
    _refused(OUT_OF_RANGE, local_instant, date.max, "23:59", zone=BEHIND)


@pytest.mark.parametrize("month", range(1, 13))
def test_the_default_zone_is_the_system_zone(month: int) -> None:
    # The expected instant comes from the operating system's own clock rules.
    seconds = time.mktime((2026, month, 15, 0, 0, 0, 0, 0, -1))
    midnight = datetime.fromtimestamp(seconds, UTC)
    day = date(2026, month, 15)
    assert local_instant(day, "00:00") == midnight
    assert local_day(midnight) == day
    assert local_day(midnight - MICROSECOND) == day - timedelta(days=1)
