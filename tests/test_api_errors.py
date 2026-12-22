"""Tests for the MILES error body (test-only routes, invented values)."""

from collections.abc import Iterator
from enum import Enum
from typing import Annotated, Literal

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

from conftest import BASE_URL
from miles.api import errors

MARKER = "synthetic-input-that-must-not-echo"
CUSTOM_TYPE = "test_rotation_empty"
CUSTOM_TEXT = "A rotation needs at least one item."


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, Field(min_length=1, max_length=40)]


class Rotation(BaseModel):
    kind: Literal["rotation"]
    items: list[Item]
    empty_ok: bool = True

    @model_validator(mode="after")
    def _needs_items(self) -> Rotation:
        if not self.empty_ok and not self.items:
            raise PydanticCustomError(CUSTOM_TYPE, CUSTOM_TEXT)
        return self


class Fixed(BaseModel):
    kind: Literal["fixed"]
    count: int


class Mode(BaseModel):
    kind: Literal["mode"]
    states: list[str]
    inner: Annotated[Rotation | Fixed, Field(discriminator="kind")] | None = None

    @field_validator("states")
    @classmethod
    def _no_marker(cls, states: list[str]) -> list[str]:
        for state in states:
            if state.startswith("synthetic"):
                raise ValueError(f"bad state {state}")
        return states


class Colour(Enum):
    RED = "red"
    BLUE = "blue"


Definition = Annotated[Rotation | Mode, Field(discriminator="kind")]


class Body(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=10)]
    size: Annotated[int, Field(ge=1, le=100)] = 1
    tags: list[Item] = []
    level: Literal["low", "high"] = "low"
    definition: Definition | None = None
    flag: bool = False
    ratio: float = 0.0
    cap: Annotated[float, Field(gt=0, lt=10)] = 1.0
    few: Annotated[list[int], Field(min_length=1, max_length=2)] = [1]
    counts: dict[str, int] = {}
    colour: Colour = Colour.RED
    nothing: None = None


@pytest.fixture
def api(app: FastAPI) -> FastAPI:
    router = APIRouter(prefix="/api")

    @router.post("/test-body")
    def take_body(body: Body) -> dict[str, str]:
        return {"ok": "yes"}

    @router.post("/test-union")
    def take_union(body: Definition) -> dict[str, str]:
        return {"ok": "yes"}

    @router.get("/test-query")
    def take_query(limit: int = 10) -> dict[str, int]:
        return {"limit": limit}

    app.include_router(router)
    return app


@pytest.fixture
def api_client(api: FastAPI) -> Iterator[TestClient]:
    with TestClient(api, base_url=BASE_URL) as client:
        yield client


def _errors(client: TestClient, path: str, **kwargs: object) -> list[dict]:
    response = client.post(path, **kwargs)
    assert response.status_code == 422
    assert MARKER not in response.text
    body = response.json()
    assert set(body) == {"detail", "code", "errors"}
    assert body["detail"] == "The request isn't valid."
    assert body["code"] == "validation_failed"
    for entry in body["errors"]:
        assert set(entry) == {"loc", "msg", "type"}
    return body["errors"]


def _one(client: TestClient, json: object, path: str = "/api/test-body") -> dict:
    entries = _errors(client, path, json=json)
    assert len(entries) == 1
    return entries[0]


def test_a_wrong_field_gets_the_miles_body(api_client: TestClient) -> None:
    response = api_client.post("/api/test-body", json={"name": "", "size": 0})
    assert response.status_code == 422
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {
        "detail": "The request isn't valid.",
        "code": "validation_failed",
        "errors": [
            {
                "loc": ["name"],
                "msg": "String should have at least 1 character",
                "type": "string_too_short",
            },
            {
                "loc": ["size"],
                "msg": "Input should be greater than or equal to 1",
                "type": "greater_than_equal",
            },
        ],
    }


@pytest.mark.parametrize(
    ("json", "path", "loc", "error_type"),
    [
        ({"name": MARKER}, "/api/test-body", ["name"], "string_too_long"),
        (
            {"name": "x", "tags": [{"id": "a"}, {}]},
            "/api/test-body",
            ["tags", 1, "id"],
            "missing",
        ),
        (
            {"name": "x", "definition": {"kind": "mode", "states": 5}},
            "/api/test-body",
            ["definition", "states"],
            "list_type",
        ),
        (
            {"name": "x", "definition": {"kind": "rotation", "items": [{"id": ""}]}},
            "/api/test-body",
            ["definition", "items", 0, "id"],
            "string_too_short",
        ),
        (
            {
                "name": "x",
                "definition": {"kind": "rotation", "items": [{"id": "a"}, {}]},
            },
            "/api/test-body",
            ["definition", "items", 1, "id"],
            "missing",
        ),
        (
            {"name": "x", "definition": {"kind": "rotation"}},
            "/api/test-body",
            ["definition", "items"],
            "missing",
        ),
        (
            {"kind": "rotation", "items": [{"id": ""}]},
            "/api/test-union",
            ["items", 0, "id"],
            "string_too_short",
        ),
        (
            {
                "name": "x",
                "definition": {
                    "kind": "mode",
                    "states": [],
                    "inner": {"kind": "rotation", "items": [{"id": "a"}, {}]},
                },
            },
            "/api/test-body",
            ["definition", "inner", "items", 1, "id"],
            "missing",
        ),
        (
            {
                "name": "x",
                "definition": {
                    "kind": "mode",
                    "states": [],
                    "inner": {"kind": "fixed", "count": MARKER},
                },
            },
            "/api/test-body",
            ["definition", "inner", "count"],
            "int_parsing",
        ),
    ],
)
def test_loc_is_a_path_into_the_json(
    api_client: TestClient, json: object, path: str, loc: list, error_type: str
) -> None:
    entry = _one(api_client, json, path)
    assert entry["loc"] == loc
    assert entry["type"] == error_type


def test_a_custom_error_ends_at_the_union_field(api_client: TestClient) -> None:
    json = {
        "name": "x",
        "definition": {"kind": "rotation", "items": [], "empty_ok": False},
    }
    assert _one(api_client, json) == {
        "loc": ["definition"],
        "msg": CUSTOM_TEXT,
        "type": CUSTOM_TYPE,
    }


@pytest.mark.parametrize(
    ("definition", "error_type"),
    [
        ({"items": []}, "union_tag_not_found"),
        ({"kind": MARKER, "items": []}, "union_tag_invalid"),
    ],
)
def test_a_missing_or_unknown_tag_points_at_the_union(
    api_client: TestClient, definition: dict, error_type: str
) -> None:
    entry = _one(api_client, {"name": "x", "definition": definition})
    assert entry["loc"] == ["definition"]
    assert entry["type"] == error_type
    if error_type == "union_tag_invalid":
        assert entry["msg"] == "This value isn't valid."


def test_a_value_error_gets_the_fallback_message(api_client: TestClient) -> None:
    json = {"name": "x", "definition": {"kind": "mode", "states": [MARKER]}}
    assert _one(api_client, json) == {
        "loc": ["definition", "states"],
        "msg": "This value isn't valid.",
        "type": "value_error",
    }


def test_a_body_that_isnt_json(api_client: TestClient) -> None:
    entries = _errors(
        api_client,
        "/api/test-body",
        content=f'{{"name": "{MARKER}"',
        headers={"content-type": "application/json"},
    )
    assert entries == [
        {"loc": [], "msg": "The body isn't valid JSON.", "type": "json_invalid"}
    ]


def test_a_list_where_an_object_is_expected(api_client: TestClient) -> None:
    entry = _one(api_client, [MARKER])
    assert entry["loc"] == []
    assert entry["type"] == "model_attributes_type"


def test_a_bad_query_value_keeps_its_first_segment(api_client: TestClient) -> None:
    response = api_client.get("/api/test-query", params={"limit": MARKER})
    assert response.status_code == 422
    assert MARKER not in response.text
    assert response.json()["errors"] == [
        {
            "loc": ["query", "limit"],
            "msg": "Input should be a valid integer, unable to parse string as an "
            "integer",
            "type": "int_parsing",
        }
    ]


@pytest.mark.parametrize(
    ("json", "error_type"),
    [
        ({"name": "x", "tags": [{"id": "a", "extra": MARKER}]}, "extra_forbidden"),
        ({"name": 5}, "string_type"),
        ({"name": MARKER}, "string_too_long"),
        ({"name": ""}, "string_too_short"),
        ({"name": "x", "size": MARKER}, "int_parsing"),
        ({"name": "x", "size": 1.5}, "int_from_float"),
        ({"name": "x", "size": [MARKER]}, "int_type"),
        ({"name": "x", "size": 0}, "greater_than_equal"),
        ({"name": "x", "ratio": MARKER}, "float_parsing"),
        ({"name": "x", "ratio": [MARKER]}, "float_type"),
        ({"name": "x", "flag": MARKER}, "bool_parsing"),
        ({"name": "x", "flag": [MARKER]}, "bool_type"),
        ({"name": "x", "tags": MARKER}, "list_type"),
        ({"name": "x", "size": 101}, "less_than_equal"),
        ({"name": "x", "cap": 0}, "greater_than"),
        ({"name": "x", "cap": 10}, "less_than"),
        ({"name": "x", "few": []}, "too_short"),
        ({"name": "x", "few": [1, 2, 3]}, "too_long"),
        ({"name": "x", "counts": [MARKER]}, "dict_type"),
        ({"name": "x", "colour": MARKER}, "enum"),
        ({"name": "x", "nothing": MARKER}, "none_required"),
        ({"name": "x", "level": MARKER}, "literal_error"),
        ({"name": "x", "definition": MARKER}, "model_attributes_type"),
        ({}, "missing"),
    ],
)
def test_safe_messages_never_quote_the_input(
    api_client: TestClient, json: dict, error_type: str
) -> None:
    entries = _errors(api_client, "/api/test-body", json=json)
    assert [entry["type"] for entry in entries] == [error_type]
    assert error_type in errors.SAFE_TYPES


def test_pydantic_types_are_known() -> None:
    assert errors.PYDANTIC_TYPES
    assert {"value_error", "union_tag_invalid", "missing"} <= errors.PYDANTIC_TYPES
    assert errors.SAFE_TYPES <= errors.PYDANTIC_TYPES


@pytest.mark.parametrize(
    ("method", "path", "status", "detail"),
    [
        ("GET", "/api/no-such-route", 404, "Not Found"),
        ("GET", "/api/test-body", 405, "Method Not Allowed"),
    ],
)
def test_other_errors_keep_fastapis_body(
    api_client: TestClient, method: str, path: str, status: int, detail: str
) -> None:
    response = api_client.request(method, path)
    assert response.status_code == status
    assert response.json() == {"detail": detail}


# The pure functions


@pytest.mark.parametrize(
    ("loc", "body", "error_type", "expected"),
    [
        (("query", "limit"), None, "int_parsing", ["query", "limit"]),
        (("body", 1), "{", "json_invalid", []),
        (("body",), [], "model_attributes_type", []),
        (("body", "a"), {"a": 1}, "int_type", ["a"]),
        (("body", "a", "tag", "b"), {"a": {"b": 1}}, "int_type", ["a", "b"]),
        (("body", "a", "tag"), {"a": {}}, "custom", ["a"]),
        (("body", "a", "b"), {"a": {}}, "missing", ["a", "b"]),
        (("body", "a", "tag", "b"), {"a": {}}, "missing", ["a", "b"]),
        (("body", "a", 3, "b"), {"a": [1]}, "missing", ["a", 3, "b"]),
        (("body", "a", "b"), {"a": 5}, "int_type", ["a", "b"]),
    ],
)
def test_clean_loc(loc: tuple, body: object, error_type: str, expected: list) -> None:
    assert errors.clean_loc(loc, body, error_type) == expected


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        ({"type": "json_invalid", "msg": MARKER}, "The body isn't valid JSON."),
        ({"type": "missing", "msg": "Field required"}, "Field required"),
        ({"type": "value_error", "msg": MARKER}, "This value isn't valid."),
        ({"type": "union_tag_invalid", "msg": MARKER}, "This value isn't valid."),
        ({"type": "miles_own", "msg": "Fixed text."}, "Fixed text."),
    ],
)
def test_clean_msg(error: dict, expected: str) -> None:
    assert errors.clean_msg(error) == expected


def test_not_found_is_a_404_with_the_miles_body() -> None:
    response = errors.not_found("There is no such thing.")
    assert response.status_code == 404
    assert response.body == b'{"detail":"There is no such thing.","code":"not_found"}'


def test_error_response_leaves_out_errors() -> None:
    response = errors.error_response(409, "some_code", "Something clashed.")
    assert response.status_code == 409
    assert response.body == b'{"detail":"Something clashed.","code":"some_code"}'
