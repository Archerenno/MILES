"""Tests for ``POST /api/activity/section-opens`` (synthetic data only)."""

import logging
import traceback
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, select

from miles.db import base
from miles.db.activity import ActivityEntry

ACTIVITY = "/api/activity"
SECTION_OPENS = "/api/activity/section-opens"
FORMAT_MSG = "This must be 1 to 40 lowercase letters, digits or hyphens."
# Valid characters only, so each refused value below is refused for one reason.
MARKER = "zqmarker"
# Already the next day in Auckland, the time zone CI runs in.
NOW = datetime(2030, 1, 10, 12, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: NOW)


def _open(client: TestClient, section: str) -> int:
    """Post one section open, check the whole answer and return the entry's id."""
    response = client.post(SECTION_OPENS, json={"section": section})
    assert response.status_code == 201
    assert response.headers["content-type"] == "application/json"
    body = response.json()
    assert set(body) == {"id"}
    assert type(body["id"]) is int
    return body["id"]


def _entries(client: TestClient) -> list[dict[str, Any]]:
    response = client.get(ACTIVITY, params={"kind": "section_opened"})
    assert response.status_code == 200
    return response.json()["entries"]


def _rows(engine: Engine) -> list[ActivityEntry]:
    with Session(engine) as session:
        return list(session.exec(select(ActivityEntry)))


def test_an_open_is_stored_and_reads_back(client: TestClient) -> None:
    # The read is a separate request, so it only sees what was committed.
    entry = _open(client, "home")
    assert _entries(client) == [
        {
            "id": entry,
            "kind": "section_opened",
            "day": NOW.astimezone().date().isoformat(),
            "occurred_at": "2030-01-10T12:30:00Z",
            "logged_at": "2030-01-10T12:30:00Z",
            "item": {"type": "section", "id": "home"},
            "gear": None,
            "reason": None,
            "note": None,
            "duration_seconds": None,
            "subsystem_uid": None,
        }
    ]


@pytest.mark.parametrize("section", ["home", "a", "a" * 40, "synthetic-2-section"])
def test_a_well_formed_id_is_stored_as_sent(client: TestClient, section: str) -> None:
    _open(client, section)
    [entry] = _entries(client)
    assert entry["item"] == {"type": "section", "id": section}


def test_opening_a_section_twice_stores_two_entries(client: TestClient) -> None:
    first = _open(client, "home")
    second = _open(client, "home")
    assert first != second
    assert [entry["id"] for entry in _entries(client)] == [second, first]


@pytest.mark.parametrize(
    "section",
    [
        pytest.param("", id="empty"),
        pytest.param(MARKER.ljust(41, "a"), id="41-characters"),
        pytest.param(f"{MARKER}A", id="capital"),
        pytest.param(f"{MARKER} a", id="space"),
        pytest.param(f"{MARKER}_a", id="underscore"),
        pytest.param(f"{MARKER}/a", id="slash"),
        pytest.param(f"{MARKER}\n", id="trailing-newline"),
        pytest.param(f"{MARKER}\u00e9", id="non-ascii-letter"),
        pytest.param(f"{MARKER}\u0663", id="non-ascii-digit"),
    ],
)
def test_a_badly_formed_id_is_refused(
    client: TestClient, engine: Engine, section: str
) -> None:
    response = client.post(SECTION_OPENS, json={"section": section})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_failed"
    assert body["errors"] == [
        {"loc": ["section"], "msg": FORMAT_MSG, "type": "section_format"}
    ]
    assert MARKER not in response.text
    assert _rows(engine) == []


@pytest.mark.parametrize(
    ("sent", "marker"),
    [
        pytest.param({"section": None}, None, id="null"),
        pytest.param({"section": 918273645}, "918273645", id="number"),
        pytest.param({"section": [MARKER]}, MARKER, id="list"),
        pytest.param({}, None, id="missing"),
    ],
)
def test_a_wrong_type_or_a_missing_field_is_refused(
    client: TestClient, engine: Engine, sent: dict[str, Any], marker: str | None
) -> None:
    response = client.post(SECTION_OPENS, json=sent)
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_failed"
    [error] = body["errors"]
    assert error["loc"] == ["section"]
    if marker is not None:
        assert marker not in response.text
    assert _rows(engine) == []


def test_a_body_sent_as_plain_text_is_refused(
    client: TestClient, engine: Engine
) -> None:
    """Another website can post plain text without asking the browser first."""
    response = client.post(
        SECTION_OPENS,
        content=f'{{"section": "{MARKER}"}}',
        headers={"Content-Type": "text/plain"},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "validation_failed"
    assert MARKER not in response.text
    assert _rows(engine) == []


def _drop_the_table(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE activity_entry"))


def test_a_storage_failure_is_a_plain_500(
    app: FastAPI, engine: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with TestClient(
        app, base_url="http://127.0.0.1", raise_server_exceptions=False
    ) as client:
        _drop_the_table(engine)
        response = client.post(SECTION_OPENS, json={"section": MARKER})
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert MARKER not in caplog.text


def test_the_exception_of_a_failed_write_shows_no_sent_value(
    client: TestClient, engine: Engine
) -> None:
    _drop_the_table(engine)
    with pytest.raises(OperationalError) as caught:
        client.post(SECTION_OPENS, json={"section": MARKER})
    # What uvicorn would print.
    assert MARKER not in "".join(traceback.format_exception(caught.value))
