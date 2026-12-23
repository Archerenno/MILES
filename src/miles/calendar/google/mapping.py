"""Google Calendar JSON to MILES's own types.

Pure functions over the dictionaries of ``calendarList.list`` and
``events.list``: no Google library, no network and no database. Of the
attendees, only the owner's own entry is read.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo

from miles.calendar.localtime import to_instant
from miles.calendar.model import PulledEvent, Response
from miles.calendar.text import repair_description, repair_location, repair_title

# Google's answers on the owner's own entry. "declined" drops the event instead.
_RESPONSES: dict[str, Response] = {
    "accepted": "accepted",
    "tentative": "tentative",
    "needsAction": "needs_action",
}

# What reading a value of the wrong shape or out of range can raise.
_UNREADABLE = (AttributeError, KeyError, TypeError, ValueError, OverflowError, OSError)


class UnreadableItem(ValueError):
    """An item of an answer that can't be read, so the answer is ``rejected``.

    It holds nothing from the item, which is the owner's private text.
    """

    def __init__(self) -> None:
        super().__init__("a Google Calendar item can't be read")


@dataclass(frozen=True)
class CalendarEntry:
    """What is kept of one ``calendarList`` entry."""

    external_id: str
    name: str


def map_calendar(entry: object) -> CalendarEntry:
    """One ``calendarList`` entry. Raises only :class:`UnreadableItem`."""
    try:
        fields = _object(entry)
        name = _text(fields, "summaryOverride") or _text(fields, "summary")
        return CalendarEntry(_required(fields, "id"), repair_title(name))
    except _UNREADABLE:
        pass
    # Raised outside the handler, so the error that quotes the value isn't kept.
    raise UnreadableItem


def map_event(item: object, *, zone: tzinfo | None) -> PulledEvent | None:
    """One ``events.list`` item, or ``None`` if MILES doesn't keep it.

    ``zone`` is the owner's zone (``None`` means the computer's). Raises only
    :class:`UnreadableItem`.
    """
    try:
        return _event(_object(item), zone)
    except _UNREADABLE:
        pass
    raise UnreadableItem


def _event(item: dict, zone: tzinfo | None) -> PulledEvent | None:
    if item.get("status") == "cancelled" or item.get("eventType") == "workingLocation":
        return None
    answer = _own_answer(item)
    if answer == "declined":
        return None
    response: Response = "none" if answer is None else _RESPONSES[answer]

    start = _object(item["start"])
    end = _object(item.get("end", {}))
    all_day = "date" in start
    # A start is one kind of time, and an end that is there is the same kind.
    other = "dateTime" if all_day else "date"
    if other in start or other in end:
        raise ValueError("mixed time kinds")

    starts_at = ends_at = start_date = end_date = None
    if all_day:
        start_date = date.fromisoformat(start["date"])
        end_date = date.fromisoformat(end["date"]) if "date" in end else start_date
        if end_date <= start_date:
            end_date = start_date + timedelta(days=1)
    else:
        starts_at = _instant(start, zone)
        ends_at = _instant(end, zone) if "dateTime" in end else starts_at
        ends_at = max(starts_at, ends_at)

    return PulledEvent(
        external_key=_required(item, "id"),
        series_key=_text(item, "recurringEventId") or None,
        ical_uid=_text(item, "iCalUID") or None,
        title=repair_title(_text(item, "summary")),
        location=repair_location(_text(item, "location")),
        description=repair_description(_text(item, "description")),
        all_day=all_day,
        starts_at=starts_at,
        ends_at=ends_at,
        start_date=start_date,
        end_date=end_date,
        shows_as="free" if item.get("transparency") == "transparent" else "busy",
        response=response,
    )


def _own_answer(item: dict) -> str | None:
    """The answer on the owner's attendee entry, or ``None`` if there is none."""
    attendees = item.get("attendees", [])
    if not isinstance(attendees, list):
        raise TypeError("attendees must be a list")
    for attendee in attendees:
        if _object(attendee).get("self") is True:
            return attendee["responseStatus"]
    return None


def _instant(moment: dict, zone: tzinfo | None) -> datetime:
    """A ``start`` or ``end`` with a ``dateTime``, as an instant in UTC."""
    text = moment["dateTime"]
    # fromisoformat() would read a bare date as its midnight.
    if "T" not in text:
        raise ValueError("dateTime has no time")
    value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        return to_instant(value, zone=_named_zone(moment.get("timeZone"), zone))
    return to_instant(value.replace(tzinfo=None), zone=value.tzinfo)


def _named_zone(name: object, fallback: tzinfo | None) -> tzinfo | None:
    """The zone called ``name``, or ``fallback`` if Python doesn't know it."""
    try:
        return ZoneInfo(name)
    except KeyError, TypeError, ValueError, OSError:
        return fallback


def _object(value: object) -> dict:
    if not isinstance(value, dict):
        raise TypeError("expected an object")
    return value


def _text(fields: dict, name: str) -> str:
    """An optional string field: empty if it isn't there."""
    value = fields.get(name, "")
    if not isinstance(value, str):
        raise TypeError("expected text")
    return value


def _required(fields: dict, name: str) -> str:
    value = _text(fields, name)
    if not value:
        raise ValueError("a required field is missing")
    return value
