"""Today's and tomorrow's events as short text for the chat prompt.

The result is plain values: ``miles.api`` turns them into prompt sections. Event
text is written by other people, so each event is exactly one line, and nothing
here logs it or starts a pull.
"""

import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo

from sqlmodel import Session

from miles.calendar.events import Event, list_events
from miles.calendar.service import CalendarService, SourceStatus

MAX_BRIEF_CHARS = 6000
"""Most characters the labels and texts may have together."""

# The description limit and whether locations are shown, tried in this order
# before any whole event is left out. ``None`` is the stored length.
_TRIMS: tuple[tuple[int | None, bool], ...] = (
    (None, True),
    (300, True),
    (100, True),
    (0, True),
    (0, False),
)


@dataclass(frozen=True, kw_only=True)
class Sight:
    """What MILES can see of the calendar. The default is nothing (unseen)."""

    # Those of today and tomorrow that at least one source covers.
    days: tuple[date, ...] = ()
    # Some calendars may be missing.
    incomplete: bool = False
    # The oldest last success among the covering sources, in local time.
    as_of: datetime | None = None


@dataclass(frozen=True, kw_only=True)
class Brief:
    # One (label, text) pair for each covered day.
    sections: tuple[tuple[str, str], ...] = ()
    sight: Sight = Sight()


def calendar_brief(
    session: Session, service: CalendarService, *, zone: tzinfo | None
) -> Brief:
    """The brief from the stored events. ``None`` means the computer's zone.

    With today not covered there are no sections, whatever is stored.
    """
    status = service.status(session, zone=zone)
    today = status.today
    sources = [s for s in status.sources if s.state != "not_configured"]
    covering = {
        day: [source for source in sources if _covers(source, day)]
        for day in (today, today + timedelta(days=1))
    }
    if not covering[today]:
        return Brief()
    days = tuple(day for day, found in covering.items() if found)
    configured = {source.source for source in sources}
    events = [
        [
            event
            for event in list_events(
                session, day, day + timedelta(days=1), zone=zone
            ).events
            if event.source in configured
        ]
        for day in days
    ]
    labels = [_label(day, today) for day in days]
    return Brief(
        sections=tuple(zip(labels, _fit(labels, days, events), strict=True)),
        sight=Sight(
            days=days,
            incomplete=any(source.state != "ok" for source in sources),
            as_of=min(
                source.last_success_at for day in days for source in covering[day]
            ),
        ),
    )


def _covers(source: SourceStatus, day: date) -> bool:
    """``covered_end`` is exclusive."""
    return (
        source.last_success_at is not None
        and source.covered_start is not None
        and source.covered_end is not None
        and source.covered_start <= day < source.covered_end
    )


def _label(day: date, today: date) -> str:
    name = "Today" if day == today else "Tomorrow"
    return f"{name}, {day:%A} {day.day} {day:%B}"


def _fit(
    labels: list[str], days: tuple[date, ...], events: list[list[Event]]
) -> list[str]:
    """The text of each day, trimmed until all fits in ``MAX_BRIEF_CHARS``."""
    room = MAX_BRIEF_CHARS - sum(map(len, labels))
    for description_limit, with_location in _TRIMS:
        lines = [
            [_line(event, day, description_limit, with_location) for event in on_day]
            for day, on_day in zip(days, events, strict=True)
        ]
        texts = [_text(on_day, 0) for on_day in lines]
        if sum(map(len, texts)) <= room:
            return texts
    # Whole events go from the end of the last day first.
    dropped = [0] * len(lines)
    for index in reversed(range(len(lines))):
        while lines[index] and sum(map(len, texts)) > room:
            lines[index].pop()
            dropped[index] += 1
            texts[index] = _text(lines[index], dropped[index])
    return texts


def _text(lines: list[str], dropped: int) -> str:
    if dropped:
        return "\n".join([*lines, f"{dropped} more events not shown"])
    return "\n".join(lines) or "No events."


def _line(
    event: Event, day: date, description_limit: int | None, with_location: bool
) -> str:
    calendar = f"{_flat(event.calendar_name)} ({_flat(event.workspace)})"
    parts = [_when(event, day), _flat(event.title) or "(no title)"]
    location = _flat(event.location) if with_location else ""
    if location:
        parts.append(f"at {location}")
    parts.append(f"calendar {calendar}")
    if event.shows_as == "free":
        parts.append("free")
    if event.response in ("tentative", "needs_action"):
        parts.append(event.response.replace("_", " "))
    description = _flat(event.description)[:description_limit]
    if description:
        parts.append(f"description: {description}")
    return " | ".join(parts)


def _when(event: Event, day: date) -> str:
    if event.all_day:
        return "all day"
    start, end = event.start, event.end
    if start.date() == day == end.date():
        return f"{start:%H:%M}-{end:%H:%M}"
    return f"{start.day} {start:%B} {start:%H:%M} to {end.day} {end:%B} {end:%H:%M}"


def _flat(text: str) -> str:
    """``text`` on one line: each run of breaks and controls becomes a space."""
    kept: list[str] = []
    broken = False
    for char in text:
        # Cc holds the controls; Zl and Zp are the other line breaks.
        if unicodedata.category(char) in ("Cc", "Zl", "Zp"):
            broken = True
            continue
        if broken:
            kept.append(" ")
            broken = False
        kept.append(char)
    if broken:
        kept.append(" ")
    return "".join(kept)
