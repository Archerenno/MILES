"""``GET /api/calendar/events`` (#165). Invented events only."""

import logging
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from conftest import BASE_URL
from fake_calendar import FakeCalendarProvider
from miles.calendar.model import PulledCalendar, PulledEvent
from miles.db import base

EVENTS = "/api/calendar/events"
NOW = datetime(2031, 3, 14, 12, 30, tzinfo=UTC)
STARTS = datetime(2031, 3, 18, 0, 0, tzinfo=UTC)
ENDS = datetime(2031, 3, 18, 1, 30, tzinfo=UTC)

TIMED = PulledEvent(
    external_key="key-timed",
    title="ZQ planning <b>&",
    location="ZQ room",
    description="ZQ notes",
    all_day=False,
    starts_at=STARTS,
    ends_at=ENDS,
    shows_as="busy",
    response="accepted",
)
ALL_DAY = PulledEvent(
    external_key="key-day",
    title="ZQ holiday",
    all_day=True,
    start_date=date(2031, 3, 20),
    end_date=date(2031, 3, 21),
    shows_as="free",
    response="none",
)


@pytest.fixture
def pulled(
    monkeypatch: pytest.MonkeyPatch,
    calendar_app: FastAPI,
    calendar_client: TestClient,
    calendar_providers: dict[str, FakeCalendarProvider],
) -> TestClient:
    """A client whose database holds the two invented events, from a pull."""
    monkeypatch.setattr(base, "utc_now", lambda: NOW)
    calendar_providers["google"].queue(
        [
            PulledCalendar(
                external_id="cal-1",
                name="ZQ team",
                complete=True,
                events=(TIMED, ALL_DAY),
            )
        ]
    )
    assert calendar_client.post("/api/calendar/refresh", json={}).status_code == 202
    assert calendar_app.state.calendar.wait(5) is True
    return calendar_client


def _get(client: TestClient, start: str, end: str, **options: Any) -> Any:
    return client.get(EVENTS, params={"start": start, "end": end}, **options)


def test_pulled_events_are_answered_in_local_time(pulled: TestClient) -> None:
    response = _get(pulled, "2031-03-17", "2031-03-24")

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "today": NOW.astimezone().date().isoformat(),
        "start": "2031-03-17",
        "end": "2031-03-24",
        "events": [
            {
                "id": body["events"][0]["id"],
                "source": "google",
                "workspace": "work",
                "calendar_name": "ZQ team",
                "title": "ZQ planning <b>&",
                "location": "ZQ room",
                "description": "ZQ notes",
                "all_day": False,
                "start": STARTS.astimezone().isoformat(),
                "end": ENDS.astimezone().isoformat(),
                "shows_as": "busy",
                "response": "accepted",
            },
            {
                "id": body["events"][1]["id"],
                "source": "google",
                "workspace": "work",
                "calendar_name": "ZQ team",
                "title": "ZQ holiday",
                "location": "",
                "description": "",
                "all_day": True,
                "start": "2031-03-20",
                "end": "2031-03-21",
                "shows_as": "free",
                "response": "none",
            },
        ],
    }
    # An offset, never "Z", also where the computer's zone is UTC.
    assert body["events"][0]["start"][-6] in "+-"


def test_the_end_date_is_exclusive(pulled: TestClient) -> None:
    body = _get(pulled, "2031-03-21", "2031-03-22").json()

    assert body["events"] == []


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("2031-03-01", "2031-05-02"),  # 62 days
        ("2031-03-01", "2031-03-02"),
        ("1900-01-01", "1900-01-02"),
        ("2999-12-31", "3000-01-01"),
    ],
)
def test_ranges_at_the_limits_are_answered(
    client: TestClient, start: str, end: str
) -> None:
    response = _get(client, start, end)

    assert response.status_code == 200
    assert response.json()["events"] == []


@pytest.mark.parametrize(
    ("params", "name", "error_type"),
    [
        ({"end": "2031-03-02"}, "start", "missing"),
        ({"start": "2031-03-01"}, "end", "missing"),
        ({"start": "ZQ", "end": "2031-03-02"}, "start", "day_format"),
        ({"start": "2031-03-01", "end": "2031-02-30"}, "end", "day_format"),
        ({"start": "20310301", "end": "2031-03-02"}, "start", "day_format"),
        ({"start": "0", "end": "2031-03-02"}, "start", "day_format"),
        ({"start": "2031-03-01", "end": "2031-03-01"}, "end", "end_not_after_start"),
        ({"start": "2031-03-02", "end": "2031-03-01"}, "end", "end_not_after_start"),
        ({"start": "2031-03-01", "end": "2031-05-03"}, "end", "range_too_long"),
        ({"start": "0001-01-01", "end": "0001-01-02"}, "start", "date_too_early"),
        ({"start": "1899-12-31", "end": "1900-01-02"}, "start", "date_too_early"),
        ({"start": "9999-12-30", "end": "9999-12-31"}, "end", "date_too_late"),
        ({"start": "2999-12-31", "end": "3000-01-02"}, "end", "date_too_late"),
    ],
)
def test_a_bad_range_is_refused_without_repeating_it(
    client: TestClient, params: dict[str, str], name: str, error_type: str
) -> None:
    response = client.get(EVENTS, params=params)

    assert response.status_code == 422
    body = response.json()
    assert (body["detail"], body["code"]) == (
        "The request isn't valid.",
        "validation_failed",
    )
    assert [(e["loc"], e["type"]) for e in body["errors"]] == [
        (["query", name], error_type)
    ]
    # The fixed messages name the bounds, so those two values can't be checked.
    for sent in params.values():
        if len(sent) > 1 and sent not in ("1900-01-01", "3000-01-01"):
            assert sent not in response.text


def test_a_foreign_host_gets_no_event_data(pulled: TestClient) -> None:
    response = _get(
        pulled, "2031-03-17", "2031-03-24", headers={"host": "attacker.invalid"}
    )

    assert response.status_code == 400
    assert response.json()["code"] == "host_not_allowed"
    assert "ZQ" not in response.text


def test_an_event_with_an_extreme_date_leaves_the_week_answered(
    pulled: TestClient,
    calendar_app: FastAPI,
    calendar_providers: dict[str, FakeCalendarProvider],
    caplog: pytest.LogCaptureFixture,
) -> None:
    def extreme(key: str, starts_at: datetime, ends_at: datetime) -> PulledEvent:
        return replace(
            TIMED,
            external_key=key,
            title=f"ZQ {key}",
            starts_at=starts_at,
            ends_at=ends_at,
        )

    events = (
        TIMED,
        ALL_DAY,
        extreme("ancient", datetime(1, 1, 1, tzinfo=UTC), ENDS),
        extreme("endless", STARTS, datetime(9999, 12, 31, 23, 59, tzinfo=UTC)),
    )
    calendar_providers["google"].queue(
        [
            PulledCalendar(
                external_id="cal-1", name="ZQ team", complete=True, events=events
            )
        ]
    )
    assert pulled.post("/api/calendar/refresh", json={}).status_code == 202
    assert calendar_app.state.calendar.wait(5) is True

    response = _get(pulled, "2031-03-17", "2031-03-24")

    assert response.status_code == 200
    assert [e["title"] for e in response.json()["events"]] == [
        "ZQ ancient",
        "ZQ endless",
        "ZQ planning <b>&",
        "ZQ holiday",
    ]
    assert "ZQ" not in caplog.text


def _database_error(*args: object, **kwargs: object) -> None:
    raise OperationalError("SELECT ZQsql", {}, Exception("ZQ stored value"))


@pytest.mark.parametrize("failure", ["query", "stored value"])
def test_a_database_error_shows_nothing_of_itself(
    pulled: TestClient,
    calendar_app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    failure: str,
) -> None:
    caplog.set_level(logging.DEBUG)
    if failure == "query":
        monkeypatch.setattr("sqlmodel.Session.exec", _database_error)
    else:
        # A value the column type can't read: the error quotes it.
        with calendar_app.state.engine.begin() as connection:
            connection.execute(
                text("UPDATE calendar_event SET end_date = 'ZQbroken' WHERE all_day")
            )
    caplog.clear()
    client = TestClient(calendar_app, base_url=BASE_URL, raise_server_exceptions=False)

    response = _get(client, "2031-03-17", "2031-03-24")

    assert response.status_code == 500
    assert response.json() == {
        "detail": "Something went wrong. Try again.",
        "code": "internal_error",
    }
    assert "get_events failed: " in caplog.text
    assert "ZQ" not in caplog.text
