"""Tests for ``POST /api/activity/{id}/reason`` (synthetic data only)."""

import json
import logging
import sqlite3
import traceback
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select
from starlette.types import Message, Receive, Scope, Send

from miles.activity.entries import add_entry
from miles.config import Settings
from miles.db import base
from miles.db.activity import ActivityEntry

ACTIVITY = "/api/activity"
LOGGED = datetime(2030, 1, 10, 3, tzinfo=UTC)
ANSWERED = LOGGED + timedelta(minutes=5)
MARKER = "zq_marker"
MAX_ID = 2**63 - 1


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    """The time is the list's one value. Entries are added at ``LOGGED``."""
    now = [LOGGED]
    monkeypatch.setattr(base, "utc_now", lambda: now[0])
    return now


def _add(engine: Engine, kind: str = "section_opened", **values: Any) -> int:
    """Store one entry and return its id. ``client`` must have started."""
    with Session(engine) as session:
        entry = add_entry(session, kind, **values)
        session.commit()
        assert entry.id is not None
        return entry.id


def _lapse(engine: Engine, **values: Any) -> int:
    return _add(engine, "lapse", day=date(2030, 1, 2), reason="tired", **values)


def _rows(engine: Engine) -> dict[int, dict[str, Any]]:
    with Session(engine) as session:
        return {row.id: row.model_dump() for row in session.exec(select(ActivityEntry))}


def _post(client: TestClient, entry: object, body: Any) -> httpx.Response:
    # json.dumps escapes a lone surrogate, which the client's own encoder refuses.
    return client.post(
        f"{ACTIVITY}/{entry}/reason",
        content=json.dumps(body),
        headers={"Content-Type": "application/json"},
    )


@pytest.mark.parametrize(
    ("body", "reason", "note"),
    [
        ({"reason": "no_time"}, "no_time", None),
        ({"note": "Synthetic note"}, None, "Synthetic note"),
        ({"reason": "rule_wrong", "note": " Two "}, "rule_wrong", "Two"),
        ({"reason": "no_time", "note": " \n"}, "no_time", None),
        ({"reason": None, "note": "Two"}, None, "Two"),
        ({"note": f" {'x' * 500} "}, None, "x" * 500),
    ],
)
def test_an_answer_is_stored_and_reads_back(
    client: TestClient,
    engine: Engine,
    clock: list[datetime],
    body: dict[str, str | None],
    reason: str | None,
    note: str | None,
) -> None:
    other = _lapse(engine)
    entry = _add(engine, item=("section", "synthetic-item"), duration_seconds=90)
    expected = _rows(engine)
    unanswered = client.get(ACTIVITY).json()["entries"][0]
    clock[0] = ANSWERED

    response = _post(client, entry, body)

    assert response.status_code == 200
    assert response.json() == {**unanswered, "reason": reason, "note": note}
    entries = client.get(ACTIVITY).json()["entries"]
    assert [row["id"] for row in entries] == [entry, other]
    assert entries[0] == response.json()
    expected[entry] |= {"reason": reason, "note": note, "updated_at": ANSWERED}
    assert _rows(engine) == expected


FIRST_ANSWERS = [
    {"reason": "no_time"},
    {"note": "First"},
    {"reason": "no_time", "note": "First"},
]


@pytest.mark.parametrize("first", FIRST_ANSWERS)
@pytest.mark.parametrize(
    "second", [*FIRST_ANSWERS, {"reason": "wrong_timing", "note": MARKER}]
)
def test_a_second_answer_is_a_409(
    client: TestClient,
    engine: Engine,
    clock: list[datetime],
    first: dict[str, str],
    second: dict[str, str],
) -> None:
    entry = _add(engine)
    assert _post(client, entry, first).status_code == 200
    before = _rows(engine)
    clock[0] = ANSWERED
    response = _post(client, entry, second)
    assert response.status_code == 409
    assert response.json() == {
        "detail": "This entry already has a reason or a note.",
        "code": "already_answered",
    }
    assert _rows(engine) == before


@pytest.mark.parametrize("note", [None, "Synthetic note"])
def test_a_lapse_is_a_409(client: TestClient, engine: Engine, note: str | None) -> None:
    entry = _lapse(engine, note=note)
    before = _rows(engine)
    for body in ({"reason": "no_time"}, {"note": MARKER}):
        response = _post(client, entry, body)
        assert response.status_code == 409
        assert response.json()["code"] == "already_answered"
    assert _rows(engine) == before


def test_an_unknown_id_is_a_404(client: TestClient, engine: Engine) -> None:
    entry = _add(engine)
    before = _rows(engine)
    for unknown in (entry + 1, MAX_ID):
        response = _post(client, unknown, {"note": MARKER})
        assert response.status_code == 404
        assert response.json() == {
            "detail": "There is no such activity entry.",
            "code": "not_found",
        }
    assert _rows(engine) == before


@pytest.mark.parametrize(
    ("body", "loc", "error_type"),
    [
        ({}, [], "no_answer"),
        ({"reason": None, "note": None}, [], "no_answer"),
        ({"note": " \n"}, [], "no_answer"),
        ({"reason": MARKER}, ["reason"], "unknown_reason"),
        ({"reason": "", "note": MARKER}, ["reason"], "unknown_reason"),
        ({"reason": "distracted", "note": MARKER}, ["reason"], "unknown_reason"),
        ({"note": MARKER + "x" * 492}, ["note"], "invalid_note"),
        ({"reason": "no_time", "note": MARKER + "\x00"}, ["note"], "invalid_note"),
        ({"note": MARKER + "\ud800"}, ["note"], None),
        ({"reason": [MARKER]}, ["reason"], "string_type"),
        ({"note": {"text": MARKER}}, ["note"], "string_type"),
        ({"note": 5, "reason": "no_time"}, ["note"], "string_type"),
        ({"reason": "no_time", "nte": MARKER}, ["nte"], "extra_forbidden"),
        ([MARKER], [], None),
        (MARKER, [], None),
        (None, [], None),
    ],
)
def test_a_bad_body_is_a_422_that_repeats_no_value(
    client: TestClient,
    engine: Engine,
    body: Any,
    loc: list[str],
    error_type: str | None,
) -> None:
    entry = _add(engine)
    before = _rows(engine)
    response = _post(client, entry, body)
    assert response.status_code == 422
    answer = response.json()
    assert set(answer) == {"detail", "code", "errors"}
    assert answer["code"] == "validation_failed"
    [error] = answer["errors"]
    assert set(error) == {"loc", "msg", "type"}
    assert error["loc"] == loc
    if error_type is not None:
        assert error["type"] == error_type
    assert MARKER not in response.text
    assert "distracted" not in response.text
    assert _rows(engine) == before


@pytest.mark.parametrize("bad_id", [MARKER, "0", "-1", "1.5", MAX_ID + 1, "9" * 5000])
def test_a_bad_id_is_a_422_that_does_not_repeat_it(
    client: TestClient, engine: Engine, bad_id: object
) -> None:
    _add(engine)
    before = _rows(engine)
    response = _post(client, bad_id, {"note": "Synthetic note"})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_failed"
    [error] = body["errors"]
    assert error["loc"] == ["path", "entry_id"]
    # "0", "-1" and "1.5" are too short to search for.
    if len(str(bad_id)) > 3:
        assert str(bad_id) not in response.text
    assert _rows(engine) == before


def test_a_bad_body_for_an_unknown_id_is_a_422(client: TestClient) -> None:
    assert _post(client, 1, {}).status_code == 422


def test_no_lock_is_held_once_the_answer_is_sent(
    app: FastAPI, settings: Settings, engine: Engine
) -> None:
    """The session closes only after the answer, so the route must end its own."""
    statuses = []

    async def writes_at_answer(scope: Scope, receive: Receive, send: Send) -> None:
        async def checked_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                other = sqlite3.connect(settings.db_path, timeout=0)
                try:
                    other.execute("UPDATE activity_entry SET gear = 'synthetic gear'")
                    other.commit()
                finally:
                    other.close()
                statuses.append(message["status"])
            await send(message)

        await app(scope, receive, checked_send)

    with TestClient(writes_at_answer, base_url="http://127.0.0.1") as client:
        entry = _add(engine)
        _post(client, entry + 1, {"reason": "no_time"})
        _post(client, entry, {"reason": "no_time"})
        _post(client, entry, {"reason": "no_time"})
    assert statuses == [404, 200, 409]


def test_a_failed_update_shows_no_note(
    client: TestClient, engine: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    entry = _add(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TRIGGER refuse BEFORE UPDATE ON activity_entry "
                "BEGIN SELECT RAISE(ABORT, 'made-up refusal'); END"
            )
        )
    with pytest.raises(IntegrityError) as caught:
        _post(client, entry, {"note": MARKER})
    shown = "".join(traceback.format_exception(caught.value))
    assert "made-up refusal" in shown
    assert MARKER not in shown
    assert MARKER not in caplog.text


def _wait_briefly(connection: Any, _record: Any, _proxy: Any) -> None:
    connection.execute("PRAGMA busy_timeout = 50")


def test_an_answer_that_gets_a_500_is_never_stored(
    app: FastAPI, engine: Engine, settings: Settings, clock: list[datetime]
) -> None:
    with TestClient(
        app, base_url="http://127.0.0.1", raise_server_exceptions=False
    ) as client:
        entry = _add(engine)
        before = _rows(engine)[entry]
        clock[0] = ANSWERED
        event.listen(app.state.engine, "checkout", _wait_briefly)
        body = {"reason": "no_time", "note": "Synthetic note"}
        reader = sqlite3.connect(settings.db_path, isolation_level=None)
        try:
            reader.execute("BEGIN")
            reader.execute("SELECT * FROM activity_entry").fetchall()
            assert _post(client, entry, body).status_code == 500
        finally:
            reader.close()
        opened = client.post(f"{ACTIVITY}/section-opens", json={"section": "synthetic"})
        assert opened.status_code == 201
        stored = _rows(engine)[entry]
        assert (stored["reason"], stored["note"]) == (None, None)
        assert stored["updated_at"] == before["updated_at"]
        assert _post(client, entry, body).status_code == 200
