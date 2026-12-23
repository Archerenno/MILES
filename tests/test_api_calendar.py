"""``GET /api/calendar/status`` and ``POST /api/calendar/refresh`` (#164)."""

import json
import logging
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from conftest import BASE_URL
from fake_calendar import FakeCalendarProvider
from miles.api import create_app
from miles.calendar.model import ProviderError, PulledCalendar, PulledEvent
from miles.config import load_settings
from miles.db import base

STATUS = "/api/calendar/status"
REFRESH = "/api/calendar/refresh"
NOW = datetime(2031, 3, 14, 12, 30, tzinfo=UTC)

Fakes = dict[str, FakeCalendarProvider]

SOURCE_FIELDS = {
    "source",
    "workspace",
    "state",
    "sign_in_failed",
    "missing",
    "reason",
    "last_attempt_at",
    "last_success_at",
    "covered_start",
    "covered_end",
}


def _refresh(client: TestClient) -> Any:
    response = client.post(REFRESH, json={})
    assert response.status_code == 202
    return response.json()


def _wait(app: FastAPI) -> None:
    assert app.state.calendar.wait(5) is True


@pytest.fixture
def at_now(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: NOW)


def test_status_lists_both_sources_when_neither_is_configured(
    client: TestClient,
) -> None:
    response = client.get(STATUS)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"today", "pulling", "window", "sources"}
    assert set(body["window"]) == {"start", "end"}
    assert body["pulling"] is False
    google, icloud = body["sources"]
    assert set(google) == set(icloud) == SOURCE_FIELDS
    assert (google["source"], google["workspace"]) == ("google", "work")
    assert (icloud["source"], icloud["workspace"]) == ("icloud", "personal")
    assert google["state"] == icloud["state"] == "not_configured"
    assert google["missing"] == ["google_oauth_client.json"]
    assert icloud["missing"] == [
        "MILES_ICLOUD_USERNAME",
        "MILES_ICLOUD_APP_PASSWORD",
    ]
    assert google["reason"] == icloud["reason"] == "missing"


@pytest.mark.usefixtures("at_now")
def test_status_shows_a_finished_pull(
    calendar_app: FastAPI, calendar_client: TestClient
) -> None:
    before = calendar_client.get(STATUS).json()
    assert [s["state"] for s in before["sources"]] == ["never_pulled"] * 2

    _refresh(calendar_client)
    _wait(calendar_app)
    body = calendar_client.get(STATUS).json()

    today = date.fromisoformat(body["today"])
    assert today in (date(2031, 3, 14), date(2031, 3, 15))  # the machine's zone
    assert body["pulling"] is False
    for source in body["sources"]:
        assert source["state"] == "ok"
        assert source["missing"] == []
        assert source["reason"] is None
        assert datetime.fromisoformat(source["last_success_at"]) == NOW
        assert datetime.fromisoformat(source["last_attempt_at"]) == NOW
        assert source["covered_start"] == body["window"]["start"]
        assert source["covered_end"] == body["window"]["end"]


def test_refresh_starts_once_while_a_pull_runs(
    calendar_app: FastAPI, calendar_client: TestClient, calendar_providers: Fakes
) -> None:
    google = calendar_providers["google"]
    google.hold()

    first = _refresh(calendar_client)
    assert google.entered.wait(5)
    second = _refresh(calendar_client)

    assert set(first) == {"today", "pulling", "window", "sources", "started"}
    assert (first["started"], first["pulling"]) == (True, True)
    assert (second["started"], second["pulling"]) == (False, True)
    assert [s["source"] for s in second["sources"]] == ["google", "icloud"]
    google.release()
    _wait(calendar_app)
    assert len(google.windows) == 1


def test_refresh_starts_nothing_when_no_source_is_configured(
    client: TestClient,
) -> None:
    body = _refresh(client)

    assert (body["started"], body["pulling"]) == (False, False)
    assert [s["state"] for s in body["sources"]] == ["not_configured"] * 2


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"headers": {"content-type": "application/json"}},
        {"data": {"ZQ": "ZQ"}},
        {
            "content": "",
            "headers": {"content-type": "application/x-www-form-urlencoded"},
        },
        {"files": {"ZQ": b"ZQ"}},
        {"content": "{}"},
        {"content": "{}", "headers": {"content-type": "text/plain"}},
        {
            "content": "{}",
            "headers": {"content-type": "application/x-www-form-urlencoded"},
        },
        {"json": {"extra": "ZQ"}},
        {"json": []},
        {"content": "null", "headers": {"content-type": "application/json"}},
    ],
    ids=[
        "bodiless",
        "bodiless json",
        "form",
        "empty form",
        "multipart",
        "no content type",
        "plain text",
        "object as form",
        "extra field",
        "list",
        "null",
    ],
)
def test_anything_but_an_empty_json_object_is_refused_and_starts_nothing(
    calendar_app: FastAPI,
    calendar_client: TestClient,
    calendar_providers: Fakes,
    options: dict[str, Any],
) -> None:
    response = calendar_client.post(REFRESH, **options)

    assert response.status_code == 422
    body = response.json()
    assert (body["detail"], body["code"]) == (
        "The request isn't valid.",
        "validation_failed",
    )
    assert "ZQ" not in response.text
    _wait(calendar_app)
    assert [fake.windows for fake in calendar_providers.values()] == [[], []]


@pytest.mark.parametrize(("method", "path"), [("GET", REFRESH), ("POST", STATUS)])
def test_each_route_takes_only_its_own_method(
    calendar_app: FastAPI,
    calendar_client: TestClient,
    calendar_providers: Fakes,
    method: str,
    path: str,
) -> None:
    assert calendar_client.request(method, path).status_code == 405
    _wait(calendar_app)
    assert calendar_providers["google"].windows == []


def test_private_values_appear_in_no_answer_and_no_log(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("MILES_ICLOUD_USERNAME", "ZQappleid@example.invalid")
    monkeypatch.setenv("MILES_ICLOUD_APP_PASSWORD", "ZQpassword")
    event = PulledEvent(
        external_key="ZQkey",
        title="ZQtitle",
        location="ZQplace",
        description="ZQnotes",
        all_day=True,
        start_date=date(2031, 3, 15),
        end_date=date(2031, 3, 16),
        shows_as="busy",
        response="none",
    )
    calendar = PulledCalendar(
        external_id="ZQid", name="ZQcalendar", complete=True, events=(event,)
    )

    class Broken(FakeCalendarProvider):
        def pull(self, window):
            raise RuntimeError("ZQmessage")

    google = FakeCalendarProvider(
        "google", [[calendar], ProviderError("auth_failed", "ZQclass")]
    )
    answers = []
    for providers in ([google, Broken("icloud")], None):
        app = create_app(
            load_settings(), calendar_providers=providers, calendar_auto_pull=False
        )
        with TestClient(app, base_url=BASE_URL) as client:
            for _ in range(2):
                answers.append(_refresh(client))
                _wait(app)
                answers.append(client.get(STATUS).json())

    # The pulls did happen, so there was something to leak.
    assert [s["state"] for s in answers[1]["sources"]] == ["ok", "rejected"]
    assert [s["state"] for s in answers[3]["sources"]] == ["auth_failed", "rejected"]
    assert "ZQ" not in json.dumps(answers)
    assert "ZQ" not in caplog.text
