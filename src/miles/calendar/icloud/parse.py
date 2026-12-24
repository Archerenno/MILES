"""iCalendar text to :class:`PulledEvent`s, with repeating events expanded.

Pure: no network and no settings. The window, the owner's zone and the Apple ID
are parameters. Nothing here logs, and the one error carries no text. Importing
it hides the one ``icalendar`` warning that quotes a calendar's text.

Times with no zone (and zone names nobody knows) are kept as naive wall-clock
times through the expansion, and read in the owner's zone at the end.
"""

import threading
import warnings
from datetime import UTC, date, datetime, time, timedelta, tzinfo

import recurring_ical_events
from icalendar import Calendar, Component
from icalendar.error import GloballyUniqueTZIDGuessed
from icalendar.parser import Contentlines
from icalendar.timezone import tzp

from miles.calendar.localtime import to_instant, to_local
from miles.calendar.model import PulledEvent, Response, Window
from miles.calendar.text import repair_description, repair_location, repair_title

_RESPONSES: dict[str, Response] = {"ACCEPTED": "accepted", "TENTATIVE": "tentative"}
_TOO_DENSE = ("SECONDLY", "MINUTELY")
# The library compares dates in each event's own zone, so the query is wider
# than the window and the exact edges are applied here.
_PADDING = timedelta(days=2)

# ``icalendar`` caches the zone definitions it reads, for the whole process.
_PARSE_LOCK = threading.Lock()

# Carries a ``DURATION`` onto each occurrence, as "days,seconds".
_DURATION = "X-MILES-DURATION"

# Python prints it to stderr with the zone name, which the invite's sender wrote.
# Set for the whole process: ``catch_warnings`` isn't safe across threads.
warnings.filterwarnings("ignore", category=GloballyUniqueTZIDGuessed)


class UnreadableCalendarText(Exception):
    """A text couldn't be read, so what it holds is unknown.

    ``cause`` is the class name of the error that stopped the reading.
    """

    def __init__(self, message: str, cause: str) -> None:
        super().__init__(message)
        self.cause = cause


def parse_events(
    text: str,
    *,
    window: Window,
    apple_id: str,
    zone: tzinfo | None,
) -> list[PulledEvent]:
    """The events of one iCalendar text that overlap ``window``.

    ``zone`` is the owner's zone (``None`` means the computer's). Raises only
    :class:`UnreadableCalendarText`.
    """
    try:
        return _parse(text, window, apple_id, zone)
    except Exception as error:
        cause = type(error).__name__
    # Raised outside the handler, so the library's error isn't kept on it.
    raise UnreadableCalendarText("calendar text can't be read", cause)


def _parse(
    text: str, window: Window, apple_id: str, zone: tzinfo | None
) -> list[PulledEvent]:
    # Before parsing, which drops the parts of a rule it can't read and can
    # itself hang on a zone definition's rule.
    _check_rules(text)
    with _PARSE_LOCK:
        tzp.use_default()  # Forgets the definitions of earlier texts.
        calendar = Calendar.from_ical(text)
    if calendar.name != "VCALENDAR":
        raise ValueError("not a calendar")

    # The library would read floating and unknown-zone times in this zone.
    calendar.pop("X-WR-TIMEZONE", None)
    repeating = _prepare(calendar.walk("VEVENT"), zone)
    query = recurring_ical_events.of(calendar, components=["VEVENT"])
    events = []
    for component in query.between(window.start - _PADDING, window.end + _PADDING):
        event = _event(component, repeating, apple_id, zone)
        if event is not None and _overlaps(event, window, zone):
            events.append(event)
    return events


def _check_rules(text: str) -> None:
    """Refuse a repeat rule that would be misread, never end or stall a pull."""
    for line in Contentlines.from_ical(text):
        if not line.upper().startswith(("RRULE:", "RRULE;")):
            continue
        names = set()
        for part in line.parts()[2].split(";"):
            if not part:  # A stray semicolon.
                continue
            name, value = part.split("=")  # Raises unless there is one "=".
            name = name.upper()
            names.add(name)
            if name == "INTERVAL" and int(value) < 1:
                raise ValueError("a repeat interval must be at least 1")
            # So dense that one invite could expand to millions of events.
            if (name == "FREQ" and value.upper() in _TOO_DENSE) or (
                name in ("BYSECOND", "BYMINUTE") and "," in value
            ):
                raise ValueError("a repeat rule is too dense")
        if "FREQ" not in names:
            raise ValueError("a repeat rule needs a frequency")


def _prepare(components: list[Component], zone: tzinfo | None) -> set[str]:
    """Check and tidy the events in place; return the UIDs that repeat."""
    repeating: set[str] = set()
    masters: dict[str, date] = {}
    for component in components:
        # Another unreadable start, repeat rule or exception raises where it
        # is used; a broken end only counts as missing.
        uid = str(component.get("UID", ""))
        if not uid or "DTSTART" not in component:
            raise ValueError("an event needs a UID and a start")
        if any(name in component for name in ("RRULE", "RDATE", "RECURRENCE-ID")):
            repeating.add(uid)
        if "RECURRENCE-ID" not in component:
            masters[uid] = component["DTSTART"].dt

    for component in components:
        series_start = masters.get(str(component["UID"]), component["DTSTART"].dt)
        _align_times(component, series_start, zone)
        _set_end(component, zone)
    return repeating


def _align_times(component: Component, series_start: date, zone: tzinfo | None) -> None:
    """Give the event's times the same kind as its series' start.

    Left alone, the library would read a floating time in the series' zone.
    """
    if not isinstance(series_start, datetime):
        return
    series_zone = series_start.tzinfo

    def align(value):
        if not isinstance(value, datetime):
            return value
        if series_zone is None and value.tzinfo is not None:
            return to_local(value, zone=zone).replace(tzinfo=None)
        if series_zone is not None and value.tzinfo is None:
            return to_instant(value, zone=zone).astimezone(series_zone)
        return value

    for name in ("DTSTART", "DTEND", "RECURRENCE-ID"):
        if name in component and not _is_broken(component, name):
            component[name].dt = align(component[name].dt)
    for name in ("EXDATE", "RDATE"):
        values = component.get(name, [])
        for value_list in values if isinstance(values, list) else [values]:
            for item in value_list.dts:
                if isinstance(item.dt, tuple):  # An RDATE period.
                    item.dt = (align(item.dt[0]), align(item.dt[1]))
                else:
                    item.dt = align(item.dt)
    if series_zone is None:
        # The library would compare a UTC UNTIL's digits with the wall clock.
        rules = component.get("RRULE", [])
        for rule in rules if isinstance(rules, list) else [rules]:
            if "UNTIL" in rule:
                rule["UNTIL"] = [align(until) for until in rule["UNTIL"]]


def _is_broken(component: Component, name: str) -> bool:
    return any(broken.upper() == name for broken, _ in component.errors)


def _set_end(component: Component, zone: tzinfo | None) -> None:
    """Replace a missing or bad end, which the library would swap or keep.

    An all-day event then lasts one day, and a timed one ends when it starts.
    """
    component.pop(_DURATION, None)  # Only this function may set it.
    start = component["DTSTART"].dt
    end = None
    if "DTEND" in component:
        if not _is_broken(component, "DTEND"):
            end = component["DTEND"].dt
    elif "DURATION" in component and not _is_broken(component, "DURATION"):
        duration = component["DURATION"].dt
        end = start + duration  # Wall-clock time; _event corrects it.
        component.add(_DURATION, f"{duration.days},{duration.seconds}")

    if not isinstance(start, datetime):
        if type(end) is not date or end <= start:
            end = start + timedelta(days=1)
    elif not isinstance(end, datetime) or _instant(end, zone) < _instant(start, zone):
        end = start

    component.pop("DTEND", None)
    component.pop("DURATION", None)
    component.add("DTEND", end)


def _instant(value: datetime, zone: tzinfo | None) -> datetime:
    if value.tzinfo is None:
        return to_instant(value, zone=zone)
    return value.astimezone(UTC)


def _ends_at(component: Component, zone: tzinfo | None) -> datetime:
    """When a timed occurrence ends.

    A ``DURATION``'s days keep the wall-clock time, and the rest of it is
    elapsed time, so the two differ over a clock change (RFC 5545).
    """
    start = component["DTSTART"].dt
    end = component["DTEND"].dt
    if _DURATION in component:
        days, seconds = map(int, str(component[_DURATION]).split(","))
        nominal = timedelta(days=days)
        # An RDATE period gives its occurrence a length of its own.
        if end - start == nominal + timedelta(seconds=seconds):
            return _instant(start + nominal, zone) + timedelta(seconds=seconds)
    return _instant(end, zone)


def _event(
    component: Component,
    repeating: set[str],
    apple_id: str,
    zone: tzinfo | None,
) -> PulledEvent | None:
    """One expanded occurrence, or ``None`` if it is cancelled or declined."""
    if _text(component, "STATUS").upper() == "CANCELLED":
        return None
    response = _response(component, apple_id)
    if response is None:
        return None

    uid = str(component["UID"])
    start = component["DTSTART"].dt
    all_day = not isinstance(start, datetime)
    times = {}
    if all_day:
        times = {"start_date": start, "end_date": component["DTEND"].dt}
    else:
        starts_at = _instant(start, zone)
        # A skipped wall-clock time can put the end before the start.
        ends_at = max(starts_at, _ends_at(component, zone))
        times = {"starts_at": starts_at, "ends_at": ends_at}

    series_key = uid if uid in repeating else None
    external_key = uid
    if series_key is not None:
        original = component["RECURRENCE-ID"].dt
        if isinstance(original, datetime):
            external_key = f"{uid}/{_instant(original, zone):%Y%m%dT%H%M%SZ}"
        else:
            external_key = f"{uid}/{original:%Y%m%d}"

    free = _text(component, "TRANSP").upper() == "TRANSPARENT"
    return PulledEvent(
        external_key=external_key,
        series_key=series_key,
        ical_uid=uid,
        title=repair_title(_text(component, "SUMMARY")),
        location=repair_location(_text(component, "LOCATION")),
        description=repair_description(_text(component, "DESCRIPTION")),
        all_day=all_day,
        shows_as="free" if free else "busy",
        response=response,
        **times,
    )


def _text(component: Component, name: str) -> str:
    value = component.get(name, "")
    if isinstance(value, list):  # Given more than once.
        value = value[0]
    return str(value)


def _response(component: Component, apple_id: str) -> Response | None:
    """The owner's answer, or ``None`` for a declined invite."""
    attendees = component.get("ATTENDEE", [])
    for attendee in attendees if isinstance(attendees, list) else [attendees]:
        scheme, _, address = str(attendee).partition(":")
        if scheme.lower() != "mailto" or address.casefold() != apple_id.casefold():
            continue
        status = str(attendee.params.get("PARTSTAT", "")).upper()
        if status == "DECLINED":
            return None
        return _RESPONSES.get(status, "needs_action")
    return "none"


def _overlaps(event: PulledEvent, window: Window, zone: tzinfo | None) -> bool:
    """Whether the event is inside the window, even partly (as the store has it)."""
    if event.all_day:
        return event.start_date < window.end and event.end_date > window.start
    first = to_instant(datetime.combine(window.start, time()), zone=zone)
    after = to_instant(datetime.combine(window.end, time()), zone=zone)
    return event.starts_at < after and (
        event.ends_at > first or event.starts_at >= first
    )
