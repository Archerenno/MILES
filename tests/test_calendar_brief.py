"""Tests for the calendar brief (invented data only).

The zone is Pacific/Auckland, and "now" is 09:00 on Wednesday 2 April 2031.
"""

import logging
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from itertools import count
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import Engine
from sqlmodel import Session

from fake_calendar import FakeCalendarProvider
from miles.calendar.brief import MAX_BRIEF_CHARS, Brief, Sight, calendar_brief
from miles.calendar.model import ProviderError, PulledCalendar, PulledEvent
from miles.calendar.service import CalendarService, build_calendar_service
from miles.config import Settings
from miles.db import base
from miles.db.calendar import Calendar, CalendarEvent, CalendarSource
from miles.db.migrate import migrate_to_head

ZONE = ZoneInfo("Pacific/Auckland")
NOW = datetime(2031, 4, 1, 20, tzinfo=UTC)
TODAY = date(2031, 4, 2)
TOMORROW = date(2031, 4, 3)
TODAY_LABEL = "Today, Wednesday 2 April"
TOMORROW_LABEL = "Tomorrow, Thursday 3 April"

_keys = count()


@pytest.fixture(autouse=True)
def at_now(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: NOW)


@pytest.fixture
def session(settings: Settings, engine: Engine) -> Iterator[Session]:
    migrate_to_head(settings)
    with Session(engine) as session:
        yield session


@pytest.fixture
def providers() -> dict[str, FakeCalendarProvider]:
    return {name: FakeCalendarProvider(name) for name in ("google", "icloud")}


@pytest.fixture
def service(
    settings: Settings, engine: Engine, providers: dict[str, FakeCalendarProvider]
) -> CalendarService:
    """Both sources configured."""
    return build_calendar_service(settings, engine, list(providers.values()))


def _source(session: Session, source: str = "icloud", **overrides: Any) -> None:
    values: dict[str, Any] = {
        "source": source,
        "last_attempt_at": NOW - timedelta(minutes=5),
        "last_success_at": NOW - timedelta(minutes=5),
        "last_outcome": "ok",
        "covered_start": date(2031, 3, 1),
        "covered_end": date(2031, 10, 1),
    }
    session.add(CalendarSource(**(values | overrides)))
    session.commit()


def _calendar(session: Session, source: str = "icloud", name: str = "Home") -> int:
    row = Calendar(
        source=source,
        workspace="personal" if source == "icloud" else "work",
        external_id=f"{source}-{next(_keys)}",
        name=name,
    )
    session.add(row)
    session.commit()
    return row.id


def _add(session: Session, calendar_id: int, title: str, **values: Any) -> None:
    defaults: dict[str, Any] = {
        "calendar_id": calendar_id,
        "external_key": f"key-{next(_keys)}",
        "title": title,
        "shows_as": "busy",
        "response": "none",
        "all_day": False,
    }
    session.add(CalendarEvent(**(defaults | values)))
    session.commit()


def _timed(
    session: Session,
    calendar_id: int,
    title: str,
    hour: int = 10,
    day: date = TODAY,
    **values: Any,
) -> None:
    start = datetime(day.year, day.month, day.day, hour, tzinfo=ZONE)
    _add(
        session,
        calendar_id,
        title,
        starts_at=start.astimezone(UTC),
        ends_at=(start + timedelta(hours=1)).astimezone(UTC),
        **values,
    )


def _brief(session: Session, service: CalendarService) -> Brief:
    return calendar_brief(session, service, zone=ZONE)


def _texts(brief: Brief) -> list[str]:
    return [text for _, text in brief.sections]


def _size(brief: Brief) -> int:
    return sum(len(label) + len(text) for label, text in brief.sections)


def test_a_covered_day_with_no_events_says_so(
    session: Session, service: CalendarService
) -> None:
    _source(session)
    _source(session, "google")

    brief = _brief(session, service)

    assert brief.sections == (
        (TODAY_LABEL, "No events."),
        (TOMORROW_LABEL, "No events."),
    )
    assert brief.sight == Sight(
        days=(TODAY, TOMORROW), as_of=NOW - timedelta(minutes=5)
    )


def test_each_event_is_one_line_with_its_fields(
    session: Session, service: CalendarService
) -> None:
    _source(session)
    _source(session, "google")
    home = _calendar(session)
    work = _calendar(session, "google", "Team")
    _add(
        session,
        home,
        "Holiday",
        all_day=True,
        start_date=TODAY,
        end_date=TOMORROW,
    )
    _timed(session, work, "Review", 9, location="Room 2", description="Bring notes")
    _timed(session, home, "Gym", 12, shows_as="free", response="accepted")
    _timed(session, home, "Lunch", 13, response="tentative")
    _timed(session, home, "Call", 14, response="needs_action")
    _timed(session, home, "", 15, day=TOMORROW)

    assert _texts(_brief(session, service)) == [
        "all day | Holiday | calendar Home (personal)\n"
        "09:00-10:00 | Review | at Room 2 | calendar Team (work)"
        " | description: Bring notes\n"
        "12:00-13:00 | Gym | calendar Home (personal) | free\n"
        "13:00-14:00 | Lunch | calendar Home (personal) | tentative\n"
        "14:00-15:00 | Call | calendar Home (personal) | needs action",
        "15:00-16:00 | (no title) | calendar Home (personal)",
    ]


def test_an_event_spanning_both_days_is_in_both_with_its_dates(
    session: Session, service: CalendarService
) -> None:
    _source(session)
    _add(
        session,
        _calendar(session),
        "Night shift",
        starts_at=datetime(2031, 4, 2, 22, tzinfo=ZONE).astimezone(UTC),
        ends_at=datetime(2031, 4, 3, 2, tzinfo=ZONE).astimezone(UTC),
    )

    line = "2 April 22:00 to 3 April 02:00 | Night shift | calendar Home (personal)"
    assert _texts(_brief(session, service)) == [line, line]


@pytest.mark.parametrize(
    "brk", ["\n", "\r\n", "\t", "\x0b", "\x0c", "\x85", "\u2028", "\u2029", "\x00"]
)
def test_no_field_can_start_a_new_line(
    session: Session, service: CalendarService, brk: str
) -> None:
    _source(session)
    fake = f"a{brk}08:00-09:00 | Invented order{brk}"
    _timed(
        session,
        _calendar(session, name=fake),
        fake,
        location=fake,
        description=fake,
    )

    (text, _) = _texts(_brief(session, service))

    flat = "a 08:00-09:00 | Invented order "
    assert text == (
        f"10:00-11:00 | {flat} | at {flat} | calendar {flat} (personal)"
        f" | description: {flat}"
    )


def test_nothing_configured_is_unseen_even_with_stored_events(
    session: Session, settings: Settings, engine: Engine
) -> None:
    _source(session)
    _timed(session, _calendar(session), "Old")
    service = build_calendar_service(settings, engine)

    assert _brief(session, service) == Brief()


def test_a_source_never_pulled_is_unseen(
    session: Session, service: CalendarService
) -> None:
    assert _brief(session, service) == Brief()


@pytest.mark.parametrize("category", ["auth_failed", "unreachable"])
def test_a_failed_first_pull_is_unseen(
    session: Session,
    service: CalendarService,
    providers: dict[str, FakeCalendarProvider],
    category: Any,
) -> None:
    for provider in providers.values():
        provider.queue(ProviderError(category, "InventedError"))
    assert service.refresh()
    assert service.wait(5)

    assert _brief(session, service) == Brief()


@pytest.mark.parametrize(
    ("start", "end", "days"),
    [
        (date(2031, 3, 1), TODAY, ()),
        (TOMORROW, date(2031, 5, 1), ()),
        (TODAY, TOMORROW, (TODAY,)),
        (date(2031, 3, 1), date(2031, 4, 4), (TODAY, TOMORROW)),
    ],
    ids=["ends today", "starts tomorrow", "today only", "ends after tomorrow"],
)
def test_only_days_inside_the_covered_range_are_seen(
    session: Session,
    service: CalendarService,
    start: date,
    end: date,
    days: tuple[date, ...],
) -> None:
    _source(session, covered_start=start, covered_end=end)
    calendar = _calendar(session)
    _timed(session, calendar, "Today thing")
    _timed(session, calendar, "Tomorrow thing", day=TOMORROW)

    brief = _brief(session, service)

    assert brief.sight.days == days
    assert [label for label, _ in brief.sections] == [
        TODAY_LABEL,
        TOMORROW_LABEL,
    ][: len(days)]
    if not days:
        assert brief == Brief()


def test_a_source_that_is_not_configured_is_ignored(
    session: Session,
    settings: Settings,
    engine: Engine,
    providers: dict[str, FakeCalendarProvider],
) -> None:
    service = build_calendar_service(settings, engine, [providers["icloud"]])
    _source(session)
    _source(
        session,
        "google",
        last_success_at=NOW - timedelta(days=9),
        last_outcome="auth_failed",
    )
    _timed(session, _calendar(session, "google", "Team"), "Left over")

    brief = _brief(session, service)

    assert _texts(brief) == ["No events.", "No events."]
    assert brief.sight.incomplete is False
    assert brief.sight.as_of == NOW - timedelta(minutes=5)


@pytest.mark.parametrize(
    "outcome",
    [
        None,
        "needs_sign_in",
        "partial",
        "auth_failed",
        "unreachable",
        "rejected",
        "storage_failed",
    ],
)
def test_any_other_state_but_ok_makes_the_sight_incomplete(
    session: Session, service: CalendarService, outcome: str | None
) -> None:
    _source(session)
    _source(
        session,
        "google",
        last_outcome=outcome,
        last_success_at=None,
        covered_start=None,
        covered_end=None,
    )

    brief = _brief(session, service)

    assert brief.sight.incomplete is True
    assert brief.sight.days == (TODAY, TOMORROW)


def test_events_of_an_earlier_pull_still_count_after_a_failed_one(
    session: Session,
    service: CalendarService,
    providers: dict[str, FakeCalendarProvider],
) -> None:
    event = PulledEvent(
        external_key="one",
        title="Kept",
        all_day=True,
        start_date=TODAY,
        end_date=TOMORROW,
        shows_as="busy",
        response="none",
    )
    providers["icloud"].queue(
        [PulledCalendar(external_id="c", name="Home", complete=True, events=(event,))],
        ProviderError("unreachable", "InventedError"),
    )
    for _ in range(2):
        assert service.refresh()
        assert service.wait(5)

    brief = _brief(session, service)

    assert _texts(brief)[0] == "all day | Kept | calendar Home (personal)"
    assert brief.sight.incomplete is True
    assert brief.sight.as_of == NOW


@pytest.mark.parametrize("older", ["google", "icloud"])
def test_as_of_is_the_oldest_success_among_the_covering_sources(
    session: Session, service: CalendarService, older: str
) -> None:
    for source in ("google", "icloud"):
        age = timedelta(hours=3 if source == older else 1)
        _source(session, source, last_success_at=NOW - age)

    assert _brief(session, service).sight.as_of == NOW - timedelta(hours=3)


def test_as_of_ignores_a_source_that_covers_neither_day(
    session: Session, service: CalendarService
) -> None:
    _source(session)
    _source(
        session,
        "google",
        last_success_at=NOW - timedelta(days=300),
        covered_end=TODAY,
    )

    assert _brief(session, service).sight.as_of == NOW - timedelta(minutes=5)


def _fill(session: Session, events: int, **values: Any) -> None:
    """``events`` events on each of the two days."""
    _source(session)
    calendar = _calendar(session)
    for day in (TODAY, TOMORROW):
        for number in range(events):
            _timed(session, calendar, f"E{number:02}", day=day, **values)


def _lengths(brief: Brief, field: str) -> set[int]:
    """How long the run of ``field``'s letter is on each line."""
    return {line.count(field) for text in _texts(brief) for line in text.split("\n")}


@pytest.mark.parametrize(
    ("events", "description", "location", "kept_description", "kept_location"),
    [
        (1, 2000, 200, 2000, 200),
        (2, 2000, 200, 300, 200),
        (10, 2000, 100, 100, 100),
        (16, 2000, 100, 0, 100),
        (24, 2000, 200, 0, 0),
    ],
    ids=["fits", "descriptions 300", "descriptions 100", "none", "no locations"],
)
def test_text_is_trimmed_one_step_at_a_time(
    session: Session,
    service: CalendarService,
    events: int,
    description: int,
    location: int,
    kept_description: int,
    kept_location: int,
) -> None:
    _fill(session, events, description="~" * description, location="^" * location)

    brief = _brief(session, service)

    assert _size(brief) <= MAX_BRIEF_CHARS
    assert _lengths(brief, "~") == {kept_description}
    assert _lengths(brief, "^") == {kept_location}
    assert [len(text.split("\n")) for text in _texts(brief)] == [events, events]


def test_events_are_dropped_from_the_end_of_tomorrow_first(
    session: Session, service: CalendarService
) -> None:
    _source(session)
    calendar = _calendar(session)
    for number in range(2):
        _timed(session, calendar, f"T{number}" + "x" * 280)
    for number in range(40):
        _timed(session, calendar, f"M{number:02}" + "x" * 280, day=TOMORROW)

    brief = _brief(session, service)
    today, tomorrow = (text.split("\n") for text in _texts(brief))

    assert _size(brief) <= MAX_BRIEF_CHARS
    assert len(today) == 2
    shown = len(tomorrow) - 1
    assert tomorrow[-1] == f"{40 - shown} more events not shown"
    assert [line.split(" | ")[1][:3] for line in tomorrow[:-1]] == [
        f"M{number:02}" for number in range(shown)
    ]
    # No more was dropped than was needed.
    assert _size(brief) + len(tomorrow[0]) + 1 > MAX_BRIEF_CHARS


def test_today_loses_events_only_once_tomorrow_has_none_left(
    session: Session, service: CalendarService
) -> None:
    _source(session)
    calendar = _calendar(session)
    for number in range(30):
        _timed(session, calendar, f"T{number:02}" + "x" * 280)
    for number in range(3):
        _timed(session, calendar, f"M{number}", day=TOMORROW)

    brief = _brief(session, service)
    today, tomorrow = _texts(brief)

    assert _size(brief) <= MAX_BRIEF_CHARS
    assert tomorrow == "3 more events not shown"
    lines = today.split("\n")
    assert lines[0].split(" | ")[1].startswith("T00")
    assert lines[-1] == f"{31 - len(lines)} more events not shown"


@pytest.mark.parametrize("over", [0, 1], ids=["at the limit", "one over"])
def test_the_limit_includes_the_labels(
    session: Session, service: CalendarService, over: int
) -> None:
    _source(session, covered_end=TOMORROW)
    rest = len("10:00-11:00 | t | calendar Home (personal) | description: ")
    exact = MAX_BRIEF_CHARS - len(TODAY_LABEL) - rest
    _timed(session, _calendar(session), "t", description="~" * (exact + over))

    brief = _brief(session, service)

    assert _lengths(brief, "~") == {300 if over else exact}
    assert _size(brief) <= MAX_BRIEF_CHARS


def test_an_oversized_calendar_name_never_raises(
    session: Session, service: CalendarService
) -> None:
    _source(session)
    _timed(session, _calendar(session, name="n" * 20000), "Huge")

    brief = _brief(session, service)

    assert _texts(brief) == ["1 more events not shown", "No events."]


def test_it_starts_no_pull_and_logs_no_event_text(
    session: Session,
    service: CalendarService,
    providers: dict[str, FakeCalendarProvider],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="miles")
    _source(session, last_success_at=NOW - timedelta(days=2))
    _timed(session, _calendar(session), "Invented secret")

    _brief(session, service)

    assert service.wait(5)
    assert [provider.windows for provider in providers.values()] == [[], []]
    assert "Invented secret" not in caplog.text
