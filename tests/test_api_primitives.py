"""``/api/primitives`` and rotations. Invented systems only."""

import json
import threading
from dataclasses import replace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from conftest import BASE_URL
from miles.api import create_app
from miles.config import Settings
from miles.systems import kinds, service
from miles.systems.errors import SystemsError

FIELDS = [
    "id",
    "uid",
    "system_id",
    "kind",
    "name",
    "notes",
    "definition",
    "state",
    "derived",
    "definition_version",
    "state_version",
    "archived_at",
    "created_at",
    "updated_at",
]
MARKER = "zzmarkerzz"


def _definition(ids: str = "a b c", **more: Any) -> dict:
    items = [{"id": i, "label": f"Item {i}", "available": True} for i in ids.split()]
    return {"kind": "rotation", "schema_version": 1, "items": items, **more}


def _system(client: TestClient, **more: Any) -> int:
    response = client.post("/api/systems", json={"name": "Sample household", **more})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _post(client: TestClient, system_id: int, definition: Any, **more: Any) -> Any:
    body = {"name": "Sample rotation", "definition": definition, **more}
    return client.post(f"/api/systems/{system_id}/primitives", json=body)


def _make(client: TestClient, ids: str = "a b c", system_id: int = 0) -> dict:
    response = _post(client, system_id or _system(client), _definition(ids))
    assert response.status_code == 201, response.text
    assert list(response.json()) == FIELDS
    return response.json()


def _get(client: TestClient, primitive_id: int) -> dict:
    response = client.get(f"/api/primitives/{primitive_id}")
    assert response.status_code == 200, response.text
    return response.json()


def _put(
    client: TestClient, primitive_id: int, version: int, ids: str = "a b c", **more: Any
) -> Any:
    body = {
        "expected_definition_version": version,
        "name": "Renamed",
        "notes": "",
        "definition": _definition(ids),
        **more,
    }
    return client.put(f"/api/primitives/{primitive_id}", json=body)


def _archive(client: TestClient, primitive_id: int, version: int) -> Any:
    url = f"/api/primitives/{primitive_id}/archive"
    return client.post(url, json={"expected_definition_version": version})


def _unarchive(client: TestClient, primitive_id: int, version: int) -> Any:
    url = f"/api/primitives/{primitive_id}/unarchive"
    return client.post(url, json={"expected_definition_version": version})


def _listed(client: TestClient, system_id: int, query: str = "") -> list[int]:
    response = client.get(f"/api/systems/{system_id}{query}")
    assert response.status_code == 200, response.text
    return [primitive["id"] for primitive in response.json()["primitives"]]


def _stored_rows(app: FastAPI) -> list[tuple]:
    with app.state.engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(text("SELECT * FROM system_primitive"))
        ]


def _run_sql(app: FastAPI, sql: str, **values: Any) -> None:
    with app.state.engine.begin() as connection:
        connection.execute(text(sql), values)


def _set_cursor(app: FastAPI, primitive_id: int, item_id: str | None) -> None:
    # Puts the cursor anywhere in one step.
    _run_sql(
        app,
        "UPDATE system_primitive SET state = :state WHERE id = :id",
        state=json.dumps({"cursor_item_id": item_id}),
        id=primitive_id,
    )


def _assert_refused(response: Any, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == code
    assert isinstance(body["detail"], str)
    assert ("errors" in body) is (status == 422)


def test_create_and_read_a_rotation(client: TestClient) -> None:
    system_id = _system(client)
    definition = _definition()
    definition["items"][0]["label"] = "  Item a  "
    definition["items"][0]["available"] = False
    response = _post(client, system_id, definition, name="  Sample rotation  ")
    assert response.status_code == 201, response.text
    made = response.json()
    assert (made["system_id"], made["kind"]) == (system_id, "rotation")
    assert (made["name"], made["notes"]) == ("Sample rotation", "")
    assert made["definition"]["items"][0]["label"] == "Item a"
    # The first item, although it isn't available.
    assert made["state"] == {"cursor_item_id": "a"}
    assert made["derived"] == {"next_item_id": "b"}
    assert (made["definition_version"], made["state_version"]) == (1, 1)
    assert made["archived_at"] is None
    assert len(made["uid"]) == 32
    assert _get(client, made["id"]) == made


def test_an_empty_rotation_has_a_null_cursor(client: TestClient) -> None:
    made = _make(client, "")
    assert made["state"] == {"cursor_item_id": None}
    assert made["derived"] == {"next_item_id": None}


def test_a_system_lists_its_own_primitives_in_creation_order(
    client: TestClient,
) -> None:
    top = _system(client)
    child = _system(client, parent_id=top)
    one = _make(client, system_id=top)
    other = _make(client, system_id=child)
    two = _make(client, system_id=top)
    assert _listed(client, top) == [one["id"], two["id"]]
    assert _listed(client, child) == [other["id"]]
    detail = client.get(f"/api/systems/{top}").json()
    assert detail["primitives"][0] == one


def _bad(path: list, value: Any) -> dict:
    definition = _definition("a b")
    target: Any = definition
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    return definition


def _without(key: str) -> dict:
    definition = _definition()
    del definition[key]
    return definition


INVALID = [
    (_bad(["extra"], MARKER), ["definition", "extra"], "extra_forbidden"),
    (_bad(["items", 1, "extra"], 1), ["definition", "items", 1, "extra"],
     "extra_forbidden"),
    (_bad(["items", 1, "id"], "a"), ["definition", "items", 1, "id"],
     "duplicate_id"),
    (_bad(["items", 1, "id"], MARKER.upper()), ["definition", "items", 1, "id"],
     "string_pattern_mismatch"),
    (_bad(["items", 0, "label"], 3), ["definition", "items", 0, "label"],
     "string_type"),
    (_bad(["items", 0, "available"], 1), ["definition", "items", 0, "available"],
     "bool_type"),
    (_bad(["items"], {}), ["definition", "items"], "list_type"),
    (_bad(["schema_version"], 2), ["definition", "schema_version"],
     "less_than_equal"),
    (_bad(["schema_version"], 0), ["definition", "schema_version"],
     "greater_than_equal"),
    (_bad(["schema_version"], "1"), ["definition", "schema_version"], "int_type"),
    (_bad(["schema_version"], True), ["definition", "schema_version"], "int_type"),
    (_bad(["schema_version"], 1.0), ["definition", "schema_version"], "int_type"),
    (_bad(["rotation"], 1), ["definition", "rotation"], "extra_forbidden"),
    (_without("schema_version"), ["definition", "schema_version"], "missing"),
    (_without("items"), ["definition", "items"], "missing"),
    (_without("kind"), ["definition"], "union_tag_not_found"),
    (_bad(["kind"], MARKER), ["definition"], "union_tag_invalid"),
    (_definition(" ".join(f"i{n}" for n in range(201))), ["definition", "items"],
     "too_long"),
]  # fmt: skip


@pytest.mark.parametrize(("definition", "loc", "error_type"), INVALID)
def test_an_invalid_definition_is_refused_and_not_stored(
    client: TestClient,
    app: FastAPI,
    definition: dict,
    loc: list,
    error_type: str,
) -> None:
    made = _make(client)
    before = _stored_rows(client.app)
    for response in (
        _post(client, made["system_id"], definition),
        _put(client, made["id"], 1, definition=definition),
    ):
        _assert_refused(response, 422, "validation_failed")
        assert [(e["loc"], e["type"]) for e in response.json()["errors"]] == [
            (loc, error_type)
        ]
        assert MARKER not in response.text
        assert MARKER.upper() not in response.text
    assert _stored_rows(client.app) == before


def test_a_field_named_like_the_kind_gets_no_tag_in_a_loc(client: TestClient) -> None:
    definition = {"kind": "rotation", "schema_version": 1, "rotation": {"items": []}}
    response = _post(client, _system(client), definition)
    _assert_refused(response, 422, "validation_failed")
    assert [e["loc"] for e in response.json()["errors"]] == [
        ["definition", "items"],
        ["definition", "rotation"],
    ]


@pytest.mark.parametrize(
    ("more", "loc", "error_type"),
    [
        ({"name": "  "}, ["name"], "name_empty"),
        ({"name": "n" * 121}, ["name"], "name_too_long"),
        ({"notes": "n" * 2001}, ["notes"], "notes_too_long"),
        ({"notes": "a\0"}, ["notes"], "broken_character"),
    ],
)
def test_an_invalid_name_or_notes_is_refused_and_not_stored(
    client: TestClient, more: dict, loc: list, error_type: str
) -> None:
    made = _make(client)
    before = _stored_rows(client.app)
    for response in (
        _post(client, made["system_id"], _definition(), **more),
        _put(client, made["id"], 1, **more),
    ):
        _assert_refused(response, 422, "validation_failed")
        assert [(e["loc"], e["type"]) for e in response.json()["errors"]] == [
            (loc, error_type)
        ]
    assert _stored_rows(client.app) == before


def test_the_longest_name_and_notes_are_accepted(client: TestClient) -> None:
    system_id = _system(client)
    response = _post(client, system_id, _definition(), name="n" * 120, notes="x" * 2000)
    assert response.status_code == 201, response.text


def test_an_edit_survives_a_restart(settings: Settings) -> None:
    with TestClient(create_app(settings), base_url=BASE_URL) as client:
        made = _make(client)
        response = _put(client, made["id"], 1, "c a", notes="New notes")
        assert response.status_code == 200, response.text
        edited = response.json()
    with TestClient(create_app(settings), base_url=BASE_URL) as client:
        stored = _get(client, made["id"])
    assert stored == edited
    assert (stored["name"], stored["notes"]) == ("Renamed", "New notes")
    assert [item["id"] for item in stored["definition"]["items"]] == ["c", "a"]
    assert stored["definition_version"] == 2


@pytest.mark.parametrize(
    ("old", "cursor", "new", "expected"),
    [
        ("a b c", "b", "c b a", "b"),
        ("a b c", "b", "a c", "c"),
        ("a b c", "c", "a b", "a"),
        ("a b c", "b", "", None),
        ("", None, "a b", "a"),
        ("a b c", "b", "a b c d", "b"),
    ],
)
def test_an_edit_keeps_the_cursor_by_the_rule(
    client: TestClient, old: str, cursor: str | None, new: str, expected: str | None
) -> None:
    made = _make(client, old)
    _set_cursor(client.app, made["id"], cursor)
    response = _put(client, made["id"], 1, new)
    assert response.status_code == 200, response.text
    edited = response.json()
    assert edited["state"] == {"cursor_item_id": expected}
    assert edited["derived"] == {"next_item_id": expected}
    assert edited["definition_version"] == 2
    # Raised only when the edit had to move the cursor.
    assert edited["state_version"] == (1 if expected == cursor else 2)
    assert _get(client, made["id"]) == edited


def test_an_edit_is_not_made_stale_by_a_state_change(client: TestClient) -> None:
    made = _make(client)
    _run_sql(client.app, "UPDATE system_primitive SET state_version = 7")
    _set_cursor(client.app, made["id"], "b")
    edited = _put(client, made["id"], 1, "a b c d").json()
    assert (edited["state_version"], edited["state"]) == (7, {"cursor_item_id": "b"})


def test_an_adjusting_edit_checks_the_state_version_it_read(
    client: TestClient,
) -> None:
    made = _make(client)
    _run_sql(
        client.app,
        "CREATE TRIGGER one_step BEFORE UPDATE ON system_primitive "
        "WHEN NEW.state_version != OLD.state_version + 1 "
        "OR NEW.definition_version != OLD.definition_version + 1 "
        "BEGIN SELECT RAISE(ABORT, 'not one step'); END",
    )
    edited = _put(client, made["id"], 1, "b c").json()
    assert (edited["definition_version"], edited["state_version"]) == (2, 2)


@pytest.mark.parametrize("write", [_put, _archive, _unarchive])
def test_the_same_expected_version_changes_a_primitive_once(
    client: TestClient, write: Any
) -> None:
    made = _make(client)
    assert write(client, made["id"], 1).status_code == 200
    after = _get(client, made["id"])
    _assert_refused(write(client, made["id"], 1), 409, "stale_write")
    _assert_refused(write(client, made["id"], 3), 409, "stale_write")
    assert _get(client, made["id"]) == after
    assert after["definition_version"] == 2


def test_two_edits_at_once_change_a_primitive_once(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = _make(client)
    together = threading.Barrier(2, timeout=10)
    update = service.update_primitive

    def meet_first(*args: Any) -> Any:
        together.wait()
        return update(*args)

    monkeypatch.setattr(service, "update_primitive", meet_first)
    answers: list[Any] = []
    threads = [
        threading.Thread(target=lambda: answers.append(_put(client, made["id"], 1)))
        for _ in range(2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert sorted(a.status_code for a in answers) == [200, 409]
    assert _get(client, made["id"])["definition_version"] == 2


def test_an_archived_primitive_refuses_every_write_but_unarchive(
    client: TestClient,
) -> None:
    made = _make(client)
    system_id = made["system_id"]
    response = _archive(client, made["id"], 1)
    assert response.status_code == 200, response.text
    assert response.json()["archived_at"].endswith("Z")
    assert response.json()["definition_version"] == 2
    assert _listed(client, system_id) == []
    assert _listed(client, system_id, "?include_archived=true") == [made["id"]]
    before = _stored_rows(client.app)
    for response in (_put(client, made["id"], 2, "b"), _archive(client, made["id"], 2)):
        _assert_refused(response, 409, "archived")
    assert _stored_rows(client.app) == before
    response = _unarchive(client, made["id"], 2)
    assert response.status_code == 200, response.text
    assert response.json()["archived_at"] is None
    assert _listed(client, system_id) == [made["id"]]


@pytest.mark.parametrize("through_parent", [False, True])
def test_a_primitive_in_an_archived_system_refuses_writes(
    client: TestClient, through_parent: bool
) -> None:
    top = _system(client)
    system_id = _system(client, parent_id=top) if through_parent else top
    made = _make(client, system_id=system_id)
    response = client.post(f"/api/systems/{top}/archive", json={"expected_version": 1})
    assert response.status_code == 200, response.text
    before = _stored_rows(client.app)
    for response in (
        _post(client, system_id, _definition()),
        _put(client, made["id"], 1),
        _archive(client, made["id"], 1),
    ):
        _assert_refused(response, 409, "archived")
    assert _stored_rows(client.app) == before
    assert _listed(client, system_id) == []
    assert _listed(client, system_id, "?include_archived=true") == [made["id"]]
    assert _get(client, made["id"]) == made
    assert _unarchive(client, made["id"], 1).status_code == 200


def test_every_route_that_names_a_missing_thing_is_a_404(client: TestClient) -> None:
    for response in (
        _post(client, 999, _definition()),
        client.get("/api/primitives/999"),
        _put(client, 999, 1),
        _archive(client, 999, 1),
        _unarchive(client, 999, 1),
    ):
        _assert_refused(response, 404, "not_found")


@pytest.mark.parametrize(
    ("method", "url", "body"),
    [
        ("put", "/api/primitives/1", {"name": "x"}),
        ("post", "/api/primitives/1/archive", {}),
        ("post", "/api/primitives/1/unarchive",
         {"expected_definition_version": "1"}),
        ("post", "/api/systems/1/primitives", {"name": "x"}),
        ("get", "/api/primitives/0", None),
        ("get", f"/api/primitives/{2**63}", None),
    ],
)  # fmt: skip
def test_a_malformed_request_is_a_422(
    client: TestClient, method: str, url: str, body: dict | None
) -> None:
    made = _make(client)
    response = client.request(method, url, json=body)
    _assert_refused(response, 422, "validation_failed")
    assert _get(client, made["id"]) == made


def test_an_edit_cannot_change_the_kind(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Only rotation exists, so a stand-in for a second kind.
    monkeypatch.setitem(kinds.KINDS, "other", replace(kinds.KINDS["rotation"]))
    made = _make(client)
    _run_sql(client.app, "UPDATE system_primitive SET kind = 'other'")
    before = _stored_rows(client.app)
    _assert_refused(_put(client, made["id"], 1), 409, "wrong_kind")
    assert _stored_rows(client.app) == before


STORED = json.dumps(_definition())


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("kind", MARKER),
        ("schema_version", 2),
        ("definition", STORED.replace('"schema_version": 1', '"schema_version": 2')),
        ("definition", STORED.replace("Item a", "")),
        ("definition", STORED.replace('"b"', '"a"')),
        ("definition", json.dumps({MARKER: MARKER})),
        ("definition", json.dumps([MARKER])),
        ("state", "{}"),
        ("state", json.dumps({"cursor_item_id": MARKER})),
        ("state", json.dumps({"cursor_item_id": None})),
    ],
)
def test_an_unreadable_stored_row_is_a_500_without_values(
    client: TestClient, column: str, value: Any
) -> None:
    made = _make(client)
    _run_sql(client.app, f"UPDATE system_primitive SET {column} = :v", v=value)
    before = _stored_rows(client.app)
    responses = [
        client.get(f"/api/primitives/{made['id']}"),
        client.get(f"/api/systems/{made['system_id']}"),
        _archive(client, made["id"], 1),
    ]
    if column != "kind":
        responses.append(_put(client, made["id"], 1))
    for response in responses:
        _assert_refused(response, 500, "stored_data_invalid")
        assert MARKER not in response.text
        assert "Item" not in response.text
    assert _stored_rows(client.app) == before


def test_no_route_deletes_a_primitive(client: TestClient) -> None:
    made = _make(client)
    assert client.delete(f"/api/primitives/{made['id']}").status_code == 405


def _act(client: TestClient, primitive_id: int, action: str, version: Any) -> Any:
    url = f"/api/primitives/{primitive_id}/rotation/{action}"
    return client.post(url, json={"expected_state_version": version})


def _done(client: TestClient, primitive_id: int, action: str, version: int) -> dict:
    response = _act(client, primitive_id, action, version)
    assert response.status_code == 200, response.text
    assert list(response.json()) == ["primitive", "result"]
    assert response.json()["primitive"] == _get(client, primitive_id)
    return response.json()


def _make_with(client: TestClient, unavailable: str, ids: str = "a b c") -> dict:
    definition = _definition(ids)
    for item in definition["items"]:
        item["available"] = item["id"] not in unavailable.split()
    return _post(client, _system(client), definition).json()


ACTIONS = ["advance", "skip"]


def test_advancing_goes_round_and_reports_the_wrap(client: TestClient) -> None:
    made = _make(client)
    seen = []
    for version in range(1, 5):
        answer = _done(client, made["id"], "advance", version)
        primitive, result = answer["primitive"], answer["result"]
        seen.append((result["done_item_id"], result["wrapped"]))
        assert result["cursor_moved"] is True
        assert primitive["state_version"] == version + 1
        assert primitive["definition_version"] == 1
        assert primitive["derived"]["next_item_id"] == "bcab"[version - 1]
    assert seen == [("a", False), ("b", False), ("c", True), ("a", False)]


def test_an_unavailable_item_keeps_its_turn_until_skipped(client: TestClient) -> None:
    made = _make_with(client, "b")
    first = _done(client, made["id"], "advance", 1)["primitive"]
    assert first["state"] == {"cursor_item_id": "b"}
    assert first["derived"] == {"next_item_id": "c"}
    for version in (2, 3):
        answer = _done(client, made["id"], "advance", version)
        assert answer["result"] == {
            "done_item_id": "c",
            "cursor_moved": False,
            "wrapped": False,
        }
        assert answer["primitive"]["state"] == {"cursor_item_id": "b"}
        assert answer["primitive"]["state_version"] == version + 1
    # A repeat is refused although the cursor didn't move.
    _assert_refused(_act(client, made["id"], "advance", 3), 409, "stale_write")
    skipped = _done(client, made["id"], "skip", 4)
    assert skipped["result"] == {"skipped_item_id": "b", "wrapped": False}
    assert skipped["primitive"]["state"] == {"cursor_item_id": "c"}
    assert skipped["primitive"]["definition_version"] == 1


@pytest.mark.parametrize("action", ACTIONS)
def test_an_empty_rotation_refuses_both_actions(
    client: TestClient, action: str
) -> None:
    made = _make(client, "")
    before = _stored_rows(client.app)
    _assert_refused(_act(client, made["id"], action, 1), 409, "rotation_empty")
    assert _stored_rows(client.app) == before


def test_with_nothing_available_only_skip_works(client: TestClient) -> None:
    made = _make_with(client, "a b c")
    before = _stored_rows(client.app)
    _assert_refused(_act(client, made["id"], "advance", 1), 409, "no_available_item")
    assert _stored_rows(client.app) == before
    skipped = _done(client, made["id"], "skip", 1)["primitive"]
    assert skipped["state"] == {"cursor_item_id": "b"}


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("second", ACTIONS)
def test_the_same_state_version_changes_the_state_once(
    client: TestClient, action: str, second: str
) -> None:
    made = _make(client)
    _done(client, made["id"], action, 1)
    after = _stored_rows(client.app)
    _assert_refused(_act(client, made["id"], second, 1), 409, "stale_write")
    _assert_refused(_act(client, made["id"], second, 3), 409, "stale_write")
    assert _stored_rows(client.app) == after


@pytest.mark.parametrize("action", ACTIONS)
def test_two_sessions_with_one_state_version_change_it_once(
    client: TestClient, action: str
) -> None:
    made = _make(client)
    act = getattr(service, f"{action}_rotation")
    with Session(client.app.state.engine) as first:
        with Session(client.app.state.engine) as second:
            # Both have read version 1 before either writes.
            for session in (first, second):
                assert service.get_primitive(session, made["id"]).state_version == 1
                session.commit()
            act(first, made["id"], 1)
            first.commit()
            with pytest.raises(SystemsError) as refused:
                act(second, made["id"], 1)
    assert refused.value.code == "stale_write"
    assert _get(client, made["id"])["state"] == {"cursor_item_id": "b"}
    assert _get(client, made["id"])["state_version"] == 2


@pytest.mark.parametrize("action", ACTIONS)
def test_two_actions_at_once_change_the_state_once(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    made = _make(client)
    together = threading.Barrier(2, timeout=10)
    act = getattr(service, f"{action}_rotation")

    def meet_first(*args: Any) -> Any:
        together.wait()
        return act(*args)

    monkeypatch.setattr(service, f"{action}_rotation", meet_first)
    answers: list[Any] = []
    threads = [
        threading.Thread(
            target=lambda: answers.append(_act(client, made["id"], action, 1))
        )
        for _ in range(2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert sorted(a.status_code for a in answers) == [200, 409]
    assert _get(client, made["id"])["state_version"] == 2


def test_an_action_reads_the_definition_after_taking_the_write_lock(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = _make(client)
    read = service._stored

    def read_then_edit(row: Any) -> Any:
        stored = read(row)
        monkeypatch.setattr(service, "_stored", read)
        with client.app.state.engine.connect() as other:
            other.exec_driver_sql("PRAGMA busy_timeout = 0")
            # Another writer can't change the definition in between.
            with pytest.raises(OperationalError, match="locked"):
                other.exec_driver_sql("UPDATE system_primitive SET notes = 'x'")
        return stored

    monkeypatch.setattr(service, "_stored", read_then_edit)
    _done(client, made["id"], "advance", 1)


def test_an_action_takes_the_state_version_not_the_definition_version(
    client: TestClient,
) -> None:
    made = _make(client)
    assert _put(client, made["id"], 1).status_code == 200
    assert _put(client, made["id"], 2).status_code == 200
    primitive = _done(client, made["id"], "advance", 1)["primitive"]
    assert (primitive["definition_version"], primitive["state_version"]) == (3, 2)
    # The edit form that read version 3 can still save.
    assert _put(client, made["id"], 3).status_code == 200


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"expected_state_version": "1"},
        {"expected_state_version": True},
        {"expected_state_version": 0},
        {"expected_state_version": 2**63},
        {"expected_state_version": 1, "expected_definition_version": 1},
    ],
)
def test_an_action_body_is_strict(client: TestClient, action: str, body: dict) -> None:
    made = _make(client)
    before = _stored_rows(client.app)
    url = f"/api/primitives/{made['id']}/rotation/{action}"
    _assert_refused(client.post(url, json=body), 422, "validation_failed")
    assert _stored_rows(client.app) == before


@pytest.mark.parametrize("action", ACTIONS)
def test_an_action_on_no_primitive_is_not_found(
    client: TestClient, action: str
) -> None:
    _assert_refused(_act(client, 99, action, 1), 404, "not_found")


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("archived", ["primitive", "system", "parent"])
def test_an_archived_rotation_refuses_actions(
    client: TestClient, action: str, archived: str
) -> None:
    parent_id = _system(client)
    system_id = _system(client, parent_id=parent_id)
    # Empty, to show that the archive is reported first.
    made = _make(client, "", system_id)
    if archived == "primitive":
        assert _archive(client, made["id"], 1).status_code == 200
    else:
        target = system_id if archived == "system" else parent_id
        url = f"/api/systems/{target}/archive"
        assert client.post(url, json={"expected_version": 1}).status_code == 200
    before = _stored_rows(client.app)
    _assert_refused(_act(client, made["id"], action, 1), 409, "archived")
    _assert_refused(_act(client, made["id"], action, 2), 409, "stale_write")
    assert _stored_rows(client.app) == before


@pytest.mark.parametrize("action", ACTIONS)
def test_an_action_on_another_kind_is_wrong_kind(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    # Only rotation exists, so a stand-in for a second kind.
    monkeypatch.setitem(kinds.KINDS, "other", replace(kinds.KINDS["rotation"]))
    made = _make(client)
    _run_sql(client.app, "UPDATE system_primitive SET kind = 'other'")
    before = _stored_rows(client.app)
    _assert_refused(_act(client, made["id"], action, 1), 409, "wrong_kind")
    assert _stored_rows(client.app) == before


@pytest.mark.parametrize("action", ACTIONS)
def test_an_action_on_an_unreadable_row_is_a_500(
    client: TestClient, action: str
) -> None:
    made = _make(client)
    _set_cursor(client.app, made["id"], MARKER)
    before = _stored_rows(client.app)
    response = _act(client, made["id"], action, 1)
    _assert_refused(response, 500, "stored_data_invalid")
    assert MARKER not in response.text
    assert _stored_rows(client.app) == before


def _node(item_id: str, *items: dict) -> dict:
    return {"id": item_id, "label": f"Item {item_id}", "items": list(items)}


def _waterfall(*items: dict) -> dict:
    return {"kind": "waterfall", "schema_version": 1, "items": list(items)}


def _nested() -> dict:
    return _waterfall(_node("a", _node("b", _node("c"), _node("d"))), _node("e"))


def _make_waterfall(client: TestClient) -> dict:
    response = _post(client, _system(client), _nested())
    assert response.status_code == 201, response.text
    return response.json()


def test_create_edit_and_archive_a_waterfall(settings: Settings) -> None:
    with TestClient(create_app(settings), base_url=BASE_URL) as client:
        made = _make_waterfall(client)
        assert (made["kind"], made["definition"]) == ("waterfall", _nested())
        assert (made["state"], made["derived"]) == ({}, {})
        assert _get(client, made["id"]) == made

        definition = _waterfall(_node("e"), _node("a", _node("b", _node("d"))))
        response = _put(client, made["id"], 1, definition=definition)
        assert response.status_code == 200, response.text
        edited = response.json()
        assert edited["definition"] == definition
        assert (edited["state"], edited["derived"]) == ({}, {})
        assert (edited["definition_version"], edited["state_version"]) == (2, 1)
    with TestClient(create_app(settings), base_url=BASE_URL) as client:
        assert _get(client, made["id"]) == edited
        assert _archive(client, made["id"], 2).json()["archived_at"] is not None
        assert _listed(client, made["system_id"]) == []
        _assert_refused(_put(client, made["id"], 3, definition=definition),
                        409, "archived")  # fmt: skip
        assert _unarchive(client, made["id"], 3).status_code == 200
        assert _listed(client, made["system_id"]) == [made["id"]]


def _broken(path: list, value: Any) -> dict:
    definition = _nested()
    target: Any = definition
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    return definition


TOP = ["items", 0]
SUB = [*TOP, "items", 0]
LEAF = [*SUB, "items", 1]


def _long(prefix: str) -> list[dict]:
    return [_node(f"{prefix}{n}") for n in range(201)]


INVALID_WATERFALLS = [
    ([*LEAF, "items"], [_node("f")], "too_long"),
    # Whatever is below the deepest level is refused without being looked at.
    ([*LEAF, "items"], [MARKER], "too_long"),
    ([*LEAF, "items"], {}, "list_type"),
    # An id used again one level down, two levels down and in another branch.
    ([*SUB, "id"], "a", "duplicate_id"),
    ([*LEAF, "id"], "a", "duplicate_id"),
    (["items", 1, "id"], "d", "duplicate_id"),
    (["extra"], MARKER, "extra_forbidden"),
    ([*TOP, "extra"], MARKER, "extra_forbidden"),
    ([*SUB, "extra"], MARKER, "extra_forbidden"),
    ([*LEAF, "available"], True, "extra_forbidden"),
    (["items"], _long("t"), "too_long"),
    ([*TOP, "items"], _long("s"), "too_long"),
    ([*SUB, "items"], _long("l"), "too_long"),
    ([*LEAF, "label"], " ", "string_too_short"),
    ([*LEAF, "id"], MARKER.upper(), "string_pattern_mismatch"),
    (["schema_version"], 2, "less_than_equal"),
]  # fmt: skip


@pytest.mark.parametrize(("path", "value", "error_type"), INVALID_WATERFALLS)
def test_an_invalid_waterfall_is_refused_and_not_stored(
    client: TestClient, path: list, value: Any, error_type: str
) -> None:
    made = _make_waterfall(client)
    before = _stored_rows(client.app)
    definition = _broken(path, value)
    for response in (
        _post(client, made["system_id"], definition),
        _put(client, made["id"], 1, definition=definition),
    ):
        _assert_refused(response, 422, "validation_failed")
        assert [(e["loc"], e["type"]) for e in response.json()["errors"]] == [
            (["definition", *path], error_type)
        ]
        assert MARKER not in response.text
        assert MARKER.upper() not in response.text
    assert _stored_rows(client.app) == before


@pytest.mark.parametrize("path", [TOP, SUB, LEAF])
def test_every_waterfall_item_needs_its_items(client: TestClient, path: list) -> None:
    definition = _nested()
    target: Any = definition
    for part in path:
        target = target[part]
    del target["items"]
    response = _post(client, _system(client), definition)
    _assert_refused(response, 422, "validation_failed")
    assert [(e["loc"], e["type"]) for e in response.json()["errors"]] == [
        (["definition", *path, "items"], "missing")
    ]


def test_an_edit_cant_turn_one_kind_into_another(client: TestClient) -> None:
    made = _make_waterfall(client)
    rotation = _make(client, system_id=made["system_id"])
    before = _stored_rows(client.app)
    _assert_refused(_put(client, made["id"], 1), 409, "wrong_kind")
    _assert_refused(
        _put(client, rotation["id"], 1, definition=_nested()), 409, "wrong_kind"
    )
    assert _stored_rows(client.app) == before


@pytest.mark.parametrize("action", ["advance", "skip"])
def test_a_waterfall_has_no_rotation_actions(client: TestClient, action: str) -> None:
    made = _make_waterfall(client)
    before = _stored_rows(client.app)
    url = f"/api/primitives/{made['id']}/rotation/{action}"
    response = client.post(url, json={"expected_state_version": 1})
    _assert_refused(response, 409, "wrong_kind")
    assert _stored_rows(client.app) == before


def test_a_stored_waterfall_with_a_state_is_refused(client: TestClient) -> None:
    made = _make_waterfall(client)
    _set_cursor(client.app, made["id"], "a")
    response = client.get(f"/api/primitives/{made['id']}")
    _assert_refused(response, 500, "stored_data_invalid")
