"""Tests for ``POST /api/activity/lapses`` (synthetic data only)."""

import json
import logging
import sqlite3
import traceback
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, select

from conftest import table_names
from miles.api.activity import local_zone
from miles.config import Settings
from miles.db import base
from miles.db.activity import ActivityEntry

ACTIVITY = "/api/activity"
LAPSES = "/api/activity/lapses"
AHEAD = timezone(timedelta(hours=13))
# 01:30:45 on 11 January in AHEAD, so the local day isn't the UTC day.
NOW = datetime(2030, 1, 10, 12, 30, 45, tzinfo=UTC)
TODAY = "2030-01-11"
EARLIER = "2030-01-08"
MARKER = "zq_marker"


@pytest.fixture(autouse=True)
def _clock_and_zone(monkeypatch: pytest.MonkeyPatch, app: FastAPI) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: NOW)
    app.dependency_overrides[local_zone] = lambda: AHEAD


def _rows(engine: Engine) -> list[ActivityEntry]:
    with Session(engine) as session:
        return list(session.exec(select(ActivityEntry)))


def _log(client: TestClient, **body: Any) -> dict[str, Any]:
    response = client.post(LAPSES, json={"cause": "tired"} | body)
    assert response.status_code == 201
    return response.json()


@pytest.mark.parametrize("note", [None, "Synthetic note"])
@pytest.mark.parametrize(
    ("sent", "day", "occurred_at"),
    [
        pytest.param({}, TODAY, "2030-01-10T12:30:45Z", id="A"),
        pytest.param(
            {"day": None, "time": None}, TODAY, "2030-01-10T12:30:45Z", id="A as nulls"
        ),
        pytest.param({"time": "00:15"}, TODAY, "2030-01-10T11:15:00Z", id="B"),
        pytest.param(
            {"day": TODAY, "time": "00:15"},
            TODAY,
            "2030-01-10T11:15:00Z",
            id="B with today",
        ),
        pytest.param(
            {"day": EARLIER, "time": "23:05"}, EARLIER, "2030-01-08T10:05:00Z", id="C"
        ),
        pytest.param({"day": EARLIER}, EARLIER, None, id="D"),
        pytest.param({"day": TODAY}, TODAY, "2030-01-10T12:30:45Z", id="E"),
    ],
)
def test_each_day_and_time_case(
    client: TestClient,
    engine: Engine,
    sent: dict[str, Any],
    day: str,
    occurred_at: str | None,
    note: str | None,
) -> None:
    if note is not None:
        sent = sent | {"note": note}
    answer = _log(client, **sent)
    [row] = _rows(engine)
    assert answer == {
        "id": row.id,
        "kind": "lapse",
        "day": day,
        "occurred_at": occurred_at,
        "logged_at": "2030-01-10T12:30:45Z",
        "item": None,
        "gear": None,
        "reason": "tired",
        "note": note,
        "duration_seconds": None,
        "subsystem_uid": None,
    }
    assert row.day == date.fromisoformat(day)
    stored = None if occurred_at is None else datetime.fromisoformat(occurred_at)
    assert row.occurred_at == stored
    assert (row.kind, row.reason, row.note) == ("lapse", "tired", note)

    def listed(on: str) -> list[dict[str, Any]]:
        params = {"kind": "lapse", "from": on, "to": on}
        return client.get(ACTIVITY, params=params).json()["entries"]

    assert listed(day) == [answer]
    if day != TODAY:
        assert listed(TODAY) == []


@pytest.mark.parametrize(
    ("sent", "stored"),
    [
        ("  Synthetic note \n", "Synthetic note"),
        ("", None),
        (" \t\n", None),
        (f"  {'n' * 500}  ", "n" * 500),
    ],
)
def test_the_note_is_trimmed(
    client: TestClient, engine: Engine, sent: str, stored: str | None
) -> None:
    assert _log(client, note=sent)["note"] == stored
    assert [row.note for row in _rows(engine)] == [stored]


BAD_DAYS = [f"{MARKER}_day", "", "20300108", "2030-02-30", "2030-01-08T00:00:00", 5]
BAD_TIMES = [
    f"{MARKER}_time",
    "",
    "1:05",
    "24:00",
    "01:15:00",
    "01:15\n",
    "\u0660\u0661:\u0661\u0665",  # Arabic-Indic digits.
]


@pytest.mark.parametrize(
    ("sent", "loc", "kind"),
    [
        ({"cause": None}, ["cause"], "string_type"),
        ({"cause": f"{MARKER}_cause"}, [], "invalid_entry"),
        ({"cause": "no_time"}, [], "invalid_entry"),
        ({"day": "2030-01-12"}, [], "invalid_entry"),
        ({"day": "9999-12-31", "time": "00:00"}, [], "invalid_entry"),
        ({"day": "0001-01-01", "time": "00:00"}, [], "invalid_entry"),
        ({"time": "01:31"}, [], "invalid_entry"),
        *[({"day": value}, ["day"], "day_format") for value in BAD_DAYS],
        *[({"time": value}, [], "invalid_entry") for value in BAD_TIMES],
        ({"time": 5}, ["time"], "string_type"),
        ({"note": MARKER.ljust(501, "n")}, [], "invalid_entry"),
        ({"note": f"{MARKER}\x00"}, [], "invalid_entry"),
        ({"note": f"{MARKER}\udc00"}, [], "invalid_entry"),
        ({"dya": f"{MARKER}_extra"}, ["dya"], "extra_forbidden"),
        ({"item": ["section", MARKER]}, ["item"], "extra_forbidden"),
    ],
)
def test_a_bad_request_is_a_422_that_repeats_and_writes_nothing(
    client: TestClient,
    engine: Engine,
    sent: dict[str, Any],
    loc: list[str],
    kind: str,
) -> None:
    body = {"cause": "tired", "note": f"{MARKER}_note"} | sent
    _assert_refused(client, engine, body, loc, kind)


def test_a_missing_cause_is_refused(client: TestClient, engine: Engine) -> None:
    _assert_refused(client, engine, {"note": MARKER}, ["cause"], "missing")


def _assert_refused(
    client: TestClient, engine: Engine, body: dict[str, Any], loc: list[str], kind: str
) -> None:
    # json.dumps escapes a lone surrogate, which the client itself can't encode.
    headers = {"Content-Type": "application/json"}
    response = client.post(LAPSES, content=json.dumps(body), headers=headers)
    assert response.status_code == 422
    answer = response.json()
    assert set(answer) == {"detail", "code", "errors"}
    assert answer["code"] == "validation_failed"
    assert answer["detail"] == "The request isn't valid."
    [error] = answer["errors"]
    assert set(error) == {"loc", "msg", "type"}
    assert (error["loc"], error["type"]) == (loc, kind)
    assert MARKER not in response.text
    for value in body.values():
        # "" and 5 are too short to search for.
        if isinstance(value, str) and len(value) > 3 and value != "tired":
            assert value not in error["msg"]
    assert _rows(engine) == []


def _other_tables(engine: Engine) -> dict[str, list[Any]]:
    own = {"activity_entry", "sqlite_sequence"}
    names = [name for name in table_names(engine) if name not in own]
    with engine.connect() as connection:
        return {
            name: list(connection.execute(text(f'SELECT * FROM "{name}"')))
            for name in names
        }


def test_a_lapse_writes_one_row_and_nothing_else(
    client: TestClient, engine: Engine
) -> None:
    before = _other_tables(engine)
    assert "system" in before
    _log(client, note="Synthetic note")
    assert len(_rows(engine)) == 1
    assert _other_tables(engine) == before
    # There is no duplicate check: the same request again is a second lapse.
    _log(client, note="Synthetic note")
    assert len(_rows(engine)) == 2


def test_the_computers_own_zone_is_the_default(
    app: FastAPI, client: TestClient
) -> None:
    del app.dependency_overrides[local_zone]
    answer = _log(client)
    assert answer["occurred_at"] == "2030-01-10T12:30:45Z"
    assert answer["day"] == NOW.astimezone().date().isoformat()


def _drop_the_table(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE activity_entry"))


def test_a_failed_write_is_a_500_that_holds_no_note(
    app: FastAPI, engine: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with TestClient(
        app, base_url="http://127.0.0.1", raise_server_exceptions=False
    ) as client:
        _drop_the_table(engine)
        response = client.post(LAPSES, json={"cause": "tired", "note": MARKER})
    assert response.status_code == 500
    assert MARKER not in response.text
    assert MARKER not in caplog.text


def test_the_exception_of_a_failed_write_shows_no_note(
    client: TestClient, engine: Engine
) -> None:
    _drop_the_table(engine)
    with pytest.raises(OperationalError) as caught:
        client.post(LAPSES, json={"cause": "tired", "note": MARKER})
    # What uvicorn would print.
    assert MARKER not in "".join(traceback.format_exception(caught.value))


def _wait_briefly(connection: Any, _record: Any, _proxy: Any) -> None:
    connection.execute("PRAGMA busy_timeout = 50")


def test_a_lapse_that_answers_500_is_never_stored(
    app: FastAPI, engine: Engine, settings: Settings
) -> None:
    with TestClient(
        app, base_url="http://127.0.0.1", raise_server_exceptions=False
    ) as client:
        event.listen(app.state.engine, "checkout", _wait_briefly)
        reader = sqlite3.connect(settings.db_path, isolation_level=None)
        try:
            reader.execute("BEGIN")
            reader.execute("SELECT * FROM activity_entry").fetchall()
            body = {"cause": "tired", "note": "First"}
            assert client.post(LAPSES, json=body).status_code == 500
            listed = client.get(ACTIVITY)
            assert listed.status_code == 200
            assert listed.json()["entries"] == []
        finally:
            reader.close()
        _log(client, note="Second")
    assert [row.note for row in _rows(engine)] == ["Second"]
