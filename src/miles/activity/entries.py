"""The valid values of an activity entry, and the strict write.

Entries are only added, and only through :func:`add_entry`. The one later change
is ``miles.activity.reasons.set_reason``, once per entry. This module logs
nothing, and no error holds a value it was given.
"""

import re
from datetime import date, datetime, tzinfo

from sqlmodel import Session

from miles.activity.errors import InvalidEntry
from miles.activity.localday import checked_day, local_day, to_utc
from miles.db import base
from miles.db.activity import ActivityEntry

# Add a kind in the PR that first records it, with a test that it is stored.
KINDS = (
    "section_opened",
    "lapse",
    "work_run",
    "task_parked",
    "task_dropped",
    "task_returned",
    "flow_block",
)
# Why something was skipped or overridden: any kind but a lapse.
REASONS = ("no_time", "not_feeling_it", "wrong_timing", "rule_wrong")
# What caused a lapse.
LAPSE_CAUSES = (
    "tired",
    "low_mood",
    "avoiding_task",
    "someone_asked",
    "distracted",
    "forgot_rule",
)

NOTE_MAX_LENGTH = 500
_ID_MAX_LENGTH = 200
_DURATION_MAX = 2**63 - 1  # SQLite's largest integer.

_ITEM_TYPE = re.compile(r"[a-z_]+")
# SQLite's text functions stop at NUL, and a lone surrogate fails only at flush,
# with an exception that holds the whole text.
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


def _check_text(field: str, value: str) -> None:
    if not isinstance(value, str):
        raise InvalidEntry(f"{field} must be text.")
    if _UNSTORABLE.search(value):
        raise InvalidEntry(f"{field} holds a character that can't be stored.")


def _check_identifier(field: str, value: str) -> None:
    _check_text(field, value)
    if not value.strip():
        raise InvalidEntry(f"{field} must not be blank.")
    if len(value) > _ID_MAX_LENGTH:
        raise InvalidEntry(f"{field} must be at most {_ID_MAX_LENGTH} characters.")


def _check_reason(kind: str, reason: str | None) -> None:
    if kind == "lapse":
        if not isinstance(reason, str) or reason not in LAPSE_CAUSES:
            raise InvalidEntry("A lapse's reason must be one of the lapse causes.")
    elif reason is not None:
        if not isinstance(reason, str) or reason not in REASONS:
            raise InvalidEntry("reason must be one of the known reasons.")


def _check_item(item: tuple[str, str]) -> None:
    if not isinstance(item, tuple) or len(item) != 2:
        raise InvalidEntry("item must be a type and an id.")
    item_type, item_id = item
    _check_identifier("item type", item_type)
    # The whole text must match: "$" would let a trailing newline through.
    if not _ITEM_TYPE.fullmatch(item_type):
        raise InvalidEntry("item type must hold only a-z and underscores.")
    _check_identifier("item id", item_id)


def clean_note(note: str) -> str | None:
    """``note`` trimmed, or None if it is blank. A refused one raises."""
    _check_text("note", note)
    note = note.strip()
    if len(note) > NOTE_MAX_LENGTH:
        raise InvalidEntry(f"note must be at most {NOTE_MAX_LENGTH} characters.")
    return note or None


def _check_duration(seconds: int) -> None:
    # type(), not isinstance(): True is an int, and nothing is rounded or parsed.
    if type(seconds) is not int or not 0 <= seconds <= _DURATION_MAX:
        raise InvalidEntry("duration_seconds must be a whole number, 0 or more.")


def _when(
    kind: str, occurred_at: datetime | None, day: date | None, zone: tzinfo | None
) -> tuple[date, datetime | None]:
    if day is not None:
        if kind != "lapse" or occurred_at is not None:
            raise InvalidEntry("day is only for a lapse with no occurred_at.")
        return checked_day(day), None
    # Looked up on the module at each call, so tests can patch the clock.
    instant = to_utc(base.utc_now() if occurred_at is None else occurred_at)
    return local_day(instant, zone=zone), instant


def add_entry(
    session: Session,
    kind: str,
    *,
    occurred_at: datetime | None = None,
    day: date | None = None,
    item: tuple[str, str] | None = None,
    gear: str | None = None,
    reason: str | None = None,
    note: str | None = None,
    duration_seconds: int | None = None,
    subsystem_uid: str | None = None,
    zone: tzinfo | None = None,
) -> ActivityEntry:
    """Check every value, add one entry to ``session`` and return it.

    The caller commits. Until it flushes or commits, the entry's ``id`` is None.
    A refused value raises ``InvalidEntry`` and leaves the session untouched.

    ``occurred_at`` defaults to now, and the entry's day is worked out from it.
    ``day`` is only for a lapse whose time isn't known; its ``occurred_at`` stays
    empty. ``item`` is a type and an id. ``zone`` is for tests; by default, the
    day is the computer's local one. Nothing is compared with the clock, so a
    caller that must refuse future days and times does so itself.
    """
    if not isinstance(kind, str) or kind not in KINDS:
        raise InvalidEntry("kind must be one of the known kinds.")
    _check_reason(kind, reason)
    entry_day, instant = _when(kind, occurred_at, day, zone)
    if item is not None:
        _check_item(item)
    if gear is not None:
        _check_identifier("gear", gear)
    if subsystem_uid is not None:
        _check_identifier("subsystem_uid", subsystem_uid)
    if note is not None:
        note = clean_note(note)
    if duration_seconds is not None:
        _check_duration(duration_seconds)
    item_type, item_id = (None, None) if item is None else item
    entry = ActivityEntry(
        day=entry_day,
        occurred_at=instant,
        kind=kind,
        item_type=item_type,
        item_id=item_id,
        gear=gear,
        reason=reason,
        note=note,
        duration_seconds=duration_seconds,
        subsystem_uid=subsystem_uid,
    )
    session.add(entry)
    return entry
