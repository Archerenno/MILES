"""The iCloud normaliser. All calendar text here is invented."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from miles.calendar.icloud.parse import UnreadableCalendarText, parse_events
from miles.calendar.model import PulledEvent, Window

ZONE = ZoneInfo("Pacific/Auckland")  # +13 until 6 April 2031, then +12
WINDOW = Window(start=date(2031, 3, 1), end=date(2031, 6, 1))
ME = "owner@example.com"


def vevent(*lines: str, uid: str | None = "u1") -> str:
    head = [] if uid is None else [f"UID:{uid}"]
    return "\r\n".join(["BEGIN:VEVENT", *head, *lines, "END:VEVENT", ""])


def vcalendar(*parts: str) -> str:
    return (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//invented//EN\r\n"
        + "".join(parts)
        + "END:VCALENDAR\r\n"
    )


def vtimezone(name: str, offset: str) -> str:
    return "\r\n".join(
        [
            "BEGIN:VTIMEZONE",
            f"TZID:{name}",
            "BEGIN:STANDARD",
            "DTSTART:19700101T000000",
            f"TZOFFSETFROM:{offset}",
            f"TZOFFSETTO:{offset}",
            "END:STANDARD",
            "END:VTIMEZONE",
            "",
        ]
    )


def parse(*parts: str, window: Window = WINDOW, zone=ZONE) -> list[PulledEvent]:
    events = parse_events(vcalendar(*parts), window=window, apple_id=ME, zone=zone)
    for event in events:
        for moment in (event.starts_at, event.ends_at):
            assert moment is None or moment.utcoffset() == timedelta(0)
    return sorted(events, key=lambda e: str(e.starts_at or e.start_date))


def one(*lines: str, **kwargs) -> PulledEvent:
    [event] = parse(vevent(*lines), **kwargs)
    return event


def utc(month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(2031, month, day, hour, minute, tzinfo=UTC)


def starts(events: list[PulledEvent]) -> list[datetime]:
    return [event.starts_at for event in events]


AKL = ";TZID=Pacific/Auckland"


def weekly(*extra: str) -> str:
    return vevent(
        f"DTSTART{AKL}:20310327T090000",
        f"DTEND{AKL}:20310327T100000",
        "RRULE:FREQ=WEEKLY;COUNT=4",
        *extra,
    )


def test_a_single_event_is_mapped() -> None:
    event = one(
        f"DTSTART{AKL}:20310401T090000",
        f"DTEND{AKL}:20310401T103000",
        "SUMMARY:Invented title",
        "LOCATION:Invented place",
        "DESCRIPTION:Line one\\nLine two",
    )
    assert event == PulledEvent(
        external_key="u1",
        series_key=None,
        ical_uid="u1",
        title="Invented title",
        location="Invented place",
        description="Line one\nLine two",
        all_day=False,
        starts_at=utc(3, 31, 20),
        ends_at=utc(3, 31, 21, 30),
        shows_as="busy",
        response="none",
    )


def test_text_is_repaired() -> None:
    event = one(
        "DTSTART:20310401T090000Z",
        "SUMMARY:a\x07" + "t" * 400,
        "LOCATION:" + "l" * 400,
        "DESCRIPTION:" + "d" * 5000,
    )
    assert event.title == "a" + "t" * 299
    assert len(event.location) == 300
    assert len(event.description) == 4000


def test_a_weekly_event_keeps_its_wall_clock_time_over_a_clock_change() -> None:
    events = parse(weekly())
    expected = [utc(3, 26, 20), utc(4, 2, 20), utc(4, 9, 21), utc(4, 16, 21)]
    assert starts(events) == expected
    assert [e.ends_at - e.starts_at for e in events] == [timedelta(hours=1)] * 4


def test_occurrences_have_distinct_keys_and_one_series_key() -> None:
    events = parse(weekly())
    assert [e.external_key for e in events] == [
        "u1/20310326T200000Z",
        "u1/20310402T200000Z",
        "u1/20310409T210000Z",
        "u1/20310416T210000Z",
    ]
    assert {(e.series_key, e.ical_uid) for e in events} == {("u1", "u1")}


def test_a_moved_and_a_removed_occurrence() -> None:
    moved = vevent(
        f"RECURRENCE-ID{AKL}:20310410T090000",
        f"DTSTART{AKL}:20310411T140000",
        f"DTEND{AKL}:20310411T150000",
        "SUMMARY:Moved",
    )
    events = parse(weekly(f"EXDATE{AKL}:20310403T090000"), moved)
    assert starts(events) == [utc(3, 26, 20), utc(4, 11, 2), utc(4, 16, 21)]
    assert events[1].title == "Moved"
    assert events[1].external_key == "u1/20310409T210000Z"


def test_floating_exception_times_are_read_in_the_owners_zone() -> None:
    master = vevent(
        "DTSTART;TZID=Europe/Berlin:20310401T090000",
        "DTEND;TZID=Europe/Berlin:20310401T100000",
        "RRULE:FREQ=DAILY;COUNT=3",
        "EXDATE:20310402T200000",  # 09:00 in Berlin, written in the owner's zone
    )
    moved = vevent(
        "RECURRENCE-ID:20310403T200000",
        "DTSTART:20310403T230000",
        "DTEND:20310404T000000",
    )
    events = parse(master, moved)
    assert starts(events) == [utc(4, 1, 7), utc(4, 3, 10)]
    assert events[1].ends_at == utc(4, 3, 11)
    assert events[1].external_key == "u1/20310403T070000Z"


@pytest.mark.parametrize("zone", [ZONE, None])
def test_zoned_exception_times_in_a_floating_series(zone) -> None:
    exact = datetime(2031, 4, 2, 9).astimezone(UTC) if zone is None else utc(4, 1, 20)
    events = parse(
        vevent(
            "DTSTART:20310401T090000",
            "RRULE:FREQ=DAILY;COUNT=3",
            f"EXDATE:{exact:%Y%m%dT%H%M%SZ}",
        ),
        zone=zone,
    )
    assert [e.external_key[-16:] for e in events] == [
        f"{datetime(2031, 4, day, 9).astimezone(zone).astimezone(UTC):%Y%m%dT%H%M%SZ}"
        for day in (1, 3)
    ]


def test_a_utc_until_in_an_unknown_zone_keeps_the_last_occurrence() -> None:
    events = parse(
        vevent(
            "DTSTART;TZID=Invented Standard Time:20310401T090000",
            "RRULE:FREQ=WEEKLY;UNTIL=20310414T210000Z",  # 09:00 on 15 April
        )
    )
    assert starts(events) == [utc(3, 31, 20), utc(4, 7, 21), utc(4, 14, 21)]


@pytest.mark.parametrize("zone", [ZONE, None])
def test_a_utc_until_in_a_floating_series_keeps_the_last_occurrence(zone) -> None:
    last = datetime(2031, 4, 15, 9).astimezone(zone).astimezone(UTC)
    events = parse(
        vevent(
            "DTSTART:20310401T090000",
            f"RRULE:FREQ=WEEKLY;UNTIL={last:%Y%m%dT%H%M%SZ}",
        ),
        zone=zone,
    )
    assert starts(events) == [
        datetime(2031, 4, day, 9).astimezone(zone).astimezone(UTC) for day in (1, 8, 15)
    ]


def test_an_endless_repeat_stays_inside_the_window() -> None:
    events = parse(vevent("DTSTART:20200101T090000", "RRULE:FREQ=DAILY"))
    assert len(events) == (WINDOW.end - WINDOW.start).days
    assert events[0].starts_at == utc(2, 28, 20)
    assert events[-1].starts_at == utc(5, 30, 21)


@pytest.mark.parametrize(
    ("start", "end", "inside"),
    [
        ("20310228T230000", "20310301T000000", False),  # ends as it opens
        ("20310228T230000", "20310301T000100", True),
        ("20310301T000000", "20310301T000000", True),  # no length, first instant
        ("20310531T235900", "20310601T010000", True),
        ("20310601T000000", "20310601T010000", False),
    ],
)
def test_the_windows_edges_are_local_midnights(start, end, inside) -> None:
    assert len(parse(vevent(f"DTSTART:{start}", f"DTEND:{end}"))) == inside


@pytest.mark.parametrize(
    ("start", "end", "inside"),
    [
        ("20310227", "20310301", False),
        ("20310228", "20310302", True),
        ("20310531", "20310601", True),
        ("20310601", "20310602", False),
    ],
)
def test_the_windows_edges_for_all_day_events(start, end, inside) -> None:
    lines = (f"DTSTART;VALUE=DATE:{start}", f"DTEND;VALUE=DATE:{end}")
    assert len(parse(vevent(*lines))) == inside


def test_an_all_day_event_has_an_exclusive_end() -> None:
    event = one("DTSTART;VALUE=DATE:20310401", "DTEND;VALUE=DATE:20310403")
    assert (event.all_day, event.start_date, event.end_date) == (
        True,
        date(2031, 4, 1),
        date(2031, 4, 3),
    )
    assert (event.starts_at, event.ends_at) == (None, None)


def test_repeating_all_day_keys_are_dates() -> None:
    events = parse(vevent("DTSTART;VALUE=DATE:20310401", "RRULE:FREQ=DAILY;COUNT=2"))
    assert [e.external_key for e in events] == ["u1/20310401", "u1/20310402"]
    assert [e.end_date for e in events] == [date(2031, 4, 2), date(2031, 4, 3)]


@pytest.mark.parametrize(
    "end",
    [
        [],
        ["DTEND;VALUE=DATE:20310401"],
        ["DTEND;VALUE=DATE:20310330"],
        ["DTEND:20310405T100000"],
        ["DTEND:nonsense"],
        ["DURATION:-P2D"],
    ],
)
def test_a_missing_or_bad_all_day_end_is_one_day(end) -> None:
    event = one("DTSTART;VALUE=DATE:20310401", *end)
    assert (event.start_date, event.end_date) == (date(2031, 4, 1), date(2031, 4, 2))


@pytest.mark.parametrize(
    "end",
    [
        [],
        ["DTEND:20310401T080000"],
        ["DTEND;VALUE=DATE:20310403"],
        ["DTEND:nonsense"],
        ["DURATION:-PT1H"],
        ["DURATION:nonsense"],
    ],
)
def test_a_missing_or_bad_timed_end_is_the_start(end) -> None:
    event = one("DTSTART:20310401T090000", *end)
    assert event.starts_at == event.ends_at == utc(3, 31, 20)


def test_a_duration_gives_the_end() -> None:
    event = one("DTSTART:20310401T090000", "DURATION:PT90M")
    assert event.ends_at - event.starts_at == timedelta(minutes=90)


# The clocks go back at 03:00 on 6 April 2031, so 01:00 that day is at 12:00 UTC
# on the 5th and three elapsed hours later is 15:00.
@pytest.mark.parametrize("tzid", [AKL, ""], ids=["zoned", "floating"])
def test_a_durations_hours_are_elapsed_time_over_a_clock_change(tzid) -> None:
    event = one(f"DTSTART{tzid}:20310406T010000", "DURATION:PT3H")
    assert event.starts_at == utc(4, 5, 12)
    assert event.ends_at == utc(4, 5, 15)


@pytest.mark.parametrize("tzid", [AKL, ""], ids=["zoned", "floating"])
@pytest.mark.parametrize(
    "duration, ends",
    [("P1D", utc(4, 5, 21)), ("P1DT1H", utc(4, 5, 22))],
)
def test_a_durations_days_keep_the_wall_clock_time(tzid, duration, ends) -> None:
    event = one(f"DTSTART{tzid}:20310405T090000", f"DURATION:{duration}")
    assert event.starts_at == utc(4, 4, 20)
    assert event.ends_at == ends


@pytest.mark.parametrize("tzid", [AKL, ""], ids=["zoned", "floating"])
def test_each_repeat_takes_its_duration_from_its_own_start(tzid) -> None:
    events = parse(
        vevent(
            f"DTSTART{tzid}:20310330T010000",
            "DURATION:PT3H",
            "RRULE:FREQ=WEEKLY;COUNT=3",
        )
    )
    assert [e.ends_at - e.starts_at for e in events] == [timedelta(hours=3)] * 3
    assert events[1].ends_at == utc(4, 5, 15)


def test_an_added_period_keeps_its_own_end() -> None:
    events = parse(
        vevent(
            f"DTSTART{AKL}:20310401T090000",
            "DURATION:PT1H",
            f"RDATE;VALUE=PERIOD{AKL}:20310402T090000/20310402T110000",
        )
    )
    assert [e.ends_at - e.starts_at for e in events] == [
        timedelta(hours=1),
        timedelta(hours=2),
    ]


def test_a_duration_the_file_cannot_forge() -> None:
    event = one(
        "DTSTART:20310406T010000",
        "DTEND:20310406T040000",
        "X-MILES-DURATION:0,10800",
    )
    assert event.ends_at == utc(4, 5, 16)


def test_an_end_in_a_time_the_clocks_skip_is_not_before_the_start() -> None:
    # 02:30 is skipped on 28 September and lands after 03:10.
    window = Window(start=date(2031, 9, 1), end=date(2031, 10, 1))
    event = one("DTSTART:20310928T023000", "DTEND:20310928T031000", window=window)
    assert event.ends_at == event.starts_at


def test_a_repeat_landing_on_skipped_times_never_ends_before_it_starts() -> None:
    window = Window(start=date(2031, 9, 1), end=date(2031, 10, 1))
    events = parse(
        vevent(
            "DTSTART:20310921T023000",
            "DTEND:20310921T031000",
            "RRULE:FREQ=WEEKLY;COUNT=2",
        ),
        window=window,
    )
    assert [e.ends_at - e.starts_at for e in events] == [
        timedelta(minutes=40),
        timedelta(0),
    ]


def test_a_floating_time_is_read_in_the_owners_zone() -> None:
    assert one("DTSTART:20310401T090000").starts_at == utc(3, 31, 20)
    computer = one("DTSTART:20310401T090000", zone=None)
    assert computer.starts_at == datetime(2031, 4, 1, 9).astimezone(UTC)


def test_an_unknown_zone_with_no_definition_is_the_owners() -> None:
    event = one("DTSTART;TZID=Invented Standard Time:20310401T090000")
    assert event.starts_at == utc(3, 31, 20)


def test_an_unknown_zone_uses_the_files_definition_and_only_that_files() -> None:
    lines = vevent("DTSTART;TZID=Custom Zone:20310401T090000")

    def start(*parts: str) -> datetime:
        return parse(*parts)[0].starts_at

    assert start(vtimezone("Custom Zone", "+0300"), lines) == utc(4, 1, 6)
    assert start(vtimezone("Custom Zone", "+0500"), lines) == utc(4, 1, 4)
    assert start(lines) == utc(3, 31, 20)


@pytest.mark.parametrize("start", ["DTSTART", "DTSTART;TZID=Invented Standard Time"])
def test_the_calendars_own_default_zone_is_ignored(start) -> None:
    events = parse(
        "X-WR-TIMEZONE:Europe/Berlin\r\n",
        vevent(f"{start}:20310401T090000", "RRULE:FREQ=DAILY;COUNT=2"),
    )
    assert starts(events) == [utc(3, 31, 20), utc(4, 1, 20)]


@pytest.mark.parametrize(
    "rule",
    [
        "freq=daily;interval=1;count=2",
        "FREQ=DAILY;;COUNT=2;",
        "FREQ=DAILY;CO\r\n UNT=2",
    ],
)
def test_harmless_variations_of_a_repeat_rule_are_read(rule) -> None:
    events = parse(vevent("DTSTART:20310401T090000", f"RRULE:{rule}"))
    assert starts(events) == [utc(3, 31, 20), utc(4, 1, 20)]


@pytest.mark.parametrize("interval", ["0", "-1", "1,0"])
def test_a_zone_definition_with_a_bad_interval_is_unreadable(interval) -> None:
    zone = vtimezone("Custom Zone", "+0300").replace(
        "END:STANDARD",
        f"RRULE:FREQ=YEARLY;INTERVAL={interval}\r\nEND:STANDARD",
    )
    with pytest.raises(UnreadableCalendarText):
        parse(zone, vevent("DTSTART;TZID=Custom Zone:20310401T090000"))


@pytest.mark.parametrize(
    ("line", "shows_as"),
    [("TRANSP:TRANSPARENT", "free"), ("TRANSP:OPAQUE", "busy")],
)
def test_transparency(line, shows_as) -> None:
    assert one("DTSTART:20310401T090000", line).shows_as == shows_as


def test_a_cancelled_event_and_a_cancelled_occurrence_are_dropped() -> None:
    assert parse(vevent("DTSTART:20310401T090000", "STATUS:CANCELLED")) == []
    cancelled = vevent(
        f"RECURRENCE-ID{AKL}:20310403T090000",
        f"DTSTART{AKL}:20310403T090000",
        "STATUS:CANCELLED",
    )
    events = parse(weekly(), cancelled)
    assert starts(events) == [utc(3, 26, 20), utc(4, 9, 21), utc(4, 16, 21)]


@pytest.mark.parametrize(
    ("params", "response"),
    [
        (";PARTSTAT=ACCEPTED", "accepted"),
        (";PARTSTAT=TENTATIVE", "tentative"),
        (";PARTSTAT=NEEDS-ACTION", "needs_action"),
        (";PARTSTAT=DELEGATED", "needs_action"),
        ("", "needs_action"),
    ],
)
def test_the_owners_answer(params, response) -> None:
    event = one(
        "DTSTART:20310401T090000",
        "ATTENDEE;PARTSTAT=DECLINED:mailto:other@example.com",
        f"ATTENDEE{params}:MAILTO:Owner@Example.COM",
    )
    assert event.response == response


def test_a_declined_invite_is_dropped() -> None:
    lines = ("DTSTART:20310401T090000", f"ATTENDEE;PARTSTAT=DECLINED:mailto:{ME}")
    assert parse(vevent(*lines)) == []


def test_other_attendees_give_none() -> None:
    event = one(
        "DTSTART:20310401T090000",
        "ATTENDEE;PARTSTAT=DECLINED:mailto:other@example.com",
    )
    assert event.response == "none"


def test_an_occurrence_without_its_series_is_still_one() -> None:
    event = one(
        "RECURRENCE-ID:20310401T090000Z",
        "DTSTART:20310402T090000Z",
    )
    assert (event.series_key, event.external_key) == ("u1", "u1/20310401T090000Z")


def test_tasks_are_not_read() -> None:
    task = "BEGIN:VTODO\r\nUID:t1\r\nDTSTART:20310401T090000\r\nEND:VTODO\r\n"
    assert parse(task) == []


GOOD = vevent("DTSTART:20310401T090000", "SUMMARY:Secret title", uid="ok")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "garbage",
        "<html></html>",
        vevent("DTSTART:20310401T090000"),
        vcalendar(GOOD)[:-20],
        vcalendar(GOOD, vevent("DTSTART:nonsense")),
        vcalendar(vevent("SUMMARY:no start")),
        vcalendar(vevent("DTSTART:20310401T090000", uid=None)),
        vcalendar(vevent("DTSTART:20310401T090000", uid="")),
        vcalendar(vevent("DTSTART:20310401T090000", "RRULE:FREQ=NOPE")),
        vcalendar(vevent("DTSTART:20310401T090000", "RRULE:nonsense")),
        vcalendar(vevent("DTSTART:20310401T090000", "RRULE:FREQ")),
        vcalendar(vevent("DTSTART:20310401T090000", "RRULE:")),
        vcalendar(vevent("DTSTART:20310401T090000", "RRULE:INTERVAL=2")),
        vcalendar(vevent("DTSTART:20310401T090000", "RRULE:FREQ=WEEKLY COUNT=3")),
        vcalendar(vevent("DTSTART:20310401T090000", "RRULE:FREQ=WEEKLY;nonsense")),
        vcalendar(vevent("DTSTART:20310401T090000", "RRULE:FREQ=WEEKLY;=3")),
        vcalendar(vevent("DTSTART:20310401T090000", "RRULE:FREQ=WEEKLY;BYDAY=")),
        vcalendar(vevent("DTSTART:20310401T090000", "rrule;X-A=b:nonsense")),
        vcalendar(vevent("DTSTART:20310401T090000", "RRULE:FREQ=DAILY;INTERVAL=0")),
        vcalendar(vevent("DTSTART:20310401T090000", "RRULE:FREQ=DAILY;INTERVAL=-1")),
        vcalendar(vevent("DTSTART:20310401T090000", "EXDATE:nonsense")),
        vcalendar(vevent("DTSTART:20310401T090000", "RDATE:nonsense")),
        vcalendar(vevent("DTSTART:20310401T090000", "RECURRENCE-ID:nonsense")),
    ],
)
def test_unreadable_text_is_reported_without_its_contents(text) -> None:
    with pytest.raises(UnreadableCalendarText) as caught:
        parse_events(text, window=WINDOW, apple_id=ME, zone=ZONE)
    assert str(caught.value) == "calendar text can't be read"
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None


@pytest.mark.parametrize(
    "rule",
    [
        # Counted, so that reading one by mistake fails here instead of hanging.
        "FREQ=SECONDLY;COUNT=2",
        "freq=minutely;count=2",
        "FREQ=DAILY;BYSECOND=1,2;COUNT=2",
        "FREQ=DAILY;BYMINUTE=0,30;COUNT=2",
    ],
)
def test_a_very_dense_repeat_rule_is_unreadable(rule) -> None:
    with pytest.raises(UnreadableCalendarText):
        parse(vevent("DTSTART:20310310T090000Z", f"RRULE:{rule}"))


def test_an_hourly_rule_with_one_minute_is_read() -> None:
    rule = "RRULE:FREQ=HOURLY;BYMINUTE=15;BYSECOND=0;COUNT=3"

    assert len(parse(vevent("DTSTART:20310310T091500Z", rule))) == 3
