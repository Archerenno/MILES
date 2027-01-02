"""The question routes, ``/api/questions`` (synthetic data only)."""

import ast
import inspect
import json
import logging
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, get_args, get_type_hints

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import OperationalError

from conftest import SRC, imported_names
from fake_claude import FakeClaudeClient
from miles.ai import ask
from miles.ai.ask import (
    AnswerRefused,
    Choice,
    InvalidAnswer,
    mark_announced,
    raise_question,
    read_question,
)
from miles.ai.client import Reply, Turn
from miles.api import create_app, questions
from miles.config import Settings
from miles.db import base
from miles.db import question as question_table
from miles.server import bind_socket, build_server

START = datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC)
HOUR = timedelta(hours=1)
TICK = timedelta(microseconds=1)
URL = "/api/questions"
PENDING = f"{URL}?status=pending"
SINCE = f"{URL}?since=2030-01-01T00:00:00Z"

BREAK = (
    Choice("long", "Two hours"),
    Choice("short", "One hour"),
    Choice("none", "No break"),
)
BREAK_OUT = [
    {"number": 1, "value": "long", "label": "Two hours"},
    {"number": 2, "value": "short", "label": "One hour"},
    {"number": 3, "value": "none", "label": "No break"},
    {"number": 4, "value": "Other", "label": "Other"},
]
LONE_SURROGATE = chr(0xD83D)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


class NeverSends(FakeClaudeClient):
    def send(
        self, *, model: str, system: str, messages: Sequence[Turn], max_tokens: int
    ) -> Reply:
        pytest.fail("a Claude call was made")


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(base, "utc_now", clock)
    return clock


def _started(app: FastAPI) -> TestClient:
    return TestClient(app, base_url="http://127.0.0.1")


@pytest.fixture
def api(app: FastAPI) -> Iterator[TestClient]:
    """The started app, with no key and no Claude client."""
    with _started(app) as client:
        yield client


@pytest.fixture(params=["no key", "a client that must not be called"])
def free(
    request: pytest.FixtureRequest, settings: Settings, engine: Engine
) -> Iterator[TestClient]:
    """A started app, with and without a client. Checks that no call was made."""
    fake = None if request.param == "no key" else NeverSends()
    with _started(create_app(settings, claude_client=fake)) as client:
        yield client
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM ai_call")) == 0


def _ask(engine: Engine, **overrides: Any) -> int:
    values: dict[str, Any] = {
        "source": "synthetic_plan",
        "prompt": "How long is the break?",
        "choices": BREAK,
    }
    question = raise_question(engine, **(values | overrides))
    assert question.id is not None
    return question.id


def _ask_timed(engine: Engine) -> int:
    return _ask(engine, timeout=HOUR, default="none")


def _rows(engine: Engine) -> list[dict[str, Any]]:
    """Every stored question by plain SQL, so reading resolves nothing."""
    with engine.connect() as connection:
        query = text("SELECT * FROM question ORDER BY id")
        return [dict(row) for row in connection.execute(query).mappings()]


def _answer(client: TestClient, question_id: object, typed: object) -> httpx.Response:
    return client.post(f"{URL}/{question_id}/answer", json={"text": typed})


def _ids(response: httpx.Response) -> list[int]:
    assert response.status_code == 200
    return [question["id"] for question in response.json()["questions"]]


def _assert_error(response: httpx.Response, status: int, code: str) -> dict[str, Any]:
    body = response.json()
    assert (response.status_code, body["code"]) == (status, code)
    assert isinstance(body["detail"], str)
    assert set(body) == {"detail", "code"} | (
        {"errors"} if status == 422 else set()
    ) | ({"choices"} if code == "no_matching_choice" else set())
    return body


def _entry(response: httpx.Response) -> dict[str, Any]:
    """The one entry of a 422."""
    [entry] = _assert_error(response, 422, "validation_failed")["errors"]
    return entry


# The issue's criteria


def test_a_question_is_listed_answered_and_read_back(
    free: TestClient, engine: Engine
) -> None:
    question_id = _ask(engine)
    pending = {
        "id": question_id,
        "source": "synthetic_plan",
        "prompt": "How long is the break?",
        "kind": "choice",
        "choices": BREAK_OUT,
        "default_value": None,
        "expires_at": None,
        "status": "pending",
        "answer_value": None,
        "answer_text": None,
        "answered_by": None,
        "resolved_at": None,
        "created_at": "2030-01-02T03:04:05Z",
        "matched_choice": None,
    }
    listed = free.get(PENDING)
    assert listed.status_code == 200
    assert listed.json() == {"questions": [pending], "truncated": False}
    assert free.get(f"{URL}/{question_id}").json() == pending
    # The announced mark is not part of a question as the routes give it.
    mark_announced(engine, question_id)
    assert free.get(PENDING).json() == {"questions": [pending], "truncated": False}
    assert free.get(f"{URL}/{question_id}").json() == pending

    response = _answer(free, question_id, "2")
    assert response.status_code == 200
    answered = pending | {
        "status": "answered",
        "answer_value": "short",
        "answer_text": "2",
        "answered_by": "owner",
        "resolved_at": "2030-01-02T03:04:05Z",
        "matched_choice": BREAK_OUT[1],
    }
    assert response.json() == answered
    assert free.get(f"{URL}/{question_id}").json() == answered
    assert read_question(engine, question_id).answer_value == "short"
    assert _ids(free.get(PENDING)) == []


@pytest.mark.parametrize("typed", ["ONE hour", " Short "])
def test_a_choice_is_named_by_label_or_value(
    free: TestClient, engine: Engine, typed: str
) -> None:
    body = _answer(free, _ask(engine), typed).json()
    assert (body["answer_value"], body["answer_text"]) == ("short", typed)
    assert body["matched_choice"] == BREAK_OUT[1]


def test_a_free_text_answer_is_trimmed_and_kept_as_typed(
    free: TestClient, engine: Engine
) -> None:
    body = _answer(free, _ask(engine, choices=None), "  Made up\n").json()
    assert (body["kind"], body["choices"]) == ("free_text", None)
    assert (body["answer_value"], body["answer_text"]) == ("Made up", "  Made up\n")
    assert body["matched_choice"] is None


@pytest.mark.parametrize("late", [HOUR, 2 * HOUR])
def test_past_its_timeout_a_question_has_its_default_and_refuses_an_answer(
    free: TestClient, engine: Engine, clock: Clock, late: timedelta
) -> None:
    question_id = _ask_timed(engine)
    assert _ids(free.get(PENDING)) == [question_id]
    clock.now = START + late
    assert _ids(free.get(PENDING)) == []
    [body] = free.get(SINCE).json()["questions"]
    assert body["status"] == "timed_out"
    assert body["answer_value"] == body["default_value"] == "none"
    assert (body["answer_text"], body["answered_by"]) == (None, "default")
    assert body["resolved_at"] == body["expires_at"] == "2030-01-02T04:04:05Z"
    assert body["matched_choice"] == BREAK_OUT[2]
    before = _rows(engine)
    _assert_error(_answer(free, question_id, "2"), 409, "already_resolved")
    assert _rows(engine) == before


def test_an_answer_at_the_instant_of_the_timeout_is_late(
    api: TestClient, engine: Engine, clock: Clock
) -> None:
    early, late = _ask_timed(engine), _ask_timed(engine)
    clock.now = START + HOUR - TICK
    assert _answer(api, early, "2").status_code == 200
    clock.now = START + HOUR
    _assert_error(_answer(api, late, "2"), 409, "already_resolved")
    assert [row["status"] for row in _rows(engine)] == ["answered", "timed_out"]


# Guards


def test_the_module_cannot_reach_claude_or_a_setting() -> None:
    names = imported_names(SRC / "miles" / "api" / "questions.py")
    assert "miles.ai.ask.answer_question" in names
    allowed = ("miles.ai.ask.", "miles.api.errors.", "miles.api.deps.EngineDep")
    banned = [
        name
        for name in names
        if name.startswith(("miles.ai", "miles.api", "miles.config", "anthropic"))
        and not name.startswith(allowed)
    ]
    assert banned == []


def test_the_routes_and_what_their_urls_can_hold() -> None:
    routes = questions.router.routes
    assert sorted((route.path, *route.methods) for route in routes) == [
        ("/questions", "GET"),
        ("/questions/{question_id}", "GET"),
        ("/questions/{question_id}/answer", "POST"),
    ]
    # No free text: a URL ends up in the access log.
    allowed = (int, datetime | None, Literal["pending"] | None)
    for route in routes:
        assert not inspect.iscoroutinefunction(route.endpoint)
        hints = get_type_hints(route.endpoint)
        in_url = route.dependant.path_params + route.dependant.query_params
        assert in_url
        assert [p.name for p in in_url if hints[p.name] not in allowed] == []
        assert route.dependant.header_params == route.dependant.cookie_params == []


def test_every_ask_failure_has_an_answer() -> None:
    """Fails when the ask service gains a failure that the routes don't map."""
    failures = {
        name
        for name, value in vars(ask).items()
        if inspect.isclass(value)
        and issubclass(value, Exception)
        and value.__module__ == ask.__name__
    }
    # InvalidQuestion comes only from raise_question, which no route calls.
    assert failures - {"InvalidQuestion"} == {
        "AnswerRefused",
        "InvalidAnswer",
        "QuestionNotFound",
    }
    assert set(questions.REFUSALS) == ask.REFUSAL_CODES

    tree = ast.parse(inspect.getsource(ask))
    raised = [
        ast.unparse(node)
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "InvalidAnswer"
    ]
    assert raised == ["InvalidAnswer(reason)"]
    [source] = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_free_text_problem"
    ]
    returned = [node.value for node in ast.walk(source) if isinstance(node, ast.Return)]
    assert all(isinstance(value, ast.Constant) for value in returned)
    reasons = {value.value for value in returned} - {None}
    assert set(questions.INVALID_ANSWERS) == reasons


def test_the_fixed_values_match_the_table() -> None:
    fields = questions.QuestionOut.model_fields
    assert get_args(fields["kind"].annotation) == question_table.KINDS
    assert get_args(fields["status"].annotation) == question_table.STATUSES
    by, none = get_args(fields["answered_by"].annotation)
    assert get_args(by) == question_table.ANSWERED_BY
    assert none is type(None)


# Lists


def test_lists_are_oldest_first_and_since_includes_the_exact_time(
    api: TestClient, engine: Engine, clock: Clock
) -> None:
    old = _ask(engine)
    clock.now = START + HOUR
    answered, waiting = _ask(engine), _ask(engine)
    _answer(api, answered, "1")
    assert _ids(api.get(PENDING)) == [old, waiting]

    def since(value: str) -> list[int]:
        return _ids(api.get(URL, params={"since": value}))

    assert since("2030-01-02T04:04:05Z") == [answered, waiting]
    assert since("2030-01-02T04:04:05.000001Z") == []
    assert since("2030-01-02T17:04:05+13:00") == [answered, waiting]
    assert since("2030-01-02T17:04:06+13:00") == []
    assert since("2000-01-01T00:00:00Z") == [old, answered, waiting]
    assert since("2100-01-01T00:00:00Z") == []
    encoded = api.get(f"{URL}?since=2030-01-02T17:04:05%2B13:00")
    assert _ids(encoded) == [answered, waiting]


def test_since_keeps_the_newest_and_says_when_some_are_left_out(
    api: TestClient, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert questions.MAX_LISTED == 200
    monkeypatch.setattr(questions, "MAX_LISTED", 3)
    ids = [_ask(engine) for _ in range(3)]
    response = api.get(SINCE)
    assert (_ids(response), response.json()["truncated"]) == (ids, False)
    ids.append(_ask(engine))
    response = api.get(SINCE)
    assert (_ids(response), response.json()["truncated"]) == (ids[1:], True)
    # The pending list has no limit: a question left out could never be answered.
    response = api.get(PENDING)
    assert (_ids(response), response.json()["truncated"]) == (ids, False)


@pytest.mark.parametrize(
    ("query", "loc", "error_type"),
    [
        ("", ["query"], "filter_required"),
        ("?status=pending&since=2030-01-01T00:00:00Z", ["query"], "filter_required"),
        ("?status=answered", ["query", "status"], "literal_error"),
        ("?status=zebra", ["query", "status"], "literal_error"),
        ("?status=zebra&status=pending", ["query", "status"], "repeated"),
        (
            "?since=2030-01-01T00:00:00Z&since=2030-01-01T00:00:00Z",
            ["query", "since"],
            "repeated",
        ),
        ("?since=", ["query", "since"], "time_format"),
        ("?since=zebra", ["query", "since"], "time_format"),
        ("?since=1893456000", ["query", "since"], "time_format"),
        ("?since=2030-01-01", ["query", "since"], "time_format"),
        ("?since=2030-01-01T00:00:00", ["query", "since"], "time_format"),
        ("?since=2030-01-01T00:00:00+13:00", ["query", "since"], "time_format"),
        ("?since=1999-12-31T23:59:59Z", ["query", "since"], "time_range"),
        ("?since=2100-01-01T00:00:01Z", ["query", "since"], "time_range"),
        ("?since=0001-01-01T00:00:00%2B14:00", ["query", "since"], "time_range"),
        ("?since=9999-12-31T23:59:59-14:00", ["query", "since"], "time_range"),
    ],
)
def test_a_list_needs_one_good_filter(
    api: TestClient, query: str, loc: list[str], error_type: str
) -> None:
    response = api.get(URL + query)
    entry = _entry(response)
    assert (entry["loc"], entry["type"]) == (loc, error_type)
    for sent in ("zebra", "1893456000", "2030-01", "1999", "0001", "9999"):
        assert sent not in response.text


# Failures


def test_an_unknown_id_is_not_found(api: TestClient, engine: Engine) -> None:
    _ask(engine)
    before = _rows(engine)
    for question_id in (99, 2**63 - 1):
        for response in (
            api.get(f"{URL}/{question_id}"),
            _answer(api, question_id, "1"),
        ):
            body = _assert_error(response, 404, "not_found")
            assert body["detail"] == "No question has this id."
    assert _rows(engine) == before


@pytest.mark.parametrize("question_id", ["0", "-1", str(2**63), "7" * 30, "zebra"])
def test_an_impossible_id_is_refused(
    api: TestClient, engine: Engine, question_id: str
) -> None:
    _ask(engine)
    before = _rows(engine)
    for response in (api.get(f"{URL}/{question_id}"), _answer(api, question_id, "1")):
        assert _entry(response)["loc"] == ["path", "question_id"]
        assert "zebra" not in response.text
        assert "7" * 30 not in response.text
    assert _rows(engine) == before


def test_a_second_answer_is_refused(api: TestClient, engine: Engine) -> None:
    question_id = _ask(engine)
    _answer(api, question_id, "1")
    before = _rows(engine)
    body = _assert_error(_answer(api, question_id, "2"), 409, "already_resolved")
    assert body["detail"] == "This question already has an outcome."
    assert _rows(engine) == before


@pytest.mark.parametrize("typed", ["later", "02", "7", "Othr"])
def test_text_that_names_no_choice_gets_the_choices(
    api: TestClient, engine: Engine, typed: str
) -> None:
    question_id = _ask(engine)
    before = _rows(engine)
    response = _answer(api, question_id, typed)
    body = _assert_error(response, 409, "no_matching_choice")
    assert body["detail"] == "That isn't one of the choices."
    assert body["choices"] == BREAK_OUT
    assert _rows(engine) == before
    assert _answer(api, question_id, "2").status_code == 200


def test_a_bare_number_is_the_position_and_the_answer_shows_the_match(
    api: TestClient, engine: Engine
) -> None:
    # The owner's decision (2026-12-22): the position, shown as "[2]" in Chat.
    labels = ("2 blocks", "4 blocks", "6 blocks")
    question_id = _ask(engine, choices=[Choice(label, label) for label in labels])
    response = _answer(api, question_id, "2")
    assert response.status_code == 200
    body = response.json()
    assert (body["answer_text"], body["answer_value"]) == ("2", "4 blocks")
    assert body["matched_choice"] == {
        "number": 2,
        "value": "4 blocks",
        "label": "4 blocks",
    }


@pytest.mark.parametrize("typed", ["4", "Other", " oTHER "])
def test_picking_other_asks_for_the_owners_words(
    api: TestClient, engine: Engine, typed: str
) -> None:
    question_id = _ask(engine)
    before = _rows(engine)
    body = _assert_error(_answer(api, question_id, typed), 409, "other_needs_text")
    assert body["detail"] == "Write your own answer for Other."
    assert _rows(engine) == before
    assert api.get(f"{URL}/{question_id}").json()["status"] == "pending"


def _own(client: TestClient, question_id: int, typed: object) -> httpx.Response:
    body = {"text": typed, "other": True}
    return client.post(f"{URL}/{question_id}/answer", json=body)


@pytest.mark.parametrize("typed", [" Twenty minutes ", "2", "4", "Other"])
def test_an_other_answer_is_stored_as_words_and_matches_no_choice(
    free: TestClient, engine: Engine, typed: str
) -> None:
    question_id = _ask(engine)
    response = _own(free, question_id, typed)
    assert response.status_code == 200
    body = response.json()
    assert (body["answer_value"], body["answer_text"]) == (typed.strip(), typed)
    assert body["matched_choice"] is None
    assert body["choices"] == BREAK_OUT
    assert free.get(f"{URL}/{question_id}").json() == body


def test_an_other_answer_that_is_a_listed_choice_is_that_choice(
    api: TestClient, engine: Engine
) -> None:
    body = _own(api, _ask(engine), "one HOUR").json()
    assert body["answer_value"] == "short"
    assert body["matched_choice"] == BREAK_OUT[1]


@pytest.mark.parametrize(
    ("typed", "error_type"),
    [
        ("  ", "answer_empty"),
        (LONE_SURROGATE, "lone_surrogate"),
        ("a" * 4001, "string_too_long"),
    ],
)
def test_an_other_answer_that_cannot_be_stored_is_refused(
    api: TestClient, engine: Engine, typed: str, error_type: str
) -> None:
    question_id = _ask(engine)
    before = _rows(engine)
    content = json.dumps({"text": typed, "other": True})
    response = api.post(
        f"{URL}/{question_id}/answer",
        content=content,
        headers={"content-type": "application/json"},
    )
    assert _entry(response)["type"] == error_type
    assert _rows(engine) == before


@pytest.mark.parametrize("other", ["yes", 1, None])
def test_other_must_be_true_or_false(
    api: TestClient, engine: Engine, other: object
) -> None:
    question_id = _ask(engine)
    response = api.post(
        f"{URL}/{question_id}/answer", json={"text": "x", "other": other}
    )
    assert _entry(response)["loc"] == ["other"]
    assert api.get(f"{URL}/{question_id}").json()["status"] == "pending"


def test_an_other_answer_after_the_timeout_is_refused(
    api: TestClient, engine: Engine, clock: Clock
) -> None:
    question_id = _ask_timed(engine)
    _assert_error(_answer(api, question_id, "4"), 409, "other_needs_text")
    clock.now = START + HOUR
    _assert_error(_own(api, question_id, "Later"), 409, "already_resolved")
    body = api.get(f"{URL}/{question_id}").json()
    assert (body["answer_value"], body["answer_text"]) == ("none", None)


def test_a_question_that_changes_after_a_refusal(
    api: TestClient, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    question_id = _ask(engine)

    def refuse_after(act: Callable[[], object]) -> None:
        def refuse(
            engine: Engine, question_id: int, typed: str, *, other: bool
        ) -> None:
            act()
            raise AnswerRefused("no_matching_choice", question_id)

        monkeypatch.setattr(questions, "answer_question", refuse)

    def delete() -> None:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM question"))

    refuse_after(lambda: ask.answer_question(engine, question_id, "1"))
    _assert_error(_answer(api, question_id, "later"), 409, "already_resolved")
    refuse_after(delete)
    _assert_error(_answer(api, question_id, "later"), 404, "not_found")
    written = _ask(engine, choices=None)
    refuse_after(lambda: None)
    _assert_error(_answer(api, written, "later"), 500, "internal_error")


@pytest.mark.parametrize(
    ("reason", "error_type", "msg"),
    [
        ("empty", "answer_empty", "The answer is empty."),
        (
            "too_long",
            "answer_too_long",
            "The answer is longer than 4000 characters.",
        ),
        ("not_text", "lone_surrogate", "The text holds a broken character."),
    ],
)
def test_text_the_service_refuses_is_a_422(
    api: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    reason: str,
    error_type: str,
    msg: str,
) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise InvalidAnswer(reason)

    monkeypatch.setattr(questions, "answer_question", refuse)
    assert _entry(_answer(api, 1, "zebra")) == {
        "loc": ["text"],
        "msg": msg,
        "type": error_type,
    }


@pytest.mark.parametrize(
    "failure",
    [
        AnswerRefused("zebra_code", 1),
        InvalidAnswer("zebra_reason"),
        RuntimeError("zebra"),
        OperationalError("zebra", {"answer": "zebra"}, Exception("zebra")),
    ],
)
def test_an_unexpected_failure_is_a_500_that_says_nothing(
    api: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
    failure: Exception,
) -> None:
    caplog.set_level(logging.DEBUG)

    def fail(*args: object, **kwargs: object) -> None:
        raise failure

    for name in (
        "answer_question",
        "pending_questions",
        "questions_since",
        "read_question",
    ):
        monkeypatch.setattr(questions, name, fail)
    for response in (
        api.get(PENDING),
        api.get(SINCE),
        api.get(f"{URL}/1"),
        _answer(api, 1, "zebra"),
    ):
        body = _assert_error(response, 500, "internal_error")
        assert body["detail"] == "Something went wrong. Try again."
    messages = [
        record.getMessage()
        for record in caplog.records
        if record.name == questions.__name__
    ]
    name = type(failure).__name__
    assert messages == [
        f"list_questions failed: {name}",
        f"list_questions failed: {name}",
        f"get_question failed: {name}",
        f"post_answer failed: {name}",
    ]
    out, err = capfd.readouterr()
    assert "zebra" not in caplog.text + out + err


JSON = {"content-type": "application/json"}


@pytest.mark.parametrize("choices", [BREAK, None], ids=["choice", "free_text"])
@pytest.mark.parametrize(
    ("sent", "loc", "error_type"),
    [
        ({"json": {}}, ["text"], "missing"),
        ({"json": {"text": 5}}, ["text"], "string_type"),
        ({"json": {"text": ["zebra"]}}, ["text"], "string_type"),
        ({"json": {"text": None}}, ["text"], "string_type"),
        ({"json": {"text": "1", "more": "zebra"}}, ["more"], "extra_forbidden"),
        ({"json": {"text": ""}}, ["text"], "answer_empty"),
        ({"json": {"text": " \n "}}, ["text"], "answer_empty"),
        ({"json": {"text": "zebra" + "z" * 3996}}, ["text"], "string_too_long"),
        (
            {"content": json.dumps({"text": LONE_SURROGATE}), "headers": JSON},
            ["text"],
            "lone_surrogate",
        ),
        (
            {
                "content": json.dumps({"text": f"zebra{LONE_SURROGATE}zebra"}),
                "headers": JSON,
            },
            ["text"],
            "lone_surrogate",
        ),
        ({"content": '{"text": "zebra"', "headers": JSON}, [], "json_invalid"),
        ({"json": ["zebra"]}, [], "model_attributes_type"),
        ({"data": {"text": "zebra"}}, [], "model_attributes_type"),
        (
            {"content": "zebra", "headers": {"content-type": "text/plain"}},
            [],
            "model_attributes_type",
        ),
        ({}, [], "missing"),
    ],
)
def test_a_bad_body_is_refused_and_never_repeated(
    api: TestClient,
    engine: Engine,
    choices: tuple[Choice, ...] | None,
    sent: dict[str, Any],
    loc: list[str],
    error_type: str,
) -> None:
    question_id = _ask(engine, choices=choices)
    before = _rows(engine)
    response = api.post(f"{URL}/{question_id}/answer", **sent)
    entry = _entry(response)
    assert (entry["loc"], entry["type"]) == (loc, error_type)
    assert "zebra" not in response.text
    assert _rows(engine) == before


def test_the_longest_answer_is_accepted(api: TestClient, engine: Engine) -> None:
    response = _answer(api, _ask(engine, choices=None), "z" * 4000)
    assert response.json()["answer_value"] == "z" * 4000


def test_a_body_that_is_not_utf_8_is_refused(
    api: TestClient,
    engine: Engine,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    question_id = _ask(engine, choices=None)
    before = _rows(engine)
    response = api.post(
        f"{URL}/{question_id}/answer",
        content=b'{"text": "zebra ' + bytes([0xFF]) + b'"}',
        headers=JSON,
    )
    # FastAPI's own answer, not the MILES body: see docs/TODO.md.
    assert response.status_code == 400
    out, err = capfd.readouterr()
    shown = response.text + caplog.text + out + err
    assert "zebra" not in shown
    assert "Traceback" not in shown
    assert _rows(engine) == before


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", URL),
        ("DELETE", f"{URL}/1"),
        ("PUT", f"{URL}/1"),
        ("PATCH", f"{URL}/1"),
        ("GET", f"{URL}/1/answer"),
        ("DELETE", f"{URL}/1/answer"),
    ],
)
def test_no_route_raises_or_removes_a_question(
    api: TestClient, engine: Engine, method: str, path: str
) -> None:
    _ask(engine)
    before = _rows(engine)
    assert api.request(method, path).status_code in (404, 405)
    assert _rows(engine) == before


def test_two_answers_at_once_store_one(api: TestClient, engine: Engine) -> None:
    question_id = _ask(engine)
    barrier = threading.Barrier(2)
    seen: dict[str, httpx.Response] = {}

    def run(typed: str) -> None:
        barrier.wait(timeout=10)
        seen[typed] = _answer(api, question_id, typed)

    threads = [threading.Thread(target=run, args=(typed,)) for typed in ("1", "2")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
        assert not thread.is_alive()
    [won] = [typed for typed in seen if seen[typed].status_code == 200]
    [lost] = [typed for typed in seen if typed != won]
    _assert_error(seen[lost], 409, "already_resolved")
    assert _rows(engine)[0]["answer_text"] == won


# A locked database


def _give_up_soon(engine: Engine) -> None:
    """Make the app's connections wait 50 ms for a lock, not 5 seconds."""

    def shorten(connection: Any, _record: Any) -> None:
        connection.execute("PRAGMA busy_timeout = 50")

    event.listen(engine, "connect", shorten)
    engine.dispose()  # So that no connection from before is used again.


def test_a_locked_database_answers_503_and_then_recovers(
    api: TestClient,
    app: FastAPI,
    engine: Engine,
    clock: Clock,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    overdue = _ask(
        engine,
        prompt="zebra-prompt",
        choices=[Choice("zebra-value", "zebra-label"), Choice("zebra-b", "b")],
        timeout=HOUR,
        default="zebra-b",
    )
    waiting = _ask(engine, prompt="zebra-prompt", choices=None)
    clock.now = START + HOUR
    before = _rows(engine)
    _give_up_soon(app.state.engine)

    def all_four() -> list[httpx.Response]:
        return [
            api.get(PENDING),
            api.get(SINCE),
            api.get(f"{URL}/{overdue}"),
            _answer(api, waiting, "zebra-answer"),
        ]

    with engine.connect() as holder:
        holder.exec_driver_sql("BEGIN IMMEDIATE")
        for response in all_four():
            body = _assert_error(response, 503, "database_busy")
            assert body["detail"] == "The database is busy. Try again."
        holder.rollback()
    assert _rows(engine) == before
    messages = [
        record.getMessage()
        for record in caplog.records
        if record.name == questions.__name__
    ]
    assert messages == [
        "list_questions failed: OperationalError",
        "list_questions failed: OperationalError",
        "get_question failed: OperationalError",
        "post_answer failed: OperationalError",
    ]
    out, err = capfd.readouterr()
    assert "zebra" not in caplog.text + out + err

    assert [response.status_code for response in all_four()] == [200] * 4
    assert [row["status"] for row in _rows(engine)] == ["timed_out", "answered"]


def test_an_answer_refused_at_its_commit_is_not_stored_by_the_next_request(
    api: TestClient, app: FastAPI, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    question_id = _ask(engine)
    before = _rows(engine)
    _give_up_soon(app.state.engine)
    match = ask._match
    with engine.connect() as reader:

        def matched(choices: list[dict[str, str]], typed: str) -> str | None:
            # An open reader lets the answer's UPDATE through but not its commit.
            reader.exec_driver_sql("BEGIN")
            reader.exec_driver_sql("SELECT * FROM question").all()
            return match(choices, typed)

        monkeypatch.setattr(ask, "_match", matched)
        response = _answer(api, question_id, "2")
        monkeypatch.setattr(ask, "_match", match)
        _assert_error(response, 503, "database_busy")
        reader.rollback()
    assert _ids(api.get(PENDING)) == [question_id]
    assert _rows(engine) == before
    assert _answer(api, question_id, "1").json()["answer_value"] == "long"


# Privacy


def test_no_text_reaches_a_log_or_a_refusal(
    api: TestClient,
    engine: Engine,
    clock: Clock,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    choices = [Choice("zebra-value", "zebra-label"), Choice("zebra-two", "zebra-b")]
    marked = {"prompt": "zebra-prompt", "choices": choices}
    picked = _ask(engine, **marked)
    timed = _ask(engine, **marked, timeout=HOUR, default="zebra-two")
    written = _ask(engine, prompt="zebra-prompt", choices=None)

    unmatched = _answer(api, picked, "zebra-answer")
    assert "zebra-label" in unmatched.text
    assert "zebra-answer" not in unmatched.text
    good = [
        api.get(PENDING),
        _answer(api, picked, "ZEBRA-label"),
        _answer(api, written, " zebra-answer "),
    ]
    clock.now = START + HOUR
    good += [api.get(SINCE), api.get(f"{URL}/{timed}")]
    for response in good:
        assert response.status_code == 200
        assert "zebra" in response.text
    for response in (
        _answer(api, picked, "zebra-two"),
        _answer(api, timed, "zebra-two"),
        _answer(api, 99, "zebra-answer"),
        _answer(api, written, "zebra" * 1000),
    ):
        assert response.status_code in (404, 409, 422)
        assert "zebra" not in response.text
    out, err = capfd.readouterr()
    assert "zebra" not in (caplog.text + out + err).lower()


def test_every_time_is_utc(api: TestClient, engine: Engine, clock: Clock) -> None:
    _ask_timed(engine)
    _answer(api, _ask_timed(engine), "1")
    clock.now = START + HOUR
    for body in api.get(SINCE).json()["questions"]:
        for name in ("created_at", "expires_at", "resolved_at"):
            assert datetime.fromisoformat(body[name]).utcoffset() == timedelta(0)


def test_the_access_log_holds_no_text(
    settings: Settings,
    engine: Engine,
    free_port: int,
    capfd: pytest.CaptureFixture[str],
) -> None:
    # Only the real server writes an access log.
    server = build_server(settings)
    with bind_socket(free_port) as sock:
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        thread.start()
        try:
            deadline = time.monotonic() + 30
            while not server.started:
                assert thread.is_alive()
                assert time.monotonic() < deadline
                time.sleep(0.01)
            question_id = _ask(engine, prompt="zebra-prompt", choices=None)
            with httpx.Client(
                base_url=f"http://127.0.0.1:{free_port}", trust_env=False
            ) as client:
                path = f"{URL}/{question_id}/answer"
                codes = [
                    client.get(PENDING).status_code,
                    client.post(path, json={"text": ["zebra"]}).status_code,
                    client.post(path, json={"text": "zebra-answer"}).status_code,
                    client.post(path, json={"text": "zebra-answer"}).status_code,
                ]
        finally:
            server.should_exit = True
            thread.join(timeout=30)
    assert codes == [200, 422, 200, 409]
    out, err = capfd.readouterr()
    assert f'"POST {URL}/{question_id}/answer HTTP/1.1" 409' in out + err
    assert "zebra" not in out + err
