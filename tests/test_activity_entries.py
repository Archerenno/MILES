"""Tests for the strict activity write (synthetic data only)."""

import logging
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlmodel import Session, select

from miles.activity.entries import (
    KINDS,
    LAPSE_CAUSES,
    NOTE_MAX_LENGTH,
    REASONS,
    add_entry,
)
from miles.activity.errors import InvalidEntry
from miles.config import Settings
from miles.db import base
from miles.db.activity import ActivityEntry
from miles.db.migrate import migrate_to_head

AHEAD = timezone(timedelta(hours=13))
BEHIND = timezone(timedelta(hours=-11))
MICROSECOND = timedelta(microseconds=1)
# Midnight at the start of 2 January in AHEAD.
MIDNIGHT = datetime(2030, 1, 1, 11, tzinfo=UTC)
DAY = date(2030, 1, 2)
# Put in the bad values that can hold text, so a leak is easy to see.
MARKER = "zq_marker"
DURATION_MAX = 2**63 - 1


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


def _rows(engine: Engine) -> list[ActivityEntry]:
    with Session(engine) as session:
        return list(session.exec(select(ActivityEntry)))


def _stored(
    engine: Engine, kind: str = "section_opened", **values: Any
) -> ActivityEntry:
    """Write one entry and read it back through a new session."""
    with Session(engine) as session:
        add_entry(session, kind, **values)
        session.commit()
    [row] = _rows(engine)
    return row


def test_the_lists_are_exactly_the_agreed_ones() -> None:
    assert KINDS == (
        "section_opened",
        "lapse",
        "work_run",
        "task_parked",
        "task_dropped",
        "task_returned",
        "flow_block",
    )
    assert REASONS == ("no_time", "not_feeling_it", "wrong_timing", "rule_wrong")
    assert LAPSE_CAUSES == (
        "tired",
        "low_mood",
        "avoiding_task",
        "someone_asked",
        "distracted",
        "forgot_rule",
    )


def test_every_field_is_stored(db: Engine) -> None:
    row = _stored(
        db,
        occurred_at=MIDNIGHT.astimezone(BEHIND),
        item=("section", " Home/1 "),
        gear="synthetic gear",
        reason="no_time",
        note="Synthetic note",
        duration_seconds=90,
        subsystem_uid="synthetic-uid",
        zone=AHEAD,
    )
    assert row.model_dump(exclude={"id", "created_at", "updated_at"}) == {
        "day": DAY,
        "occurred_at": MIDNIGHT,
        "kind": "section_opened",
        "item_type": "section",
        "item_id": " Home/1 ",  # stored unchanged
        "gear": "synthetic gear",
        "reason": "no_time",
        "note": "Synthetic note",
        "duration_seconds": 90,
        "subsystem_uid": "synthetic-uid",
    }


def test_optional_fields_default_to_null(db: Engine) -> None:
    row = _stored(db)
    assert row.item_type is None
    assert row.item_id is None
    assert row.gear is None
    assert row.reason is None
    assert row.note is None
    assert row.duration_seconds is None
    assert row.subsystem_uid is None


@pytest.mark.parametrize(
    ("kind", "reason"),
    [("section_opened", None)]
    + [("section_opened", reason) for reason in REASONS]
    + [("lapse", cause) for cause in LAPSE_CAUSES],
)
def test_each_kind_accepts_its_own_reasons(
    db: Engine, kind: str, reason: str | None
) -> None:
    row = _stored(db, kind, reason=reason)
    assert (row.kind, row.reason) == (kind, reason)


@pytest.mark.parametrize(
    ("note", "stored"),
    [
        ("", None),
        (" \n\t ", None),
        ("  kept\n\ninside  ", "kept\n\ninside"),
        ("  " + "n" * NOTE_MAX_LENGTH + "\n", "n" * 500),
    ],
)
def test_a_note_is_trimmed(db: Engine, note: str, stored: str | None) -> None:
    assert _stored(db, note=note).note == stored


@pytest.mark.parametrize("seconds", [None, 0, 1, DURATION_MAX])
def test_accepted_durations(db: Engine, seconds: int | None) -> None:
    assert _stored(db, duration_seconds=seconds).duration_seconds == seconds


def test_the_longest_identifiers_are_accepted(db: Engine) -> None:
    text = "a" * 200
    row = _stored(db, item=(text, text), gear=text, subsystem_uid=text)
    assert {row.item_type, row.item_id, row.gear, row.subsystem_uid} == {text}


@pytest.mark.parametrize(
    ("instant", "zone", "day"),
    [
        (MIDNIGHT - MICROSECOND, AHEAD, date(2030, 1, 1)),  # the UTC day too
        (MIDNIGHT, AHEAD, date(2030, 1, 2)),  # still 1 January in UTC
        (MIDNIGHT - MICROSECOND, BEHIND, date(2029, 12, 31)),  # 1 January in UTC
        (MIDNIGHT, BEHIND, date(2030, 1, 1)),  # the UTC day too
    ],
)
def test_the_day_comes_from_the_local_time(
    db: Engine, instant: datetime, zone: timezone, day: date
) -> None:
    row = _stored(db, occurred_at=instant, zone=zone)
    assert (row.day, row.occurred_at) == (day, instant)


@pytest.mark.parametrize(
    ("kind", "reason"), [("section_opened", None), ("lapse", "tired")]
)
def test_the_default_time_is_now(
    db: Engine, monkeypatch: pytest.MonkeyPatch, kind: str, reason: str | None
) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: MIDNIGHT)
    row = _stored(db, kind, reason=reason, zone=AHEAD)
    assert (row.day, row.occurred_at) == (DAY, MIDNIGHT)


def test_the_default_zone_is_the_system_zone(db: Engine) -> None:
    row = _stored(db, occurred_at=MIDNIGHT)
    assert row.day == date.fromtimestamp(MIDNIGHT.timestamp())


def test_a_day_only_lapse_has_no_time(db: Engine) -> None:
    row = _stored(db, "lapse", reason="tired", day=DAY)
    assert (row.day, row.occurred_at) == (DAY, None)


KIND = "kind must be one of the known kinds."
CAUSE = "A lapse's reason must be one of the lapse causes."
REASON = "reason must be one of the known reasons."
DAY_USE = "day is only for a lapse with no occurred_at."
NOT_A_DAY = "day must be a date with no time."
NOT_AWARE = "occurred_at must be a datetime with a time zone."
OUT_OF_RANGE = "The date and time is outside the range MILES can store."
ITEM = "item must be a type and an id."
ITEM_TYPE = "item type must hold only a-z and underscores."
DURATION = "duration_seconds must be a whole number, 0 or more."
LAPSE = {"kind": "lapse", "reason": "tired"}


def _identifier_cases(field: str, wrap: Any) -> list[tuple[dict[str, Any], str]]:
    unstorable = f"{field} holds a character that can't be stored."
    return [
        (wrap(5), f"{field} must be text."),
        (wrap(""), f"{field} must not be blank."),
        (wrap(" \n"), f"{field} must not be blank."),
        (wrap(MARKER.ljust(201, "x")), f"{field} must be at most 200 characters."),
        (wrap(f"{MARKER}\x00X"), unstorable),
        (wrap(f"{MARKER}\ud800"), unstorable),
        (wrap(f"\udfff{MARKER}"), unstorable),
    ]


# Each refused call, with the whole text of its error.
REFUSALS: list[tuple[dict[str, Any], str]] = [
    ({"kind": MARKER}, KIND),
    ({"kind": f"lapse\x00{MARKER}"}, KIND),
    ({"kind": "lapse\n"}, KIND),
    ({"kind": None}, KIND),
    ({"kind": [MARKER]}, KIND),
    ({"kind": "lapse"}, CAUSE),
    ({"kind": "lapse", "reason": "no_time"}, CAUSE),
    ({"kind": "lapse", "reason": MARKER}, CAUSE),
    ({"kind": "lapse", "reason": [MARKER]}, CAUSE),
    ({"reason": "tired"}, REASON),
    ({"reason": MARKER}, REASON),
    ({"reason": ""}, REASON),
    ({"reason": [MARKER]}, REASON),
    ({"occurred_at": datetime(2030, 1, 2)}, NOT_AWARE),
    ({"occurred_at": DAY}, NOT_AWARE),
    ({"occurred_at": MARKER}, NOT_AWARE),
    ({"occurred_at": datetime.min.replace(tzinfo=AHEAD)}, OUT_OF_RANGE),
    ({"occurred_at": datetime.max.replace(tzinfo=UTC), "zone": AHEAD}, OUT_OF_RANGE),
    ({"day": DAY}, DAY_USE),
    ({"day": datetime(2030, 1, 2)}, DAY_USE),
    (LAPSE | {"day": DAY, "occurred_at": MIDNIGHT}, DAY_USE),
    (LAPSE | {"day": datetime(2030, 1, 2)}, NOT_A_DAY),
    (LAPSE | {"day": datetime(2030, 1, 2, tzinfo=UTC)}, NOT_A_DAY),
    (LAPSE | {"day": MARKER}, NOT_A_DAY),
    ({"item": MARKER}, ITEM),
    ({"item": "ab"}, ITEM),
    ({"item": (MARKER,)}, ITEM),
    ({"item": (MARKER, MARKER, MARKER)}, ITEM),
    ({"item": (None, MARKER)}, "item type must be text."),
    ({"item": (MARKER, None)}, "item id must be text."),
    (
        {"item": ("task\x00X", MARKER)},
        "item type holds a character that can't be stored.",
    ),
    ({"item": ("task\n", MARKER)}, ITEM_TYPE),
    ({"item": ("Task", MARKER)}, ITEM_TYPE),
    ({"item": ("task1", MARKER)}, ITEM_TYPE),
    *_identifier_cases("item type", lambda value: {"item": (value, MARKER)}),
    *_identifier_cases("item id", lambda value: {"item": ("task", value)}),
    *_identifier_cases("gear", lambda value: {"gear": value}),
    *_identifier_cases("subsystem_uid", lambda value: {"subsystem_uid": value}),
    ({"note": 5}, "note must be text."),
    ({"note": MARKER.ljust(501, "n")}, "note must be at most 500 characters."),
    ({"note": f"{MARKER}\x00"}, "note holds a character that can't be stored."),
    ({"note": f"{MARKER}\udc00"}, "note holds a character that can't be stored."),
    *(
        ({"duration_seconds": value}, DURATION)
        for value in ("abc", MARKER, "5", 1.5, 2.0, True, -1, DURATION_MAX + 1)
    ),
]


@pytest.mark.parametrize(("values", "message"), REFUSALS)
def test_a_refusal_repeats_nothing_and_adds_nothing(
    caplog: pytest.LogCaptureFixture, values: dict[str, Any], message: str
) -> None:
    caplog.set_level(logging.DEBUG)
    arguments = {"kind": "section_opened"} | values
    with Session() as session:
        with pytest.raises(InvalidEntry) as caught:
            add_entry(session, **arguments)
        assert not session.new
    error = caught.value
    # The whole text is fixed, so it can't hold any value.
    assert error.args == (message,)
    assert MARKER not in f"{error}{error!r}"
    assert error.__cause__ is None
    assert error.__context__ is None
    assert caplog.records == []


def test_the_entry_stays_pending_until_the_caller_commits(db: Engine) -> None:
    with Session(db) as session:
        entry = add_entry(session, "section_opened")
        assert list(session.new) == [entry]
        assert entry.id is None
        session.rollback()
        session.commit()
    assert _rows(db) == []
    with Session(db) as session:
        entry = add_entry(session, "section_opened")
        session.commit()
        assert entry.id is not None
    assert len(_rows(db)) == 1


def test_a_refusal_leaves_the_callers_other_work(db: Engine) -> None:
    with Session(db) as session:
        kept = add_entry(session, "section_opened", gear="kept")
        with pytest.raises(InvalidEntry):
            add_entry(session, "section_opened", gear="")
        assert list(session.new) == [kept]
        session.commit()
    assert [row.gear for row in _rows(db)] == ["kept"]
