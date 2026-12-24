"""``/api/presession-items`` (#292). Invented items only."""

import logging
import sqlite3
import threading
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import text as sql_text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from miles.api import presession
from miles.config import Settings
from miles.db.timer import PresessionItem
from miles.timer import items

URL = "/api/presession-items"
ORDER = f"{URL}/order"
# Every Unicode kind of blank the table's own check would let through, and more.
BLANKS = " \t\r\n\v\f\u0085\u00a0\u2003\u2028\u3000"
HALF = "\ud800"


def _add(client: TestClient, text: str) -> int:
    response = client.post(URL, json={"text": text})
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"id", "text"}
    return response.json()["id"]


def _list(client: TestClient) -> list[tuple[int, str]]:
    response = client.get(URL)
    assert response.status_code == 200, response.text
    assert list(response.json()) == ["items"]
    return [(item["id"], item["text"]) for item in response.json()["items"]]


def _raw(client: TestClient, method: str, url: str, body: str) -> Any:
    headers = {"content-type": "application/json"}
    return client.request(method, url, content=body.encode(), headers=headers)


def _sql(client: TestClient, statement: str) -> None:
    with client.app.state.engine.begin() as connection:  # type: ignore[attr-defined]
        connection.execute(sql_text(statement))


@pytest.fixture
def two(client: TestClient) -> list[tuple[int, str]]:
    _add(client, "Synthetic one")
    _add(client, "Synthetic two")
    return _list(client)


def test_nothing_is_there_until_the_owner_adds_it(client: TestClient) -> None:
    assert _list(client) == []


def test_a_new_item_goes_last(client: TestClient) -> None:
    first, second, third = (_add(client, f"Synthetic {n}") for n in "ZAM")

    assert _list(client) == [
        (first, "Synthetic Z"),
        (second, "Synthetic A"),
        (third, "Synthetic M"),
    ]


def test_reorder_sets_the_order_and_a_later_item_still_goes_last(
    client: TestClient,
) -> None:
    ids = [_add(client, f"Synthetic {n}") for n in range(3)]
    order = [ids[2], ids[0], ids[1]]

    response = client.post(ORDER, json={"ids": order})

    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()["items"]] == order
    assert [item_id for item_id, _ in _list(client)] == order
    order.append(_add(client, "Synthetic last"))
    assert [item_id for item_id, _ in _list(client)] == order


def test_a_new_item_goes_last_after_a_delete(client: TestClient) -> None:
    first, second, third = (_add(client, f"Synthetic {n}") for n in range(3))

    for item_id in (first, second):
        response = client.delete(f"{URL}/{item_id}")
        assert response.status_code == 200
        assert response.json() == {"deleted": True}

    fourth = _add(client, "Synthetic 3")
    assert [item_id for item_id, _ in _list(client)] == [third, fourth]


def test_the_last_item_can_be_deleted_and_an_empty_order_sent(
    client: TestClient,
) -> None:
    item_id = _add(client, "Synthetic only")
    assert client.delete(f"{URL}/{item_id}").status_code == 200

    assert client.post(ORDER, json={"ids": []}).json() == {"items": []}
    assert _list(client) == []


def test_change_keeps_the_place_and_trims(
    client: TestClient, two: list[tuple[int, str]]
) -> None:
    (first, _), (second, second_text) = two

    response = client.patch(f"{URL}/{first}", json={"text": f"{BLANKS}New{BLANKS}"})

    assert response.json() == {"id": first, "text": "New"}
    assert _list(client) == [(first, "New"), (second, second_text)]


def test_the_ends_are_trimmed_and_the_rest_kept(client: TestClient) -> None:
    item_id = _add(client, f"{BLANKS}Synthetic\n  item{BLANKS}")

    assert _list(client) == [(item_id, "Synthetic\n  item")]


@pytest.mark.parametrize("length", [1, 200])
def test_the_shortest_and_longest_texts_are_accepted(
    client: TestClient, length: int
) -> None:
    body = {"text": "  " + "\u00e9" * length + "  "}

    item_id = _add(client, body["text"])
    assert client.patch(f"{URL}/{item_id}", json=body).status_code == 200
    assert _list(client) == [(item_id, "\u00e9" * length)]


BAD_TEXTS = [
    ("", "item_empty"),
    (BLANKS, "item_empty"),
    ("Q" * 201, "item_too_long"),
    ("\0ZQmarker", "broken_character"),
    ("ZQmarker\0ZQ", "broken_character"),
    (f"ZQmarker{HALF}", None),
]


@pytest.mark.parametrize(("text", "error_type"), BAD_TEXTS)
def test_bad_text_is_refused_not_repeated_and_changes_nothing(
    client: TestClient,
    two: list[tuple[int, str]],
    caplog: pytest.LogCaptureFixture,
    text: str,
    error_type: str | None,
) -> None:
    caplog.set_level(logging.DEBUG)
    # A lone surrogate can only be sent as an escape.
    escaped = "".join(f"\\u{ord(char):04x}" for char in text)
    body = f'{{"text": "{escaped}"}}'

    for method, url in (("POST", URL), ("PATCH", f"{URL}/{two[0][0]}")):
        response = _raw(client, method, url, body)
        assert response.status_code == 422, response.text
        [error] = response.json()["errors"]
        assert error["loc"] == ["text"]
        assert error_type in (None, error["type"])
        assert "ZQ" not in response.text and "QQQ" not in response.text
    assert "ZQ" not in caplog.text and "QQQ" not in caplog.text
    assert _list(client) == two


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"text": None},
        {"text": 7},
        {"text": ["ZQmarker"]},
        {"text": "ZQmarker", "position": 1},
        ["ZQmarker"],
        "ZQmarker",
    ],
)
def test_a_bad_body_is_refused(
    client: TestClient, two: list[tuple[int, str]], body: Any
) -> None:
    for method, url in (("POST", URL), ("PATCH", f"{URL}/{two[0][0]}")):
        response = client.request(method, url, json=body)
        assert response.status_code == 422
        assert "ZQmarker" not in response.text
    assert _list(client) == two


@pytest.mark.parametrize(
    "pick",
    [
        lambda a, b: [],
        lambda a, b: [b],
        lambda a, b: [b, b],
        lambda a, b: [b, a, a],
        lambda a, b: [b, 999],
        lambda a, b: [b, a, 999],
    ],
)
def test_a_reorder_that_is_not_every_id_once_changes_nothing(
    client: TestClient, two: list[tuple[int, str]], pick: Any
) -> None:
    (first, _), (second, _) = two

    response = client.post(ORDER, json={"ids": pick(first, second)})

    assert response.status_code == 409
    assert response.json()["code"] == "presession_items_changed"
    assert _list(client) == two


@pytest.mark.parametrize("ids", [["1"], [True], [1.0], [0], [2**63], None, "1"])
def test_a_reorder_takes_whole_number_ids_only(
    client: TestClient, two: list[tuple[int, str]], ids: Any
) -> None:
    assert client.post(ORDER, json={"ids": ids}).status_code == 422
    assert client.post(ORDER, json={"ids": [1], "extra": 1}).status_code == 422
    assert _list(client) == two


def test_an_unknown_id_is_not_found(
    client: TestClient, two: list[tuple[int, str]]
) -> None:
    gone = two[1][0]
    client.delete(f"{URL}/{gone}")

    for item_id in (gone, 999, 2**63 - 1):
        for response in (
            client.patch(f"{URL}/{item_id}", json={"text": "ZQmarker"}),
            client.delete(f"{URL}/{item_id}"),
        ):
            assert response.status_code == 404
            assert response.json()["code"] == "not_found"
            assert "ZQmarker" not in response.text
    for item_id in (0, 2**63):
        assert client.delete(f"{URL}/{item_id}").status_code == 422
    assert _list(client) == two[:1]


@pytest.mark.parametrize("change", ["add", "change"])
def test_a_storage_failure_keeps_the_text_out_of_the_output(
    client: TestClient,
    two: list[tuple[int, str]],
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
    change: str,
) -> None:
    caplog.set_level(logging.DEBUG)
    event = "INSERT" if change == "add" else "UPDATE OF text"
    _sql(
        client,
        f"CREATE TRIGGER forced BEFORE {event} ON presession_item "
        "BEGIN SELECT RAISE(ABORT, 'forced'); END",
    )
    body = {"text": "ZQsecretZQ"}

    if change == "add":
        response = client.post(URL, json=body)
    else:
        response = client.patch(f"{URL}/{two[0][0]}", json=body)

    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    name = "post_item" if change == "add" else "patch_item"
    assert f"{name} failed: IntegrityError" in caplog.text
    everything = response.text + caplog.text + "".join(capfd.readouterr())
    everything += repr([vars(record) for record in caplog.records])
    assert "ZQ" not in everything
    assert _list(client) == two


ROUTES = [
    ("get_items", "GET", URL, "list_items", None),
    ("post_item", "POST", URL, "add_item", {"text": "ZQaskedZQ"}),
    ("post_order", "POST", ORDER, "reorder_items", {"ids": [1]}),
    ("patch_item", "PATCH", f"{URL}/1", "change_item", {"text": "ZQaskedZQ"}),
    ("delete_item", "DELETE", f"{URL}/1", "delete_item", None),
]


@pytest.mark.parametrize(("name", "method", "url", "place", "body"), ROUTES)
def test_no_exception_leaves_a_route(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    name: str,
    method: str,
    url: str,
    place: str,
    body: Any,
) -> None:
    def fail(*args: object) -> None:
        raise OperationalError("SELECT 1", {"text": "ZQparamZQ"}, ValueError("ZQ"))

    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(items, place, fail)

    response = client.request(method, url, json=body)

    assert response.status_code == 500
    [record] = [r for r in caplog.records if r.name == "miles.api.presession"]
    assert record.getMessage() == f"{name} failed: OperationalError"
    assert record.exc_info is None
    assert "ZQ" not in response.text + caplog.text


def test_every_route_is_checked_above() -> None:
    routes = [r for r in presession.router.routes if isinstance(r, APIRoute)]
    assert {r.endpoint.__name__ for r in routes} == {r[0] for r in ROUTES}


@pytest.fixture
def reader(
    two: list[tuple[int, str]], settings: Settings
) -> Iterator[sqlite3.Connection]:
    """Another connection in the middle of a read, so no commit can go through."""
    connection = sqlite3.connect(settings.db_path, isolation_level=None)
    connection.execute("BEGIN")
    connection.execute("SELECT * FROM presession_item").fetchall()
    yield connection
    connection.close()


@pytest.mark.parametrize(
    ("method", "url", "body"),
    [
        ("POST", URL, {"text": "ZQlostZQ"}),
        ("PATCH", f"{URL}/1", {"text": "ZQlostZQ"}),
        ("DELETE", f"{URL}/1", None),
        ("POST", ORDER, {"ids": [2, 1]}),
    ],
)
def test_a_failed_commit_leaves_no_lock_and_no_change(
    client: TestClient,
    two: list[tuple[int, str]],
    settings: Settings,
    reader: sqlite3.Connection,
    method: str,
    url: str,
    body: Any,
) -> None:
    assert client.request(method, url, json=body).status_code == 500
    reader.close()

    other = sqlite3.connect(settings.db_path, timeout=0, isolation_level=None)
    try:
        other.execute("BEGIN IMMEDIATE")
        other.execute("ROLLBACK")
    finally:
        other.close()
    # The pool's next user must not commit the failed change along with its own.
    later = _add(client, "Synthetic later")
    assert _list(client) == [*two, (later, "Synthetic later")]


def _held(client: TestClient, change: Any, request: Any) -> Any:
    """Send ``request`` while ``change`` is made but not yet committed."""
    outcome: list[Any] = []
    with Session(client.app.state.engine) as session:  # type: ignore[attr-defined]
        change(session)
        thread = threading.Thread(target=lambda: outcome.append(request()))
        thread.start()
        thread.join(0.3)
        assert thread.is_alive()
        session.commit()
    thread.join(10)
    assert not thread.is_alive()
    return outcome[0]


def test_two_adds_at_once_get_different_places(client: TestClient) -> None:
    response = _held(
        client,
        lambda session: items.add_item(session, "Synthetic first"),
        lambda: client.post(URL, json={"text": "Synthetic second"}),
    )

    assert response.status_code == 200, response.text
    with Session(client.app.state.engine) as session:  # type: ignore[attr-defined]
        stored = items.list_items(session)
    assert [(row.text, row.position) for row in stored] == [
        ("Synthetic first", 1),
        ("Synthetic second", 2),
    ]


def test_a_reorder_that_meets_an_add_is_refused(
    client: TestClient, two: list[tuple[int, str]]
) -> None:
    response = _held(
        client,
        lambda session: items.add_item(session, "Synthetic third"),
        lambda: client.post(ORDER, json={"ids": [two[1][0], two[0][0]]}),
    )

    assert response.status_code == 409
    assert [text for _, text in _list(client)] == [
        "Synthetic one",
        "Synthetic two",
        "Synthetic third",
    ]


def test_a_change_that_meets_a_delete_is_not_found(
    client: TestClient, two: list[tuple[int, str]]
) -> None:
    item_id = two[0][0]

    response = _held(
        client,
        lambda session: items.delete_item(session, item_id),
        lambda: client.patch(f"{URL}/{item_id}", json={"text": "Synthetic"}),
    )

    assert response.status_code == 404


def test_the_service_never_commits(client: TestClient) -> None:
    with Session(client.app.state.engine) as session:  # type: ignore[attr-defined]
        items.add_item(session, "Synthetic")
        session.rollback()
        assert session.get(PresessionItem, 1) is None


def test_every_write_goes_through_the_commit_guard(
    client: TestClient,
    two: list[tuple[int, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    committed: list[Session] = []

    def guard(session: Session) -> None:
        committed.append(session)
        session.commit()

    monkeypatch.setattr(presession, "guarded_commit", guard)
    (first, _), (second, _) = two

    _add(client, "Synthetic three")
    assert len(committed) == 1
    client.patch(f"{URL}/{first}", json={"text": "Synthetic"})
    assert len(committed) == 2
    client.delete(f"{URL}/{second}")
    assert len(committed) == 3
    ids = [item_id for item_id, _ in _list(client)]
    client.post(ORDER, json={"ids": ids[::-1]})
    assert len(committed) == 4
