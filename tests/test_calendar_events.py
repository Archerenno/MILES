"""Tests for the events query (invented data only).

The zone is Pacific/Auckland: UTC+13 in April 2031 until the clocks go back on
Sunday 6 April at 03:00, then UTC+12. They go forward on 28 September at 02:00.
"""

from collections.abc import Iterator
from datetime import UTC, date, datetime, tzinfo
from itertools import count
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import Engine
from sqlmodel import Session

from conftest import WindowsLike
from miles.calendar.events import Event, list_events, local_today
from miles.config import Settings
from miles.db import base
from miles.db.calendar import Calendar, CalendarEvent
from miles.db.migrate import migrate_to_head

ZONE = ZoneInfo("Pacific/Auckland")

_keys = count()


@pytest.fixture
def session(settings: Settings, engine: Engine) -> Iterator[Session]:
    migrate_to_head(settings)
    with Session(engine) as session:
        yield session


def _calendar(session: Session, **overrides: Any) -> int:
    values: dict[str, Any] = {
        "source": "google",
        "workspace": "work",
        "external_id": "cal-1",
        "name": "Example team",
    }
    row = Calendar(**(values | overrides))
    session.add(row)
    session.commit()
    return row.id


@pytest.fixture
def calendar_id(session: Session) -> int:
    return _calendar(session)


def _add(session: Session, calendar_id: int, title: str, **values: Any) -> int:
    row = CalendarEvent(
        **(
            {
                "calendar_id": calendar_id,
                "external_key": f"key-{next(_keys)}",
                "title": title,
                "shows_as": "busy",
                "response": "none",
            }
            | values
        )
    )
    session.add(row)
    session.commit()
    return row.id


def _timed(session: Session, calendar_id: int, title: str, start: str, end: str) -> int:
    """A timed event, given as local wall-clock times with their offsets."""
    return _add(
        session,
        calendar_id,
        title,
        all_day=False,
        starts_at=datetime.fromisoformat(start).astimezone(UTC),
        ends_at=datetime.fromisoformat(end).astimezone(UTC),
    )


def _all_day(
    session: Session, calendar_id: int, title: str, start: date, end: date
) -> int:
    return _add(
        session, calendar_id, title, all_day=True, start_date=start, end_date=end
    )


def _events(session: Session, start: date, end: date) -> tuple[Event, ...]:
    return list_events(session, start, end, zone=ZONE).events


def _titles(session: Session, start: date, end: date) -> list[str]:
    return [event.title for event in _events(session, start, end)]


def _day(number: int) -> date:
    return date(2031, 4, number)


def test_timed_events_at_the_range_edges(session: Session, calendar_id: int) -> None:
    def add(title: str, start: str, end: str) -> None:
        _timed(session, calendar_id, title, f"{start}+13:00", f"{end}+13:00")

    add("ends at the start", "2031-04-01T23:00", "2031-04-02T00:00")
    add("ends just inside", "2031-04-01T23:00", "2031-04-02T00:01")
    add("starts at the start", "2031-04-02T00:00", "2031-04-02T01:00")
    add("starts just inside the end", "2031-04-02T23:59", "2031-04-03T01:00")
    add("starts at the end", "2031-04-03T00:00", "2031-04-03T01:00")
    add("spans the range", "2031-03-30T09:00", "2031-04-05T09:00")

    assert _titles(session, _day(2), _day(3)) == [
        "spans the range",
        "ends just inside",
        "starts at the start",
        "starts just inside the end",
    ]


def test_an_event_with_no_length_belongs_to_the_instant_it_starts(
    session: Session, calendar_id: int
) -> None:
    for title, at in [
        ("before", "2031-04-01T23:59+13:00"),
        ("at the start", "2031-04-02T00:00+13:00"),
        ("at the end", "2031-04-03T00:00+13:00"),
    ]:
        _timed(session, calendar_id, title, at, at)

    assert _titles(session, _day(2), _day(3)) == ["at the start"]
    assert _titles(session, _day(3), _day(4)) == ["at the end"]


def test_an_event_crossing_midnight_is_in_both_days(
    session: Session, calendar_id: int
) -> None:
    _timed(
        session,
        calendar_id,
        "Night shift",
        "2031-04-02T22:00+13:00",
        "2031-04-03T02:00+13:00",
    )

    assert _titles(session, _day(1), _day(2)) == []
    assert _titles(session, _day(2), _day(3)) == ["Night shift"]
    assert _titles(session, _day(3), _day(4)) == ["Night shift"]
    assert _titles(session, _day(4), _day(5)) == []


@pytest.mark.parametrize(
    ("first", "last", "days"),
    [(3, 4, [3]), (3, 6, [3, 4, 5])],
    ids=["one day", "three days"],
)
def test_all_day_events_are_on_their_days_up_to_the_exclusive_end(
    session: Session, calendar_id: int, first: int, last: int, days: list[int]
) -> None:
    _all_day(session, calendar_id, "Holiday", _day(first), _day(last))

    found = [
        number
        for number in range(1, 9)
        if _titles(session, _day(number), _day(number + 1))
    ]

    assert found == days
    (event,) = _events(session, _day(1), _day(8))
    assert (event.all_day, event.start, event.end) == (True, _day(first), _day(last))
    assert type(event.start) is date
    assert type(event.end) is date


def test_offsets_on_each_side_of_the_clocks_going_back(
    session: Session, calendar_id: int
) -> None:
    for title, start, end in [
        ("before", "2031-04-05T09:00+13:00", "2031-04-05T10:00+13:00"),
        ("first 02:30", "2031-04-06T02:30+13:00", "2031-04-06T02:45+13:00"),
        ("second 02:30", "2031-04-06T02:30+12:00", "2031-04-06T02:45+12:00"),
        ("after", "2031-04-07T09:00+12:00", "2031-04-07T10:00+12:00"),
        # The 6th is 25 hours long: this is inside it only on the new offset.
        ("late", "2031-04-06T23:30+12:00", "2031-04-06T23:45+12:00"),
    ]:
        _timed(session, calendar_id, title, start, end)

    events = _events(session, _day(5), _day(8))

    assert [(e.title, e.start.isoformat(), e.end.isoformat()) for e in events] == [
        ("before", "2031-04-05T09:00:00+13:00", "2031-04-05T10:00:00+13:00"),
        ("first 02:30", "2031-04-06T02:30:00+13:00", "2031-04-06T02:45:00+13:00"),
        ("second 02:30", "2031-04-06T02:30:00+12:00", "2031-04-06T02:45:00+12:00"),
        ("late", "2031-04-06T23:30:00+12:00", "2031-04-06T23:45:00+12:00"),
        ("after", "2031-04-07T09:00:00+12:00", "2031-04-07T10:00:00+12:00"),
    ]
    assert _titles(session, _day(6), _day(7)) == [
        "first 02:30",
        "second 02:30",
        "late",
    ]


def test_the_short_day_when_the_clocks_go_forward(
    session: Session, calendar_id: int
) -> None:
    _timed(
        session,
        calendar_id,
        "before",
        "2031-09-28T01:00+12:00",
        "2031-09-28T01:30+12:00",
    )
    _timed(
        session,
        calendar_id,
        "next day",
        "2031-09-29T00:00+13:00",
        "2031-09-29T00:30+13:00",
    )

    (event,) = _events(session, date(2031, 9, 28), date(2031, 9, 29))

    assert event.start.isoformat() == "2031-09-28T01:00:00+12:00"
    assert _titles(session, date(2031, 9, 29), date(2031, 9, 30)) == ["next day"]


def test_the_order_is_by_start_then_all_day_then_title_then_id(
    session: Session, calendar_id: int
) -> None:
    # Inserted in an order that none of the sort keys would give.
    late = _timed(
        session, calendar_id, "A", "2031-04-02T15:00+13:00", "2031-04-02T16:00+13:00"
    )
    tie_b = _timed(
        session, calendar_id, "B", "2031-04-02T09:00+13:00", "2031-04-02T10:00+13:00"
    )
    tie_a_first = _timed(
        session, calendar_id, "A", "2031-04-02T09:00+13:00", "2031-04-02T12:00+13:00"
    )
    tie_a_second = _timed(
        session, calendar_id, "A", "2031-04-02T09:00+13:00", "2031-04-02T11:00+13:00"
    )
    next_all_day = _all_day(session, calendar_id, "A", _day(3), _day(4))
    all_day_z = _all_day(session, calendar_id, "Z", _day(2), _day(3))
    all_day_y = _all_day(session, calendar_id, "Y", _day(2), _day(3))
    # Its UTC date is 1 April, but locally it is on the 2nd, after all-day.
    early = _timed(
        session, calendar_id, "C", "2031-04-02T00:30+13:00", "2031-04-02T01:00+13:00"
    )
    previous = _timed(
        session, calendar_id, "D", "2031-04-01T23:00+13:00", "2031-04-02T00:30+13:00"
    )

    expected = [
        previous,
        all_day_y,
        all_day_z,
        early,
        tie_a_first,
        tie_a_second,
        tie_b,
        late,
        next_all_day,
    ]
    for _ in range(3):
        session.expire_all()
        assert [e.id for e in _events(session, _day(2), _day(4))] == expected


def test_the_result_shape(session: Session) -> None:
    home = _calendar(
        session,
        source="icloud",
        workspace="personal",
        external_id="/home/",
        name="Home",
    )
    event_id = _add(
        session,
        home,
        "Planning session",
        location="Room 2",
        description="Bring notes",
        all_day=False,
        starts_at=datetime(2031, 3, 31, 20, tzinfo=UTC),
        ends_at=datetime(2031, 3, 31, 21, tzinfo=UTC),
        shows_as="free",
        response="tentative",
    )

    (event,) = _events(session, _day(1), _day(2))

    assert event == Event(
        id=event_id,
        source="icloud",
        workspace="personal",
        calendar_name="Home",
        title="Planning session",
        location="Room 2",
        description="Bring notes",
        all_day=False,
        start=datetime(2031, 4, 1, 9, tzinfo=ZONE),
        end=datetime(2031, 4, 1, 10, tzinfo=ZONE),
        shows_as="free",
        response="tentative",
    )
    assert event.start.isoformat() == "2031-04-01T09:00:00+13:00"
    assert event.end.isoformat() == "2031-04-01T10:00:00+13:00"


def test_today_is_the_local_date(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Noon UTC on 31 March is already 1 April in Auckland.
    monkeypatch.setattr(base, "utc_now", lambda: datetime(2031, 3, 31, 12, tzinfo=UTC))

    result = list_events(session, _day(7), _day(14), zone=ZONE)

    assert (result.today, result.start, result.end) == (_day(1), _day(7), _day(14))
    assert result.events == ()
    assert local_today(zone=ZONE) == _day(1)


@pytest.mark.parametrize("end", [2, 1], ids=["empty", "reversed"])
def test_a_range_with_no_days_has_no_events(
    session: Session, calendar_id: int, end: int
) -> None:
    _timed(
        session,
        calendar_id,
        "Long",
        "2031-03-30T09:00+13:00",
        "2031-04-05T09:00+13:00",
    )
    _all_day(session, calendar_id, "Trip", date(2031, 3, 30), _day(5))

    assert _titles(session, _day(2), _day(end)) == []


def test_days_and_times_are_those_of_the_zone_passed_in(
    session: Session, calendar_id: int
) -> None:
    # A second zone, so ignoring the parameter fails on a machine set to ZONE.
    for title, start, end in [
        ("day before", "2031-04-01T23:00-04:00", "2031-04-02T00:00-04:00"),
        ("first minute", "2031-04-02T00:00-04:00", "2031-04-02T00:01-04:00"),
        ("last minute", "2031-04-02T23:59-04:00", "2031-04-03T00:00-04:00"),
        ("day after", "2031-04-03T00:00-04:00", "2031-04-03T01:00-04:00"),
    ]:
        _timed(session, calendar_id, title, start, end)

    events = list_events(
        session, _day(2), _day(3), zone=ZoneInfo("America/New_York")
    ).events

    assert [(e.title, e.start.isoformat(), e.end.isoformat()) for e in events] == [
        ("first minute", "2031-04-02T00:00:00-04:00", "2031-04-02T00:01:00-04:00"),
        ("last minute", "2031-04-02T23:59:00-04:00", "2031-04-03T00:00:00-04:00"),
    ]


@pytest.mark.parametrize(
    ("zone", "held_year"),
    [
        (ZONE, 1),
        (ZoneInfo("America/New_York"), 1),
        # Its limit differs by system.
        (None, None),
        (WindowsLike(), 1601),
    ],
    ids=["ahead of UTC", "behind UTC", "the computer's", "as Windows fails"],
)
def test_an_event_with_an_extreme_date_leaves_the_others(
    session: Session,
    calendar_id: int,
    zone: tzinfo | None,
    held_year: int | None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def add(title: str, start: datetime, end: datetime) -> None:
        _add(
            session,
            calendar_id,
            title,
            all_day=False,
            starts_at=start,
            ends_at=end,
        )

    def at(number: int) -> datetime:
        # The computer's zone can put this on the day before or after.
        return datetime(2031, 4, number, 6, tzinfo=UTC)

    add("ordinary", at(3), at(3))
    add("endless", at(4), datetime(9999, 12, 31, 23, 59, tzinfo=UTC))
    add("ancient", datetime(1, 1, 1, tzinfo=UTC), at(5))
    _all_day(session, calendar_id, "holiday", _day(5), _day(6))

    events = list_events(session, _day(2), _day(7), zone=zone).events

    assert [e.title for e in events] == ["ancient", "ordinary", "endless", "holiday"]
    by_title = {e.title: e for e in events}
    if held_year is None:
        assert by_title["ancient"].start.year <= 1970
    else:
        assert by_title["ancient"].start.year == held_year
    assert by_title["ancient"].end == at(5)
    assert by_title["endless"].start == at(4)
    assert by_title["endless"].end.year >= 3000
    assert caplog.records == []


def test_events_wholly_at_the_extremes_are_shown_held(
    session: Session, calendar_id: int
) -> None:
    # Both ends are held, and so is the day each one sorts by.
    for title, year in [("last", 9999), ("first", 1)]:
        at = datetime(year, 6, 1, tzinfo=UTC)
        _add(session, calendar_id, title, all_day=False, starts_at=at, ends_at=at)
    _all_day(session, calendar_id, "1601", date(1601, 1, 1), date(1601, 1, 2))
    _all_day(session, calendar_id, "3000", date(3000, 12, 31), date(3001, 1, 1))

    events = list_events(
        session, date(1, 1, 2), date(9999, 12, 1), zone=WindowsLike()
    ).events

    # All-day events come first on the day a time is held to.
    assert [e.title for e in events] == ["1601", "first", "3000", "last"]
    held = {e.title: (e.start, e.end) for e in events}
    assert held["first"][0] == held["first"][1]
    assert held["first"][0].date() == date(1601, 1, 1)
    assert held["last"][0] == held["last"][1]
    assert held["last"][0].date() == date(3000, 12, 31)
