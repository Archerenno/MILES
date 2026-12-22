"""The recording contract, shown with a synthetic feature (synthetic data only).

A route does what a later epic's route does: it commits its own action, then
calls ``record``. The action is a ``system`` row, and the entries are read back
through ``GET /api/activity``.
"""

import logging
import sqlite3
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import text
from sqlmodel import Session, select

from conftest import BASE_URL
from miles.activity import entries, reads
from miles.activity.recorder import record
from miles.api import activity as activity_api
from miles.api.deps import EngineDep, SessionDep
from miles.db import base
from miles.db.systems import System

KIND = "synthetic_action"
ROUTE = "/api/test-feature"
NOTE = "Synthetic note"
# An unbounded wait for a lock takes about 5 s.
TIME_BOUND = 1.5
# Noon on this computer's clock, so the day is the same in every time zone.
NOON = datetime(2030, 1, 10, 12).astimezone().astimezone(UTC)
DAY = "2030-01-10"


class Action(BaseModel):
    reason: str | None = None
    note: str | None = None


@pytest.fixture(autouse=True)
def _synthetic_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    """Add the synthetic kind to ``KINDS``, for this test only."""
    kinds = (*entries.KINDS, KIND)
    # reads and the route import the name, so each holds its own binding.
    for module in (entries, reads, activity_api):
        monkeypatch.setattr(module, "KINDS", kinds)


@pytest.fixture
def feature_app(app: FastAPI) -> FastAPI:
    """The app with a synthetic feature. ``after_commit`` lets a test interfere."""
    router = APIRouter(prefix=ROUTE)
    app.state.after_commit = lambda: None
    app.state.kind = KIND

    def add_system(session: Session) -> str:
        uid = f"sys-synthetic-{uuid4().hex}"
        session.add(System(uid=uid, name="Synthetic system"))
        return uid

    @router.post("/right-order")
    def right_order(
        action: Action, session: SessionDep, engine: EngineDep
    ) -> dict[str, Any]:
        uid = add_system(session)
        session.commit()
        app.state.after_commit()
        entry_id = record(
            engine,
            app.state.kind,
            item=("synthetic_item", uid),
            reason=action.reason,
            note=action.note,
        )
        return {"uid": uid, "entry_id": entry_id}

    @router.post("/wrong-order")
    def wrong_order(session: SessionDep, engine: EngineDep) -> dict[str, Any]:
        uid = add_system(session)
        session.flush()  # The write is sent, so this request now holds the lock.
        start = time.monotonic()
        entry_id = record(engine, app.state.kind, item=("synthetic_item", uid))
        waited = time.monotonic() - start
        session.commit()
        return {"uid": uid, "entry_id": entry_id, "waited": waited}

    app.include_router(router)
    return app


@pytest.fixture
def feature(feature_app: FastAPI) -> Iterator[TestClient]:
    with TestClient(feature_app, base_url=BASE_URL) as client:
        yield client


def _uids(app: FastAPI) -> list[str]:
    with Session(app.state.engine) as session:
        return list(session.exec(select(System.uid).order_by(System.id)))


def _act(client: TestClient, **body: str) -> dict[str, Any]:
    response = client.post(f"{ROUTE}/right-order", json=body)
    assert response.status_code == 200
    return response.json()


def _read(client: TestClient, **params: str) -> list[dict[str, Any]]:
    response = client.get("/api/activity", params=params)
    assert response.status_code == 200
    return response.json()["entries"]


def _set_clock(monkeypatch: pytest.MonkeyPatch, instant: datetime) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: instant)


def test_entries_are_read_back_by_kind_and_day(
    feature: TestClient, feature_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_clock(monkeypatch, NOON - timedelta(days=1))
    earlier = _act(feature)
    _set_clock(monkeypatch, NOON)
    with_reason = _act(feature, reason="no_time", note=NOTE)
    without_reason = _act(feature)
    # Another kind on the same day, which the kind filter has to leave out.
    other = record(feature_app.state.engine, "section_opened")
    _set_clock(monkeypatch, NOON + timedelta(days=1))
    later = _act(feature)

    found = _read(feature, **{"kind": KIND, "from": DAY, "to": DAY})

    assert [(e["id"], e["reason"], e["note"], e["item"]) for e in found] == [
        (
            without_reason["entry_id"],
            None,
            None,
            {"type": "synthetic_item", "id": without_reason["uid"]},
        ),
        (
            with_reason["entry_id"],
            "no_time",
            NOTE,
            {"type": "synthetic_item", "id": with_reason["uid"]},
        ),
    ]
    assert {(e["kind"], e["day"]) for e in found} == {(KIND, DAY)}
    assert other in [e["id"] for e in _read(feature, **{"from": DAY, "to": DAY})]
    assert [e["id"] for e in _read(feature, kind=KIND)] == [
        later["entry_id"],
        without_reason["entry_id"],
        with_reason["entry_id"],
        earlier["entry_id"],
    ]


def _timed_under_bound(attempt: Callable[[], float]) -> None:
    """A busy machine only adds time, so one quick attempt in three is enough."""
    times: list[float] = []
    while len(times) < 3 and (not times or min(times) >= TIME_BOUND):
        times.append(attempt())
    assert min(times) < TIME_BOUND, times


def _assert_action_survives(
    client: TestClient,
    app: FastAPI,
    caplog: pytest.LogCaptureFixture,
    failure: str,
) -> None:
    """The action commits and answers in time, and the entry is not stored."""
    acted: list[str] = []

    def attempt() -> float:
        caplog.clear()
        start = time.monotonic()
        answer = _act(client, note=NOTE)
        taken = time.monotonic() - start
        assert answer["entry_id"] is None
        acted.append(answer["uid"])
        return taken

    caplog.set_level(logging.WARNING, logger="miles")
    _timed_under_bound(attempt)
    assert _uids(app) == acted
    # The intended failure, not some other one.
    assert [r.getMessage() for r in caplog.records] == [
        f"An activity entry was not stored: {failure}"
    ]


def test_a_broken_table_leaves_the_action(
    feature: TestClient, feature_app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    with feature_app.state.engine.begin() as connection:
        connection.execute(text("DROP TABLE activity_entry"))
    _assert_action_survives(feature, feature_app, caplog, "OperationalError")


def test_a_held_write_lock_leaves_the_action(
    feature: TestClient, feature_app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    holder = sqlite3.connect(
        feature_app.state.engine.url.database,
        isolation_level=None,
        check_same_thread=False,
    )

    def take_lock() -> None:
        holder.execute("BEGIN IMMEDIATE")

    def post_then_release(*args: Any, **kwargs: Any) -> Any:
        try:
            return post(*args, **kwargs)
        finally:
            holder.rollback()

    # Released after every request, so the next action can commit.
    post = feature.post
    feature.post = post_then_release
    feature_app.state.after_commit = take_lock
    try:
        _assert_action_survives(feature, feature_app, caplog, "OperationalError")
    finally:
        holder.close()
    assert _read(feature) == []


def test_an_unknown_kind_leaves_the_action(
    feature: TestClient, feature_app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    feature_app.state.kind = "synthetic_unlisted"
    _assert_action_survives(feature, feature_app, caplog, "InvalidEntry")
    assert _read(feature) == []


def test_recording_before_the_commit_loses_the_entry(
    feature: TestClient, feature_app: FastAPI
) -> None:
    acted: list[str] = []
    waits: list[float] = []

    def attempt() -> float:
        response = feature.post(f"{ROUTE}/wrong-order")
        assert response.status_code == 200
        answer = response.json()
        assert answer["entry_id"] is None
        acted.append(answer["uid"])
        waits.append(answer["waited"])
        return answer["waited"]

    _timed_under_bound(attempt)

    # It waited for its own request's lock until the bound, then gave up.
    assert min(waits) >= 0.2
    assert _uids(feature_app) == acted
    assert _read(feature) == []
