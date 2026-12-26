"""``/api/days-off`` (#291). Invented days only."""

import sqlite3
import threading
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, select

from miles.api.activity import local_zone
from miles.config import Settings
from miles.db import base
from miles.db.timer import DayOff
from miles.timer import days_off

URL = "/api/days-off"
REMOVE = "/api/days-off/remove"
TODAY = date(2031, 3, 14)
# Late on the 13th in UTC, already the 14th in the zone below.
NOW = datetime(2031, 3, 13, 23, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch, app: FastAPI) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: NOW)
    app.dependency_overrides[local_zone] = lambda: timezone(timedelta(hours=13))


def _days(first: str, last: str) -> list[str]:
    start, end = date.fromisoformat(first), date.fromisoformat(last)
    return [
        (start + timedelta(days=n)).isoformat() for n in range((end - start).days + 1)
    ]


def _post(client: TestClient, url: str, start: str, end: str) -> list[str]:
    response = client.post(url, json={"start": start, "end": end})
    assert response.status_code == 200, response.text
    assert list(response.json()) == ["days"]
    return response.json()["days"]


def _get(client: TestClient, start: str, end: str) -> list[str]:
    response = client.get(URL, params={"start": start, "end": end})
    assert response.status_code == 200, response.text
    return response.json()["days"]


def _rows(client: TestClient) -> list[date]:
    with Session(client.app.state.engine) as session:  # type: ignore[attr-defined]
        return sorted(row.day for row in session.exec(select(DayOff)))


def test_a_range_is_marked_with_one_row_a_day(client: TestClient) -> None:
    assert _post(client, URL, "2031-03-17", "2031-03-19") == _days(
        "2031-03-17", "2031-03-19"
    )
    assert _rows(client) == [date(2031, 3, 17), date(2031, 3, 18), date(2031, 3, 19)]


def test_get_gives_the_marked_days_of_the_range_in_order(client: TestClient) -> None:
    _post(client, URL, "2031-04-02", "2031-04-02")
    _post(client, URL, "2031-03-20", "2031-03-20")
    _post(client, URL, "2031-03-18", "2031-03-18")

    assert _get(client, "2031-03-18", "2031-04-02") == [
        "2031-03-18",
        "2031-03-20",
        "2031-04-02",
    ]
    assert _get(client, "2031-03-19", "2031-04-01") == ["2031-03-20"]
    assert _get(client, "2031-03-21", "2031-03-21") == []


def test_get_without_an_end_gives_every_marked_day_from_start(
    client: TestClient,
) -> None:
    for day in ("2031-03-13", "2031-03-14", "2033-08-02"):
        _post(client, URL, day, day)

    response = client.get(URL, params={"start": "2031-03-14"})

    assert response.status_code == 200
    assert response.json() == {"days": ["2031-03-14", "2033-08-02"]}


def test_get_without_an_end_refuses_a_start_that_is_too_early(
    client: TestClient,
) -> None:
    response = client.get(URL, params={"start": "1899-12-31"})

    assert response.status_code == 422
    assert [e["type"] for e in response.json()["errors"]] == ["date_too_early"]


def test_marking_again_and_over_part_of_a_range_is_safe(client: TestClient) -> None:
    _post(client, URL, "2031-03-18", "2031-03-19")

    for _ in range(2):
        marked = _post(client, URL, "2031-03-17", "2031-03-21")
        assert marked == _days("2031-03-17", "2031-03-21")
    assert len(_rows(client)) == 5


def test_removing_the_middle_leaves_both_sides(client: TestClient) -> None:
    _post(client, URL, "2031-03-17", "2031-03-23")
    left = [*_days("2031-03-17", "2031-03-18"), *_days("2031-03-22", "2031-03-23")]

    for _ in range(2):
        assert _post(client, REMOVE, "2031-03-19", "2031-03-21") == left
    assert [day.isoformat() for day in _rows(client)] == left


def test_removing_a_partly_marked_range(client: TestClient) -> None:
    _post(client, URL, "2031-03-18", "2031-03-18")

    assert _post(client, REMOVE, "2031-03-17", "2031-03-19") == []
    assert _rows(client) == []


def test_posts_answer_from_the_local_today_onwards(client: TestClient) -> None:
    far = "2032-01-05"
    _post(client, URL, far, far)

    marked = _post(client, URL, "2031-03-13", "2031-03-14")
    assert marked == [TODAY.isoformat(), far]
    assert _rows(client)[0] == date(2031, 3, 13)

    assert _post(client, REMOVE, "2031-03-13", "2031-03-13") == marked
    assert _rows(client)[0] == TODAY


def test_past_days_are_allowed_at_the_bounds(client: TestClient) -> None:
    _post(client, URL, "1900-01-01", "1900-01-01")
    _post(client, URL, "3000-01-01", "3000-01-01")

    assert _get(client, "1900-01-01", "1900-01-01") == ["1900-01-01"]
    assert _get(client, "3000-01-01", "3000-01-01") == ["3000-01-01"]


def test_the_longest_range_holds_62_days(client: TestClient) -> None:
    assert len(_post(client, URL, "2031-05-01", "2031-07-01")) == 62
    assert len(_get(client, "2031-05-01", "2031-07-01")) == 62
    assert _post(client, REMOVE, "2031-05-01", "2031-07-01") == []


BAD_RANGES = [
    ("2031-03-18", "2031-03-17", "end", "end_before_start"),
    ("2031-05-01", "2031-07-02", "end", "range_too_long"),
    ("1899-12-31", "1900-01-01", "start", "date_too_early"),
    ("3000-01-01", "3000-01-02", "end", "date_too_late"),
    ("9999-12-31", "9999-12-31", "end", "date_too_late"),
]
BAD_DAYS = [
    "20310317",
    "2031-3-17",
    "2031-02-30",
    "2031-03-17T00:00:00",
    "1931030000",
    "0",
    "ZQ-marker",
]


@pytest.mark.parametrize(("start", "end", "name", "error_type"), BAD_RANGES)
def test_a_bad_range_is_refused_and_changes_nothing(
    client: TestClient, start: str, end: str, name: str, error_type: str
) -> None:
    _post(client, URL, "2031-03-17", "2031-03-18")
    _post(client, URL, "2031-05-01", "2031-05-01")
    before = _rows(client)
    body = {"start": start, "end": end}

    answers = [
        (client.post(URL, json=body), [name]),
        (client.post(REMOVE, json=body), [name]),
        (client.get(URL, params=body), ["query", name]),
    ]

    for response, loc in answers:
        assert response.status_code == 422
        assert response.json()["code"] == "validation_failed"
        [item] = response.json()["errors"]
        assert (item["loc"], item["type"]) == (loc, error_type)
        for sent in {start, end} - {"1900-01-01", "3000-01-01"}:
            assert sent not in response.text
    assert _rows(client) == before


@pytest.mark.parametrize("bad", BAD_DAYS)
@pytest.mark.parametrize("name", ["start", "end"])
def test_a_day_that_is_not_strict_is_refused_and_not_repeated(
    client: TestClient, name: str, bad: str
) -> None:
    body = {"start": "2031-03-17", "end": "2031-03-18", name: bad}

    for response in (
        client.post(URL, json=body),
        client.post(REMOVE, json=body),
        client.get(URL, params=body),
    ):
        assert response.status_code == 422
        assert [e["type"] for e in response.json()["errors"]] == ["day_format"]
        if len(bad) > 1:
            assert bad not in response.text
    assert _rows(client) == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"start": "2031-03-17"},
        {"start": "2031-03-17", "end": None},
        {"start": 20310317, "end": "2031-03-18"},
        {"start": "2031-03-17", "end": "2031-03-18", "extra": "ZQ-marker"},
        ["ZQ-marker"],
    ],
)
def test_a_bad_body_is_refused(client: TestClient, body: Any) -> None:
    for url in (URL, REMOVE):
        response = client.post(url, json=body)
        assert response.status_code == 422
        assert "ZQ-marker" not in response.text
        assert "20310317" not in response.text
    assert _rows(client) == []


@pytest.fixture
def reader(client: TestClient, settings: Settings) -> Iterator[sqlite3.Connection]:
    """Another connection in the middle of a read, so no commit can go through."""
    connection = sqlite3.connect(settings.db_path, isolation_level=None)
    connection.execute("BEGIN")
    connection.execute("SELECT * FROM day_off").fetchall()
    yield connection
    connection.close()


@pytest.mark.parametrize("url", [URL, REMOVE])
def test_a_failed_commit_leaves_no_lock_and_no_change(
    client: TestClient, settings: Settings, request: pytest.FixtureRequest, url: str
) -> None:
    _post(client, URL, "2031-03-17", "2031-03-17")
    reader: sqlite3.Connection = request.getfixturevalue("reader")
    day = "2031-03-18" if url == URL else "2031-03-17"

    with pytest.raises(OperationalError):
        client.post(url, json={"start": day, "end": day})
    reader.close()

    other = sqlite3.connect(settings.db_path, timeout=0, isolation_level=None)
    try:
        other.execute("BEGIN IMMEDIATE")
        other.execute("ROLLBACK")
    finally:
        other.close()
    # The pool's next user must not commit the failed change along with its own.
    _post(client, URL, "2031-04-01", "2031-04-01")
    assert _rows(client) == [date(2031, 3, 17), date(2031, 4, 1)]


def test_two_requests_marking_the_same_day_at_once(client: TestClient) -> None:
    outcome: list[Any] = []
    body = {"start": "2031-03-17", "end": "2031-03-18"}

    def race() -> None:
        try:
            outcome.append(client.post(URL, json=body))
        except Exception as error:
            outcome.append(error)

    with Session(client.app.state.engine) as session:  # type: ignore[attr-defined]
        days_off.mark(session, date(2031, 3, 17), date(2031, 3, 17))
        # The first has not committed when the second arrives.
        thread = threading.Thread(target=race)
        thread.start()
        thread.join(0.3)
        assert thread.is_alive()
        session.commit()
    thread.join(10)

    assert not thread.is_alive()
    assert outcome[0].status_code == 200, outcome
    assert outcome[0].json() == {"days": ["2031-03-17", "2031-03-18"]}
    assert _rows(client) == [date(2031, 3, 17), date(2031, 3, 18)]
