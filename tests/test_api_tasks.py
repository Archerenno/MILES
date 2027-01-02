"""The task and list routes, over HTTP (synthetic data only)."""

import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from conftest import BASE_URL, FIXED_TODAY
from miles.api import create_app
from miles.config import Settings
from miles.db.tasks import Tag, Task, TaskList, TaskOccurrence
from miles.tasks import service
from miles.tasks.clock import FixedClock

MARKER = "synthetic-input-that-must-not-echo"


@pytest.fixture
def tasks_app(settings: Settings, fixed_clock: FixedClock) -> FastAPI:
    return create_app(settings, clock=fixed_clock)


@pytest.fixture
def api(tasks_app: FastAPI) -> Iterator[TestClient]:
    with TestClient(tasks_app, base_url=BASE_URL) as client:
        yield client


def _task(api: TestClient, title: str = "Synthetic task", **fields: object) -> dict:
    response = api.post("/api/tasks", json={"title": title, **fields})
    assert response.status_code == 201, response.text
    return response.json()


def _list(api: TestClient, name: str = "Synthetic list") -> dict:
    response = api.post("/api/lists", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def _move(api: TestClient, task_id: int, to: dict, before_id: int | None = None):
    return api.post(
        f"/api/tasks/{task_id}/move", json={"to": to, "before_id": before_id}
    )


def _into(api: TestClient, task_list: dict, title: str) -> dict:
    task = _task(api, title)
    to = {"place": "list", "list_id": task_list["id"]}
    response = _move(api, task["id"], to)
    assert response.status_code == 200, response.text
    return response.json()


def _get(api: TestClient, task_id: int) -> dict:
    response = api.get(f"/api/tasks/{task_id}")
    assert response.status_code == 200, response.text
    return response.json()


def _stored(app: FastAPI) -> list:
    """Every row of the task tables, to show that nothing changed."""
    with Session(app.state.engine) as session:
        return [
            [row.model_dump() for row in session.exec(select(table).order_by(table.id))]
            for table in (TaskList, Task, Tag, TaskOccurrence)
        ]


def _positions(app: FastAPI, place: str, list_id: int | None = None) -> list[tuple]:
    with Session(app.state.engine) as session:
        query = select(Task).where(Task.place == place, Task.list_id == list_id)
        rows = session.exec(query.order_by(Task.position, Task.id))
        return [(row.position, row.id) for row in rows]


def test_a_title_alone_makes_an_inbox_task(api: TestClient) -> None:
    task = _task(api, "  Book the hall  ")
    stamps = {key: task.pop(key) for key in ("id", "created_at", "updated_at")}
    assert all(stamps.values())
    assert stamps["created_at"].endswith("Z")
    assert task == {
        "title": "Book the hall",
        "notes": "",
        "status": "open",
        "completed_at": None,
        "place": "inbox",
        "list_id": None,
        "parent_id": None,
        "position": 0,
        "is_unit": True,
        "due_date": None,
        "deadline_type": None,
        "rough_minutes": None,
        "tags": [],
        "blocked": None,
        "recurrence": None,
        "overdue_policy": None,
        "overdue_gear_max": None,
        "subtasks": [],
    }
    assert _get(api, stamps["id"])["title"] == "Book the hall"
    assert _get(api, stamps["id"])["occurrences"] == []


def test_optional_fields_are_stored(api: TestClient) -> None:
    task = _task(
        api,
        notes="  kept as typed ",
        due_date="2031-06-03",
        rough_minutes=20,
        tags=[" Laptop ", "desk"],
    )
    stored = _get(api, task["id"])
    assert stored["notes"] == "  kept as typed "
    assert stored["due_date"] == "2031-06-03"
    assert stored["deadline_type"] == "soft"
    assert stored["rough_minutes"] == 20
    assert stored["tags"] == ["desk", "laptop"]


def test_a_subtask_goes_under_its_parent(api: TestClient) -> None:
    parent = _task(api, "Synthetic parent")
    first = _task(api, "First", parent_id=parent["id"])
    second = _task(api, "Second", parent_id=parent["id"])
    assert (first["place"], first["parent_id"]) == ("subtask", parent["id"])
    shown = _get(api, parent["id"])
    assert shown["is_unit"] is False
    assert [(t["id"], t["position"]) for t in shown["subtasks"]] == [
        (first["id"], 0),
        (second["id"], 1),
    ]
    assert api.delete(f"/api/tasks/{parent['id']}").json() == {"deleted": parent["id"]}
    assert api.get(f"/api/tasks/{first['id']}").status_code == 404


def test_triage_to_before_the_second_task(api: TestClient, tasks_app: FastAPI) -> None:
    task_list = _list(api)
    a, b, c = (_into(api, task_list, title) for title in "abc")
    x, moved, y = (_task(api, title) for title in ("x", "moved", "y"))

    response = _move(
        api, moved["id"], {"place": "list", "list_id": task_list["id"]}, b["id"]
    )

    assert response.status_code == 200
    assert response.json()["position"] == 1
    assert response.json()["list_id"] == task_list["id"]
    assert _positions(tasks_app, "list", task_list["id"]) == [
        (0, a["id"]),
        (1, moved["id"]),
        (2, b["id"]),
        (3, c["id"]),
    ]
    assert _positions(tasks_app, "inbox") == [(0, x["id"]), (1, y["id"])]


def test_move_to_a_parent_and_back_to_the_inbox(api: TestClient) -> None:
    parent, child = _task(api, "Parent"), _task(api, "Child")
    moved = _move(api, child["id"], {"place": "subtask", "parent_id": parent["id"]})
    assert moved.json()["parent_id"] == parent["id"]
    back = _move(api, child["id"], {"place": "inbox"}, parent["id"])
    assert (back.json()["place"], back.json()["position"]) == ("inbox", 0)


def test_twenty_overlapping_moves_stay_dense(
    api: TestClient, tasks_app: FastAPI
) -> None:
    task_list = _list(api)
    ids = [_into(api, task_list, f"t{n}")["id"] for n in range(21)]
    to = {"place": "list", "list_id": task_list["id"]}
    start = threading.Barrier(20)

    def move(n: int) -> int:
        start.wait()
        return _move(api, ids[n], to, ids[(n + 7) % 20] if n % 3 else None).status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        assert list(pool.map(move, range(20))) == [200] * 20

    rows = _positions(tasks_app, "list", task_list["id"])
    assert [position for position, _ in rows] == list(range(21))
    assert sorted(task_id for _, task_id in rows) == sorted(ids)


def test_more_waiting_requests_than_route_threads_all_finish(
    api: TestClient, tasks_app: FastAPI
) -> None:
    lock = tasks_app.state.tasks.lock
    lock.acquire()
    with ThreadPoolExecutor(max_workers=60) as pool:
        try:
            futures = [
                pool.submit(api.post, "/api/tasks", json={"title": f"t{n}"})
                for n in range(60)
            ]
            assert not any(_finishes(future, 0.01) for future in futures)
        finally:
            lock.release()
        assert all(_finishes(future, 30) for future in futures)
    assert [position for position, _ in _positions(tasks_app, "inbox")] == list(
        range(60)
    )


def _finishes(future, timeout: float) -> bool:
    try:
        future.result(timeout=timeout)
    except TimeoutError:
        return False
    return True


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/tasks/1", None),
        ("POST", "/api/tasks", {"title": "Synthetic"}),
        ("DELETE", "/api/lists/99", None),
    ],
)
def test_every_request_waits_for_the_lock_and_frees_it(
    api: TestClient, tasks_app: FastAPI, method: str, path: str, body: dict | None
) -> None:
    lock = tasks_app.state.tasks.lock
    lock.acquire()
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            future = pool.submit(api.request, method, path, json=body)
            assert not _finishes(future, 0.3)
        finally:
            lock.release()
        assert _finishes(future, 10)
    assert not lock.locked()


def test_the_lock_is_held_until_the_route_has_committed(
    api: TestClient, tasks_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = tasks_app.state.tasks.lock
    seen = []
    commit = Session.commit

    def watched(session: Session) -> None:
        seen.append(lock.locked())
        commit(session)

    monkeypatch.setattr(Session, "commit", watched)
    _task(api)
    # Catch-up's commit, then the route's.
    assert seen == [True, True]
    assert not lock.locked()


def test_a_crash_rolls_back_and_frees_the_lock(
    tasks_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    def crash(session: Session) -> None:
        raise RuntimeError("synthetic")

    with TestClient(
        tasks_app, base_url=BASE_URL, raise_server_exceptions=False
    ) as client:
        with monkeypatch.context() as patch:
            patch.setattr(service, "_delete_unused_tags", crash)
            response = client.post("/api/tasks", json={"title": "Synthetic"})
        assert response.status_code == 500
        assert not tasks_app.state.tasks.lock.locked()
        assert _stored(tasks_app) == [[], [], [], []]
        assert _task(client)["position"] == 0


def _repeating(app: FastAPI, clock: FixedClock, api: TestClient) -> int:
    """A daily "skip to next" task that is due on the clock's today."""
    task_id = _task(api, "Synthetic daily", tags=["desk"])["id"]
    with Session(app.state.engine) as session:
        service.update_task(
            session,
            task_id,
            clock=clock,
            due_date=clock.today(),
            recurrence=service.Repeat("day", 1),
            overdue_policy="skip_to_next",
        )
        service.block_task(session, task_id, "unavailable", tag="desk")
        session.commit()
    return task_id


def test_a_read_catches_up_and_keeps_it(
    api: TestClient, tasks_app: FastAPI, fixed_clock: FixedClock
) -> None:
    task_id = _repeating(tasks_app, fixed_clock, api)
    fixed_clock.move_to(FIXED_TODAY + timedelta(days=12))

    shown = _get(api, task_id)

    assert shown["due_date"] == "2031-06-15"
    assert shown["recurrence"] == {
        "unit": "day",
        "interval": 1,
        "anchor": "2031-06-03",
    }
    assert shown["overdue_policy"] == "skip_to_next"
    assert shown["blocked"] == {"reason": "unavailable", "tag": "desk"}
    assert shown["position"] is None
    assert [row["due_date"] for row in shown["occurrences"]] == [
        f"2031-06-{day:02}" for day in range(14, 4, -1)
    ]
    assert shown["occurrences"][0] == {
        "due_date": "2031-06-14",
        "outcome": "missed",
        "closed_on": "2031-06-15",
    }
    with Session(tasks_app.state.engine) as session:
        assert session.get(Task, task_id).due_date == date(2031, 6, 15)


def test_catch_up_is_kept_when_the_request_is_refused(
    api: TestClient, tasks_app: FastAPI, fixed_clock: FixedClock
) -> None:
    task_id = _repeating(tasks_app, fixed_clock, api)
    fixed_clock.move_to(FIXED_TODAY + timedelta(days=1))
    assert api.delete("/api/tasks/99").status_code == 404
    with Session(tasks_app.state.engine) as session:
        assert session.get(Task, task_id).due_date == date(2031, 6, 4)


def test_a_task_that_stops_repeating_shows_no_occurrences(
    api: TestClient, tasks_app: FastAPI, fixed_clock: FixedClock
) -> None:
    task_id = _repeating(tasks_app, fixed_clock, api)
    fixed_clock.move_to(FIXED_TODAY + timedelta(days=1))
    assert _get(api, task_id)["occurrences"] != []
    with Session(tasks_app.state.engine) as session:
        service.update_task(session, task_id, clock=fixed_clock, recurrence=None)
        session.commit()

    shown = _get(api, task_id)

    assert shown["recurrence"] is None
    assert shown["occurrences"] == []
    with Session(tasks_app.state.engine) as session:
        assert session.exec(select(TaskOccurrence)).all() != []


def test_a_refused_request_ends_its_transaction_before_freeing_the_lock(
    api: TestClient, tasks_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = threading.Lock()
    in_use = []

    class WatchedLock:
        acquire = lock.acquire

        def release(self) -> None:
            # A session gives its connection back when its transaction ends.
            in_use.append(tasks_app.state.engine.pool.checkedout())
            lock.release()

    monkeypatch.setattr(tasks_app.state.tasks, "lock", WatchedLock())
    assert api.delete("/api/tasks/99").status_code == 404
    assert in_use == [0]


def test_list_routes(api: TestClient) -> None:
    first, second = _list(api, "  First "), _list(api, "Second")
    assert first == {"id": first["id"], "name": "First", "position": 0}

    renamed = api.patch(f"/api/lists/{first['id']}", json={"name": " Renamed "})
    assert (renamed.status_code, renamed.json()["name"]) == (200, "Renamed")

    moved = api.post(f"/api/lists/{second['id']}/move", json={"before_id": first["id"]})
    assert moved.json() == {"id": second["id"], "name": "Second", "position": 0}
    last = api.post(f"/api/lists/{second['id']}/move", json={"before_id": None})
    assert last.json()["position"] == 1

    deleted = api.delete(f"/api/lists/{first['id']}")
    assert (deleted.status_code, deleted.json()) == (200, {"deleted": first["id"]})
    assert api.delete(f"/api/lists/{first['id']}").status_code == 404


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/tasks/99", None),
        ("DELETE", "/api/tasks/99", None),
        ("POST", "/api/tasks/99/move", {"to": {"place": "inbox"}, "before_id": None}),
        ("POST", "/api/tasks", {"title": "Synthetic", "parent_id": 99}),
        ("PATCH", "/api/lists/99", {"name": "Synthetic"}),
        ("DELETE", "/api/lists/99", None),
        ("POST", "/api/lists/99/move", {"before_id": None}),
    ],
)
def test_not_found(
    api: TestClient, tasks_app: FastAPI, method: str, path: str, body: dict | None
) -> None:
    response = api.request(method, path, json=body)
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"
    assert set(response.json()) == {"detail", "code"}
    assert _stored(tasks_app) == [[], [], [], []]


def test_conflicts_change_nothing(api: TestClient, tasks_app: FastAPI) -> None:
    task_list, other = _list(api), _list(api, "Other")
    _into(api, task_list, "Open")
    loose = _task(api, "Loose")
    before = _stored(tasks_app)

    refused = [
        (
            _move(
                api,
                loose["id"],
                {"place": "list", "list_id": other["id"]},
                loose["id"],
            ),
            "stale_order",
        ),
        (
            api.post(f"/api/lists/{other['id']}/move", json={"before_id": 99}),
            "stale_order",
        ),
        (api.delete(f"/api/lists/{task_list['id']}"), "list_not_empty"),
        (api.post("/api/lists", json={"name": "OTHER"}), "list_name_taken"),
    ]

    for response, code in refused:
        assert (response.status_code, response.json()["code"]) == (409, code)
        assert set(response.json()) == {"detail", "code"}
    assert _stored(tasks_app) == before


def _body(**fields: object) -> dict:
    return {"title": "Synthetic", **fields}


@pytest.mark.parametrize(
    ("body", "loc", "msg"),
    [
        ({}, ["title"], None),
        (_body(title="   "), ["title"], None),
        (_body(title="x" * 201), ["title"], None),
        (_body(notes="x" * 10_001), ["notes"], None),
        (_body(tags=[" "]), ["tags", 0], None),
        (_body(tags=["x" * 41]), ["tags", 0], None),
        (_body(rough_minutes=0), ["rough_minutes"], None),
        (_body(rough_minutes=1441), ["rough_minutes"], None),
        (_body(rough_minutes="20"), ["rough_minutes"], None),
        (_body(parent_id="1"), ["parent_id"], None),
        (_body(**{MARKER: 1}), [MARKER], None),
        (_body(deadline_type=MARKER), ["deadline_type"], None),
        (
            _body(deadline_type="hard"),
            ["deadline_type"],
            "A deadline type needs a due date.",
        ),
        (
            _body(due_date="2031-06-03T00:00:00Z"),
            ["due_date"],
            "This must be a real day, as YYYY-MM-DD.",
        ),
        (
            _body(due_date="2031-02-30"),
            ["due_date"],
            "This must be a real day, as YYYY-MM-DD.",
        ),
        (
            _body(due_date="1999-12-31"),
            ["due_date"],
            "A due date must be between 2000 and 2100.",
        ),
        (
            _body(due_date="2101-01-01", deadline_type="hard"),
            ["due_date"],
            "A due date must be between 2000 and 2100.",
        ),
    ],
)
def test_invalid_task_is_refused_by_field(
    api: TestClient, tasks_app: FastAPI, body: dict, loc: list, msg: str | None
) -> None:
    response = api.post("/api/tasks", json=body)
    assert response.status_code == 422
    assert response.json()["code"] == "validation_failed"
    [error] = response.json()["errors"]
    assert error["loc"] == loc
    assert msg is None or error["msg"] == msg
    if loc != [MARKER]:
        assert MARKER not in response.text
    assert _stored(tasks_app) == [[], [], [], []]


def test_the_limits_themselves_are_accepted(api: TestClient) -> None:
    task = _task(
        api,
        f" {'x' * 200} ",
        notes="x" * 10_000,
        tags=["x" * 40],
        rough_minutes=1440,
        due_date="2100-12-31",
        deadline_type="hard",
    )
    assert len(task["title"]) == 200
    assert _list(api, f" {'x' * 80} ")["name"] == "x" * 80


@pytest.mark.parametrize(
    ("body", "loc"),
    [
        ({"to": {"place": "inbox"}}, ["before_id"]),
        ({"to": {"place": MARKER}, "before_id": None}, ["to"]),
        ({"to": {}, "before_id": None}, ["to"]),
        ({"to": {"place": "list"}, "before_id": None}, ["to", "list_id"]),
        ({"to": {"place": "subtask"}, "before_id": None}, ["to", "parent_id"]),
        (
            {"to": {"place": "inbox", "list_id": 1}, "before_id": None},
            ["to", "list_id"],
        ),
        ({"to": {"place": "inbox"}, "before_id": 0}, ["before_id"]),
    ],
)
def test_invalid_move_is_refused_by_field(
    api: TestClient, tasks_app: FastAPI, body: dict, loc: list
) -> None:
    task = _task(api)
    before = _stored(tasks_app)
    response = api.post(f"/api/tasks/{task['id']}/move", json=body)
    assert response.status_code == 422
    [error] = response.json()["errors"]
    assert error["loc"] == loc
    if loc == ["to"]:
        assert error["msg"] == "The place is inbox, list or subtask."
    assert MARKER not in response.text
    assert _stored(tasks_app) == before


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", "/api/lists", {"name": "  "}),
        ("POST", "/api/lists", {"name": "x" * 81}),
        ("POST", "/api/lists", {"name": "Synthetic", "position": 0}),
        ("PATCH", "/api/lists/1", {}),
        ("PATCH", "/api/lists/1", {"name": None}),
        ("POST", "/api/lists/1/move", {}),
        ("GET", "/api/tasks/0", None),
        ("DELETE", f"/api/tasks/{2**63}", None),
    ],
)
def test_invalid_list_request_or_id(
    api: TestClient, method: str, path: str, body: dict | None
) -> None:
    response = api.request(method, path, json=body)
    assert response.status_code == 422
    assert response.json()["code"] == "validation_failed"


def test_no_tasks_or_checklists_route_declares_204(tasks_app: FastAPI) -> None:
    operations = [
        (path, method, operation)
        for path, methods in tasks_app.openapi()["paths"].items()
        if path.startswith(("/api/tasks", "/api/lists", "/api/checklists", "/api/tags"))
        for method, operation in methods.items()
    ]
    assert len(operations) >= 8
    assert [
        (path, method)
        for path, method, operation in operations
        if "204" in operation["responses"]
    ] == []
