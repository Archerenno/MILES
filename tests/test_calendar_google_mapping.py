"""The Google normaliser, on hand-written JSON with invented names."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from miles.calendar.google.mapping import (
    CalendarEntry,
    UnreadableItem,
    map_calendar,
    map_event,
)
from miles.calendar.model import PulledEvent

ZONE = ZoneInfo("Pacific/Auckland")


def _item(**fields: object) -> dict:
    """A plain timed event, 09:00 to 10:00 at +13:00, with ``fields`` changed."""
    return {
        "id": "evt-1",
        "summary": "Kite club",
        "start": {"dateTime": "2031-04-01T09:00:00+13:00"},
        "end": {"dateTime": "2031-04-01T10:00:00+13:00"},
    } | fields


def _mapped(**fields: object) -> PulledEvent:
    event = map_event(_item(**fields), zone=ZONE)
    assert event is not None
    return event


def _all_day(start: str, end: str | None) -> PulledEvent:
    return _mapped(start={"date": start}, end={} if end is None else {"date": end})


def test_a_timed_event_is_converted_to_utc() -> None:
    assert _mapped() == PulledEvent(
        external_key="evt-1",
        title="Kite club",
        all_day=False,
        starts_at=datetime(2031, 3, 31, 20, tzinfo=UTC),
        ends_at=datetime(2031, 3, 31, 21, tzinfo=UTC),
        shows_as="busy",
        response="none",
    )
    assert _mapped().starts_at.utcoffset().total_seconds() == 0


def test_every_kept_field_is_mapped() -> None:
    event = _mapped(
        recurringEventId="series-1",
        iCalUID="uid-1@example.test",
        location="Shed 4",
        description="Bring <b>string</b>",
    )
    assert event.external_key == "evt-1"
    assert event.series_key == "series-1"
    assert event.ical_uid == "uid-1@example.test"
    assert event.location == "Shed 4"
    assert event.description == "Bring <b>string</b>"


def test_an_all_day_event_keeps_googles_exclusive_end() -> None:
    event = _all_day("2031-04-01", "2031-04-03")
    assert event.all_day
    assert (event.start_date, event.end_date) == (date(2031, 4, 1), date(2031, 4, 3))
    assert (event.starts_at, event.ends_at) == (None, None)


@pytest.mark.parametrize("end", [None, "2031-04-01", "2031-03-20"])
def test_an_all_day_end_not_after_the_start_gives_one_day(end: str | None) -> None:
    assert _all_day("2031-04-01", end).end_date == date(2031, 4, 2)


@pytest.mark.parametrize(
    "end", [{}, {"timeZone": "Europe/Paris"}, {"dateTime": "2031-03-01T00:00:00Z"}]
)
def test_a_timed_event_with_no_usable_end_ends_when_it_starts(end: dict) -> None:
    event = _mapped(end=end)
    assert event.ends_at == event.starts_at


def test_a_timed_event_with_no_end_field_ends_when_it_starts() -> None:
    item = _item()
    del item["end"]
    event = map_event(item, zone=ZONE)
    assert event.ends_at == event.starts_at


@pytest.mark.parametrize(
    ("start", "expected"),
    [
        ({"dateTime": "2031-04-01T09:00:00Z"}, datetime(2031, 4, 1, 9)),
        # The offset wins over the named zone.
        (
            {"dateTime": "2031-04-01T09:00:00+02:00", "timeZone": "Asia/Tokyo"},
            datetime(2031, 4, 1, 7),
        ),
        (
            {"dateTime": "2031-04-01T09:00:00", "timeZone": "Asia/Tokyo"},
            datetime(2031, 4, 1, 0),
        ),
        # No zone, and zones Python doesn't know, are read in the owner's (+13).
        ({"dateTime": "2031-04-01T09:00:00"}, datetime(2031, 3, 31, 20)),
        (
            {"dateTime": "2031-04-01T09:00:00", "timeZone": "Invented Standard Time"},
            datetime(2031, 3, 31, 20),
        ),
        (
            {"dateTime": "2031-04-01T09:00:00", "timeZone": "../x"},
            datetime(2031, 3, 31, 20),
        ),
        (
            {"dateTime": "2031-04-01T09:00:00", "timeZone": 5},
            datetime(2031, 3, 31, 20),
        ),
    ],
)
def test_awkward_times(start: dict, expected: datetime) -> None:
    assert _mapped(start=start, end={}).starts_at == expected.replace(tzinfo=UTC)


@pytest.mark.parametrize(
    ("fields", "shows_as"),
    [
        ({}, "busy"),
        ({"transparency": "opaque"}, "busy"),
        ({"transparency": "transparent"}, "free"),
    ],
)
def test_busy_or_free(fields: dict, shows_as: str) -> None:
    assert _mapped(**fields).shows_as == shows_as


@pytest.mark.parametrize("event_type", ["birthday", "focusTime", "outOfOffice"])
@pytest.mark.parametrize(
    ("transparency", "shows_as"), [("opaque", "busy"), ("transparent", "free")]
)
def test_special_types_are_ordinary_events(
    event_type: str, transparency: str, shows_as: str
) -> None:
    event = _mapped(eventType=event_type, transparency=transparency)
    assert (event.title, event.shows_as) == ("Kite club", shows_as)


@pytest.mark.parametrize(
    "item",
    [
        _item(status="cancelled"),
        {"id": "evt-1", "status": "cancelled"},
        _item(eventType="workingLocation"),
        _item(attendees=[{"self": True, "responseStatus": "declined"}]),
    ],
)
def test_dropped_items(item: dict) -> None:
    assert map_event(item, zone=ZONE) is None


@pytest.mark.parametrize("status", ["confirmed", "tentative"])
def test_other_statuses_are_kept(status: str) -> None:
    assert _mapped(status=status).response == "none"


@pytest.mark.parametrize(
    ("answer", "response"),
    [
        ("accepted", "accepted"),
        ("tentative", "tentative"),
        ("needsAction", "needs_action"),
    ],
)
def test_the_owners_own_entry_gives_the_response(answer: str, response: str) -> None:
    attendees = [
        {"email": "pat@example.test", "responseStatus": "declined"},
        {"self": True, "responseStatus": answer},
    ]
    assert _mapped(attendees=attendees).response == response


def test_other_peoples_entries_give_no_response() -> None:
    attendees = [{"email": "pat@example.test", "responseStatus": "declined"}]
    assert _mapped(attendees=attendees).response == "none"


def test_a_missing_summary_gives_an_empty_title() -> None:
    item = _item()
    del item["summary"]
    assert map_event(item, zone=ZONE).title == ""


def test_text_is_repaired() -> None:
    event = _mapped(
        summary="a\x00" + "b" * 400,
        location="c\x1b" + "d" * 400,
        description="e\x07\n" + "f" * 5000,
    )
    assert event.title == "a" + "b" * 299
    assert event.location == "c" + "d" * 299
    assert event.description == "e\n" + "f" * 3998


@pytest.mark.parametrize(
    "item",
    [
        None,
        "Kite club",
        [],
        _item(id=""),
        _item(id=7),
        {key: value for key, value in _item().items() if key != "id"},
        {key: value for key, value in _item().items() if key != "start"},
        _item(start=None),
        _item(start={}),
        _item(start={"dateTime": "soon"}),
        _item(start={"dateTime": "2031-04-01"}),
        _item(start={"dateTime": 9}),
        _item(start={"date": "2031-02-30"}, end={}),
        _item(start={"date": "9999-12-31"}, end={}),
        _item(start={"date": "2031-04-01", "dateTime": "2031-04-01T09:00:00Z"}),
        _item(start={"date": "2031-04-01"}),
        _item(end={"date": "2031-04-02"}),
        _item(end="later"),
        _item(end={"dateTime": "later"}),
        _item(start={"dateTime": "0001-01-01T00:00:00+13:00"}, end={}),
        _item(summary=None),
        _item(summary=["Kite club"]),
        _item(location=3),
        _item(description={}),
        _item(recurringEventId=3),
        _item(iCalUID=3),
        _item(attendees={}),
        _item(attendees=["pat@example.test"]),
        _item(attendees=[{"self": True}]),
        _item(attendees=[{"self": True, "responseStatus": "maybe"}]),
        _item(attendees=[{"self": True, "responseStatus": ["accepted"]}]),
    ],
)
def test_an_unreadable_item_is_reported_without_its_text(item: object) -> None:
    with pytest.raises(UnreadableItem) as caught:
        map_event(item, zone=ZONE)
    assert str(caught.value) == "a Google Calendar item can't be read"
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None


def test_a_calendar_entry_gives_its_id_and_name() -> None:
    entry = {"id": "cal-1@example.test", "summary": "Kites", "accessRole": "reader"}
    assert map_calendar(entry) == CalendarEntry("cal-1@example.test", "Kites")


def test_the_owners_own_name_for_a_calendar_wins() -> None:
    entry = {"id": "cal-1", "summary": "Kites", "summaryOverride": "My kites"}
    assert map_calendar(entry).name == "My kites"


def test_a_calendar_name_is_repaired_and_may_be_empty() -> None:
    assert map_calendar({"id": "c", "summary": "a\x00" + "b" * 400}).name == (
        "a" + "b" * 299
    )
    assert map_calendar({"id": "c"}).name == ""


@pytest.mark.parametrize(
    "entry",
    [None, {}, {"id": ""}, {"id": 4}, {"summary": "Kites"}, {"id": "c", "summary": 4}],
)
def test_an_unreadable_calendar_entry_is_reported(entry: object) -> None:
    with pytest.raises(UnreadableItem) as caught:
        map_calendar(entry)
    assert caught.value.__context__ is None
