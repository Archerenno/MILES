"""Tests for instants and wall-clock time, in a named zone that isn't UTC.

In 2031, Auckland leaves daylight saving on 6 April (03:00 goes back to 02:00)
and starts it on 28 September (02:00 goes forward to 03:00).
"""

from datetime import UTC, datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo

import pytest

from miles.calendar.localtime import to_instant, to_local

ZONE = ZoneInfo("Pacific/Auckland")


@pytest.mark.parametrize(
    ("instant", "local"),
    [
        (datetime(2031, 3, 31, 20, tzinfo=UTC), "2031-04-01T09:00:00+13:00"),
        (datetime(2031, 6, 30, 21, tzinfo=UTC), "2031-07-01T09:00:00+12:00"),
        # The end of daylight saving: 02:30 happens twice.
        (datetime(2031, 4, 5, 13, 30, tzinfo=UTC), "2031-04-06T02:30:00+13:00"),
        (datetime(2031, 4, 5, 14, 30, tzinfo=UTC), "2031-04-06T02:30:00+12:00"),
        # Its start: 01:59 is followed by 03:00.
        (datetime(2031, 9, 27, 13, 59, tzinfo=UTC), "2031-09-28T01:59:00+12:00"),
        (datetime(2031, 9, 27, 14, tzinfo=UTC), "2031-09-28T03:00:00+13:00"),
    ],
)
def test_instant_to_local_and_back(instant: datetime, local: str) -> None:
    shown = to_local(instant, zone=ZONE)
    assert shown.isoformat() == local
    back = to_instant(shown.replace(tzinfo=None), zone=ZONE)
    assert back == instant
    assert back.utcoffset() == timedelta(0)


@pytest.mark.parametrize(
    ("local", "instant"),
    [
        # A repeated time means its first occurrence.
        (datetime(2031, 4, 6, 2, 30), datetime(2031, 4, 5, 13, 30, tzinfo=UTC)),
        # A skipped one uses the offset from before the change.
        (datetime(2031, 9, 28, 2, 30), datetime(2031, 9, 27, 14, 30, tzinfo=UTC)),
    ],
)
def test_awkward_local_times(local: datetime, instant: datetime) -> None:
    assert to_instant(local, zone=ZONE) == instant


def test_the_same_clock_time_on_each_side_of_a_change() -> None:
    before = to_instant(datetime(2031, 4, 5, 9), zone=ZONE)
    after = to_instant(datetime(2031, 4, 6, 9), zone=ZONE)
    assert after - before == timedelta(hours=25)


def test_a_time_of_the_wrong_kind_is_refused() -> None:
    with pytest.raises(ValueError, match="instant must have a time zone"):
        to_local(datetime(2031, 4, 1, 9), zone=ZONE)
    with pytest.raises(ValueError, match="local must have no time zone"):
        to_instant(datetime(2031, 4, 1, 9, tzinfo=UTC), zone=ZONE)


class _Recorded(datetime):
    """Records the zone ``astimezone`` is given."""

    zones: list[tzinfo | None] = []

    def astimezone(self, tz: tzinfo | None = None) -> datetime:
        self.zones.append(tz)
        return super().astimezone(tz)


def test_no_zone_means_the_computers_zone() -> None:
    _Recorded.zones = []
    instant = _Recorded(2031, 4, 1, 9, tzinfo=UTC)
    # Compared with Python's own conversion, so it holds in any machine zone.
    assert to_local(instant, zone=None).isoformat() == (
        datetime(2031, 4, 1, 9, tzinfo=UTC).astimezone().isoformat()
    )
    assert _Recorded.zones == [None]
    local = datetime(2031, 7, 1, 9)
    assert to_instant(local, zone=None) == local.astimezone(UTC)


@pytest.mark.parametrize(
    ("name", "local"),
    [
        # Two zones far apart, so the computer's zone can't pass for both.
        ("Pacific/Auckland", datetime(2031, 4, 1, 9)),
        ("America/Halifax", datetime(2031, 3, 31, 17)),
    ],
)
def test_the_given_zone_is_used_not_the_computers(name: str, local: datetime) -> None:
    zone = ZoneInfo(name)
    instant = datetime(2031, 3, 31, 20, tzinfo=UTC)
    assert to_local(instant, zone=zone).replace(tzinfo=None) == local
    assert to_instant(local, zone=zone) == instant
