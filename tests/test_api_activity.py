"""Tests for ``GET /api/activity`` (synthetic data only)."""

from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlmodel import Session, select

from miles.activity.entries import add_entry
from miles.db import base
from miles.db.activity import ActivityEntry

ACTIVITY = "/api/activity"
AHEAD = timezone(timedelta(hours=13))
LOGGED = datetime(2030, 1, 10, 3, tzinfo=UTC)
MARKER = "zq_marker"
MAX_ID = 2**63 - 1


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: LOGGED)


def _add(engine: Engine, kind: str = "section_opened", **values: Any) -> int:
    """Store one entry and return its id. ``client`` must have started."""
    if kind == "lapse":
        values.setdefault("reason", "tired")
    with Session(engine) as session:
        entry = add_entry(session, kind, zone=AHEAD, **values)
        session.commit()
        assert entry.id is not None
        return entry.id


def _get(client: TestClient, **params: Any) -> dict[str, Any]:
    response = client.get(ACTIVITY, params=params)
    assert response.status_code == 200
    return response.json()


def _ids(client: TestClient, **params: Any) -> list[int]:
    return [entry["id"] for entry in _get(client, **params)["entries"]]


def _rows(engine: Engine) -> list[dict[str, Any]]:
    with Session(engine) as session:
        rows = session.exec(select(ActivityEntry).order_by(ActivityEntry.id))
        return [row.model_dump() for row in rows]


def test_an_empty_history(client: TestClient) -> None:
    assert _get(client) == {"entries": [], "next_before": None}


def test_a_full_entry_has_every_value(client: TestClient, engine: Engine) -> None:
    entry = _add(
        engine,
        occurred_at=datetime(2030, 1, 1, 11, 30, tzinfo=UTC),
        item=("section", "synthetic-item"),
        gear="synthetic gear",
        reason="no_time",
        note="Synthetic note",
        duration_seconds=90,
        subsystem_uid="synthetic-uid",
    )
    body = _get(client)
    assert body == {
        "entries": [
            {
                "id": entry,
                "kind": "section_opened",
                "day": "2030-01-02",
                "occurred_at": "2030-01-01T11:30:00Z",
                "logged_at": "2030-01-10T03:00:00Z",
                "item": {"type": "section", "id": "synthetic-item"},
                "gear": "synthetic gear",
                "reason": "no_time",
                "note": "Synthetic note",
                "duration_seconds": 90,
                "subsystem_uid": "synthetic-uid",
            }
        ],
        "next_before": None,
    }


def test_a_minimal_entry_has_every_key(client: TestClient, engine: Engine) -> None:
    lapse = _add(engine, "lapse", day=date(2030, 1, 2))
    opened = _add(engine)
    unset = {
        "item": None,
        "gear": None,
        "note": None,
        "duration_seconds": None,
        "subsystem_uid": None,
        "logged_at": "2030-01-10T03:00:00Z",
    }
    assert _get(client)["entries"] == [
        {
            "id": opened,
            "kind": "section_opened",
            "day": "2030-01-10",
            "occurred_at": "2030-01-10T03:00:00Z",
            "reason": None,
            **unset,
        },
        {
            "id": lapse,
            "kind": "lapse",
            "day": "2030-01-02",
            "occurred_at": None,
            "reason": "tired",
            **unset,
        },
    ]


def test_the_filters(client: TestClient, engine: Engine) -> None:
    one, two, three = (
        _add(engine, "lapse", day=date(2030, 1, day)) for day in (1, 2, 3)
    )
    opened = _add(engine, occurred_at=datetime(2030, 1, 2, 3, tzinfo=UTC))
    late = _add(engine, "lapse", day=date(2030, 1, 2))

    assert _ids(client, kind="lapse") == [late, three, two, one]
    assert _ids(client, kind="section_opened") == [opened]
    both = ["lapse", "section_opened"]
    assert _ids(client, kind=both) == [late, opened, three, two, one]
    # The back-dated lapses are on their own days, not the day they were logged.
    assert _ids(client, **{"from": "2030-01-02"}) == [late, opened, three, two]
    assert _ids(client, to="2030-01-02") == [late, opened, two, one]
    day = {"from": "2030-01-02", "to": "2030-01-02"}
    assert _ids(client, **day) == [late, opened, two]
    assert _ids(client, **day, kind="lapse", before=late) == [two]
    assert _ids(client, **day, kind=both, before=late) == [opened, two]
    assert _ids(client, **{"from": "2030-01-03", "to": "2030-01-02"}) == []
    assert _ids(client, before=MAX_ID) == [late, opened, three, two, one]


def test_following_next_before_returns_each_entry_once(
    client: TestClient, engine: Engine
) -> None:
    ids = [_add(engine) for _ in range(51)]
    first = _get(client)
    assert [entry["id"] for entry in first["entries"]] == ids[:0:-1]
    assert first["next_before"] == ids[1]
    assert _get(client, before=first["next_before"])["next_before"] is None
    assert _ids(client, before=first["next_before"]) == [ids[0]]


BAD_DAYS = [
    MARKER,
    "",
    "0",
    "1893456000",
    "20300102",
    "2030-1-2",
    "2030-02-30",
    "2030-01-02T00:00:00",
]
BAD_BEFORE = [MARKER, "", "0", "-1", str(MAX_ID + 1), "9" * 5000]


@pytest.mark.parametrize(
    ("name", "sent", "loc"),
    [
        ("kind", [MARKER], ["query", "kind", 0]),
        ("kind", ["lapse", MARKER], ["query", "kind", 1]),
        ("kind", [""], ["query", "kind", 0]),
        *[
            (name, [day], ["query", name])
            for name in ("from", "to")
            for day in BAD_DAYS
        ],
        *[("before", [value], ["query", "before"]) for value in BAD_BEFORE],
    ],
)
def test_a_bad_value_is_a_422_that_does_not_repeat_it(
    client: TestClient, name: str, sent: list[str], loc: list[str | int]
) -> None:
    response = client.get(ACTIVITY, params={name: sent})
    assert response.status_code == 422
    body = response.json()
    assert set(body) == {"detail", "code", "errors"}
    assert body["code"] == "validation_failed"
    [error] = body["errors"]
    assert set(error) == {"loc", "msg", "type"}
    assert error["loc"] == loc
    # "", "0" and "-1" are too short to search for: the fixed texts below cover them.
    if len(sent[-1]) > 2:
        assert sent[-1] not in response.text


@pytest.mark.parametrize(
    ("name", "sent", "msg"),
    [
        ("kind", "", "This isn't a known kind of entry."),
        ("from", "", "This must be a real day, as YYYY-MM-DD."),
        ("to", "0", "This must be a real day, as YYYY-MM-DD."),
        ("before", "0", "Input should be greater than or equal to 1"),
        ("before", "-1", "Input should be greater than or equal to 1"),
    ],
)
def test_the_error_texts_are_fixed(
    client: TestClient, name: str, sent: str, msg: str
) -> None:
    [error] = client.get(ACTIVITY, params={name: sent}).json()["errors"]
    assert error["msg"] == msg


def test_a_read_changes_no_row(client: TestClient, engine: Engine) -> None:
    _add(engine, note="Synthetic note")
    _add(engine, "lapse", day=date(2030, 1, 2))
    before = _rows(engine)
    _get(client)
    _get(client, kind="lapse", to="2030-01-02")
    client.get(ACTIVITY, params={"kind": MARKER})
    assert _rows(engine) == before
