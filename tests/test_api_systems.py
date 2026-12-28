"""``/api/systems`` and ``/api/active-system``. Invented systems only."""

import threading
from typing import Any

import pytest
from fastapi.testclient import TestClient

from miles.systems import service

FIELDS = [
    "id",
    "uid",
    "parent_id",
    "name",
    "description",
    "archived_at",
    "version",
    "is_active",
    "created_at",
    "updated_at",
]
MARKER = "zzmarkerzz"


def _make(client: TestClient, name: str = "Sample household", **more: Any) -> dict:
    response = client.post("/api/systems", json={"name": name, **more})
    assert response.status_code == 201, response.text
    assert list(response.json()) == FIELDS
    return response.json()


def _get(client: TestClient, system_id: int, query: str = "") -> dict:
    response = client.get(f"/api/systems/{system_id}{query}")
    assert response.status_code == 200, response.text
    return response.json()


def _names(client: TestClient, query: str = "") -> list[str]:
    response = client.get(f"/api/systems{query}")
    assert response.status_code == 200, response.text
    return [system["name"] for system in response.json()["systems"]]


def _put(client: TestClient, system_id: int, version: int, **more: Any) -> Any:
    body = {"expected_version": version, "name": "Renamed", "description": "", **more}
    return client.put(f"/api/systems/{system_id}", json=body)


def _archive(client: TestClient, system_id: int, version: int) -> Any:
    url = f"/api/systems/{system_id}/archive"
    return client.post(url, json={"expected_version": version})


def _unarchive(client: TestClient, system_id: int, version: int) -> Any:
    url = f"/api/systems/{system_id}/unarchive"
    return client.post(url, json={"expected_version": version})


def _activate(client: TestClient, system_id: int | None) -> Any:
    return client.put("/api/active-system", json={"system_id": system_id})


def _active(client: TestClient) -> int | None:
    response = client.get("/api/active-system")
    assert response.status_code == 200
    assert list(response.json()) == ["system_id"]
    return response.json()["system_id"]


def _assert_refused(response: Any, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == code
    assert isinstance(body["detail"], str)
    assert ("errors" in body) is (status == 422)


def test_create_read_and_change_a_system(client: TestClient) -> None:
    made = _make(client, "  Sample household  ", description=" kept as sent ")
    assert (made["name"], made["description"]) == (
        "Sample household",
        " kept as sent ",
    )
    assert (made["version"], made["parent_id"], made["archived_at"]) == (1, None, None)
    detail = _get(client, made["id"])
    assert detail == {"system": made, "sub_systems": [], "primitives": []}

    response = _put(client, made["id"], 1, name=" New name ", description="New text")
    assert response.status_code == 200, response.text
    changed = response.json()
    assert (changed["name"], changed["description"], changed["version"]) == (
        "New name",
        "New text",
        2,
    )
    assert _get(client, made["id"])["system"] == changed


def test_the_list_is_flat_and_in_creation_order(client: TestClient) -> None:
    one = _make(client, "One")
    _make(client, "Two")
    child = _make(client, "One child", parent_id=one["id"])
    assert child["parent_id"] == one["id"]
    assert _names(client) == ["One", "Two", "One child"]
    detail = _get(client, one["id"])
    assert [s["name"] for s in detail["sub_systems"]] == ["One child"]


@pytest.mark.parametrize(
    ("body", "loc", "error_type"),
    [
        ({"name": ""}, ["name"], "name_empty"),
        ({"name": " \t\u00a0 "}, ["name"], "name_empty"),
        ({"name": "n" * 121}, ["name"], "name_too_long"),
        ({"name": "ok", "description": "d" * 2001}, ["description"],
         "description_too_long"),
        ({}, ["name"], "missing"),
        ({"name": "ok", MARKER: 1}, [MARKER], "extra_forbidden"),
        ({"name": "ok", "parent_id": "1"}, ["parent_id"], "int_type"),
        ({"name": "ok", "parent_id": 2**63}, ["parent_id"], "less_than_equal"),
    ],
)  # fmt: skip
def test_an_invalid_new_system_is_refused_and_not_stored(
    client: TestClient, body: dict, loc: list, error_type: str
) -> None:
    response = client.post("/api/systems", json=body)
    _assert_refused(response, 422, "validation_failed")
    assert [(e["loc"], e["type"]) for e in response.json()["errors"]] == [
        (loc, error_type)
    ]
    assert _names(client, "?include_archived=true") == []


def test_the_longest_name_and_description_are_accepted(client: TestClient) -> None:
    made = _make(client, f"  {'n' * 120}  ", description="d" * 2000)
    assert (len(made["name"]), len(made["description"])) == (120, 2000)


def test_a_refusal_never_repeats_what_was_sent(client: TestClient) -> None:
    made = _make(client)
    long = MARKER * 300
    for response in (
        client.post("/api/systems", json={"name": long, "description": long}),
        _put(client, made["id"], 1, name=long, description=long),
    ):
        _assert_refused(response, 422, "validation_failed")
        assert len(response.json()["errors"]) == 2
        assert MARKER not in response.text


def test_only_one_level_of_sub_systems(client: TestClient) -> None:
    top = _make(client, "Top")
    child = _make(client, "Child", parent_id=top["id"])
    response = client.post(
        "/api/systems", json={"name": "Grandchild", "parent_id": child["id"]}
    )
    _assert_refused(response, 409, "not_top_level")
    response = client.post("/api/systems", json={"name": "Lost", "parent_id": 999})
    _assert_refused(response, 404, "not_found")
    assert _names(client) == ["Top", "Child"]


def test_the_parent_cannot_change(client: TestClient) -> None:
    top = _make(client, "Top")
    other = _make(client, "Other")
    child = _make(client, "Child", parent_id=top["id"])
    response = _put(client, child["id"], 1, parent_id=other["id"])
    _assert_refused(response, 422, "validation_failed")
    assert _get(client, child["id"])["system"] == child


def test_every_route_that_names_a_missing_system_is_a_404(
    client: TestClient,
) -> None:
    for response in (
        client.get("/api/systems/999"),
        _put(client, 999, 1),
        _archive(client, 999, 1),
        _unarchive(client, 999, 1),
        _activate(client, 999),
    ):
        _assert_refused(response, 404, "not_found")


def test_archiving_hides_a_system_and_its_sub_systems(client: TestClient) -> None:
    top = _make(client, "Top")
    child = _make(client, "Child", parent_id=top["id"])
    _make(client, "Other")
    response = _archive(client, top["id"], 1)
    assert response.status_code == 200, response.text
    assert response.json()["archived_at"].endswith("Z")
    assert response.json()["version"] == 2

    assert _names(client) == ["Other"]
    assert _names(client, "?include_archived=true") == ["Top", "Child", "Other"]
    # The system itself is still answered, so it can be unarchived.
    assert _get(client, top["id"])["system"]["version"] == 2
    assert _get(client, top["id"])["sub_systems"] == []
    shown = _get(client, top["id"], "?include_archived=true")["sub_systems"]
    assert shown == [child]  # Its own flag and version are untouched.

    response = _unarchive(client, top["id"], 2)
    assert response.status_code == 200, response.text
    assert (response.json()["archived_at"], response.json()["version"]) == (None, 3)
    assert _names(client) == ["Top", "Child", "Other"]


def test_an_archived_system_refuses_every_write_but_unarchive(
    client: TestClient,
) -> None:
    top = _make(client, "Top")
    assert _archive(client, top["id"], 1).status_code == 200
    for response in (
        _put(client, top["id"], 2),
        _archive(client, top["id"], 2),
        client.post("/api/systems", json={"name": "Child", "parent_id": top["id"]}),
        _activate(client, top["id"]),
    ):
        _assert_refused(response, 409, "archived")
    stored = _get(client, top["id"])["system"]
    assert (stored["name"], stored["version"]) == ("Top", 2)
    assert _names(client, "?include_archived=true") == ["Top"]
    assert _active(client) is None


def test_a_sub_system_is_archived_through_its_parent(client: TestClient) -> None:
    top = _make(client, "Top")
    child = _make(client, "Child", parent_id=top["id"])
    assert _archive(client, top["id"], 1).status_code == 200
    _assert_refused(_put(client, child["id"], 1), 409, "archived")
    _assert_refused(_archive(client, child["id"], 1), 409, "archived")
    assert _get(client, child["id"])["system"] == child
    # Unarchive is still allowed, and the parent still hides it.
    assert _unarchive(client, child["id"], 1).status_code == 200
    assert _names(client) == []


def test_a_sub_system_can_be_archived_by_itself(client: TestClient) -> None:
    top = _make(client, "Top")
    child = _make(client, "Child", parent_id=top["id"])
    assert _archive(client, child["id"], 1).status_code == 200
    assert _names(client) == ["Top"]
    assert _get(client, top["id"])["sub_systems"] == []
    _assert_refused(_put(client, child["id"], 2), 409, "archived")
    assert _put(client, top["id"], 1).status_code == 200
    assert _unarchive(client, child["id"], 2).status_code == 200
    assert _names(client) == ["Renamed", "Child"]


def test_the_active_system_is_set_replaced_and_cleared(client: TestClient) -> None:
    one = _make(client, "One")
    two = _make(client, "Two")
    assert _active(client) is None
    for target in (one["id"], two["id"], two["id"]):
        response = _activate(client, target)
        assert (response.status_code, response.json()) == (200, {"system_id": target})
        assert _active(client) == target
        listed = client.get("/api/systems").json()["systems"]
        assert [s["id"] for s in listed if s["is_active"]] == [target]
        assert _get(client, target)["system"]["is_active"] is True
    # Pointing at a system doesn't change it.
    assert _get(client, one["id"])["system"]["version"] == 1
    assert _activate(client, None).json() == {"system_id": None}
    assert _active(client) is None
    assert _activate(client, one["id"]).status_code == 200
    assert _active(client) == one["id"]


def test_the_active_system_is_top_level_and_cannot_be_archived(
    client: TestClient,
) -> None:
    top = _make(client, "Top")
    child = _make(client, "Child", parent_id=top["id"])
    assert _activate(client, top["id"]).status_code == 200
    _assert_refused(_activate(client, child["id"]), 409, "not_top_level")
    _assert_refused(_archive(client, top["id"], 1), 409, "system_is_active")
    assert _get(client, top["id"])["system"]["archived_at"] is None
    assert _active(client) == top["id"]
    # It can still be edited, and its sub-system archived.
    assert _put(client, top["id"], 1).json()["is_active"] is True
    assert _archive(client, child["id"], 1).status_code == 200
    assert _activate(client, None).status_code == 200
    assert _archive(client, top["id"], 2).status_code == 200


@pytest.mark.parametrize("write", [_put, _archive, _unarchive])
def test_the_same_expected_version_changes_a_system_once(
    client: TestClient, write: Any
) -> None:
    made = _make(client)
    assert write(client, made["id"], 1).status_code == 200
    after = _get(client, made["id"])["system"]
    _assert_refused(write(client, made["id"], 1), 409, "stale_write")
    _assert_refused(write(client, made["id"], 3), 409, "stale_write")
    assert _get(client, made["id"])["system"] == after
    assert after["version"] == 2


def test_two_requests_at_once_change_a_system_once(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = _make(client)
    together = threading.Barrier(2, timeout=10)
    update = service.update_system

    def meet_first(*args: Any) -> Any:
        together.wait()
        return update(*args)

    monkeypatch.setattr(service, "update_system", meet_first)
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
    assert _get(client, made["id"])["system"]["version"] == 2


@pytest.mark.parametrize(
    ("method", "url", "body"),
    [
        ("put", "/api/systems/1", {"name": "x", "description": ""}),
        ("put", "/api/systems/1", {"expected_version": 1, "name": "x"}),
        ("put", "/api/systems/1", {"expected_version": "1", "name": "x",
                                   "description": ""}),
        ("post", "/api/systems/1/archive", {}),
        ("post", "/api/systems/1/unarchive", {"expected_version": 0}),
        ("put", "/api/active-system", {}),
        ("put", "/api/active-system", {"system_id": True}),
        ("get", "/api/systems/0", None),
        ("get", f"/api/systems/{2**63}", None),
    ],
)  # fmt: skip
def test_a_malformed_request_is_a_422(
    client: TestClient, method: str, url: str, body: dict | None
) -> None:
    made = _make(client)
    response = client.request(method, url, json=body)
    _assert_refused(response, 422, "validation_failed")
    assert _get(client, made["id"])["system"] == made


def test_no_route_deletes(client: TestClient) -> None:
    made = _make(client)
    for url in (f"/api/systems/{made['id']}", "/api/active-system"):
        assert client.delete(url).status_code == 405
