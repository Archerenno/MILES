"""Tests for the chat routes (fake Claude client, synthetic data only).

Text marked ``ZQ`` stands for the owner's private words: it may appear only where
a conversation is meant to be read.
"""

import ast
import inspect
import json
import logging
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, get_args

import httpx
import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, col, select

from conftest import SRC, imported_names
from fake_claude import FakeClaudeClient, SentRequest, make_reply
from miles.ai import conversation
from miles.ai.client import AIUnavailable, Reply
from miles.ai.conversation import (
    FAILURE_CODES,
    MAX_CLIENT_TOKEN_CHARS,
    MAX_MESSAGE_CHARS,
    PAGE_SIZE,
    ConversationNotFound,
    InvalidMessage,
    MessageNotFound,
    SendRefused,
)
from miles.ai.documents import DocumentState
from miles.ai.service import BudgetRefused
from miles.api import chat, create_app
from miles.config import Settings, find_repo_root
from miles.db.ai_call import AICall
from miles.db.conversation import OUTCOMES, REPLY_STATUSES, ROLES, Conversation, Message
from miles.server import HOST, bind_socket

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
CAP_MICROS = 30_000_000
WAIT = 10.0
MESSAGES = "/api/chat/messages"
CONVERSATIONS = "/api/chat/conversations"
CURRENT = "/api/chat/conversations/current"
STATUS = "/api/chat/status"
HALF = chr(0xD83D)
"""Half of a surrogate pair. ``json.dumps`` writes it as an escape."""

DOCUMENT = """# Example area
## Gears
Gear 1 is slow. ZQdocumentZQ
## Rotation
Swap the blue box for the red box.
"""
EMPTY = {"conversation_id": None, "messages": [], "older_before": None}
INTERNAL_ERROR = {
    "detail": "Something went wrong. Try again.",
    "code": "internal_error",
}
IN_PROGRESS = {"detail": "MILES is still answering.", "code": "reply_in_progress"}


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("miles.db.base.utc_now", lambda: NOW)


@pytest.fixture(autouse=True)
def _document(settings: Settings) -> None:
    path = settings.private_dir / "systems" / "active-system.md"
    path.parent.mkdir(parents=True)
    path.write_text(DOCUMENT, encoding="utf-8")


@pytest.fixture(autouse=True)
def _no_claim_is_left() -> Iterator[None]:
    yield
    assert conversation._in_flight == set()
    assert not conversation._CLAIM_LOCK.locked()


def _started(app: FastAPI) -> TestClient:
    return TestClient(app, base_url="http://127.0.0.1")


def _send(
    client: TestClient, text: str = "what gear am I in?", token: str = "token-1"
) -> httpx.Response:
    return client.post(MESSAGES, json={"text": text, "client_token": token})


def _retry(client: TestClient, message_id: int) -> httpx.Response:
    return client.post(f"{MESSAGES}/{message_id}/retry", json={})


def _clear(client: TestClient) -> httpx.Response:
    return client.post(CONVERSATIONS, json={})


def _delete(client: TestClient, conversation_id: int) -> httpx.Response:
    return client.delete(f"/api/chat/conversations/{conversation_id}")


def _unavailable(category: Any) -> AIUnavailable:
    return AIUnavailable(category, "SyntheticError", may_be_billed=False)


def _failed(client: TestClient, fake: FakeClaudeClient, token: str = "failed") -> int:
    """Store a message whose call failed, and return its id."""
    fake.queue(_unavailable("unreachable"))
    body = _send(client, token=token).json()
    assert body["failure_code"] == "ai_unreachable"
    return body["owner_message"]["id"]


def _add(engine: Engine, *rows: Any) -> list[int]:
    with Session(engine, expire_on_commit=False) as session:
        for row in rows:
            session.add(row)
            session.flush()
        session.commit()
    return [row.id for row in rows]


def _owner(conversation_id: int, **values: Any) -> Message:
    defaults = {"text": "Synthetic question", "reply_status": "answered"}
    return Message(conversation_id=conversation_id, role="owner", **(defaults | values))


def _call(**values: Any) -> AICall:
    defaults = {
        "request_type": "earlier",
        "origin": "owner",
        "essential": True,
        "model": "synthetic-model",
        "outcome": "ok",
        "cost_usd_micros": 0,
        "cost_nzd_micros": 0,
        "cost_is_estimate": False,
        "nzd_per_usd": Decimal("1.90"),
    }
    return AICall(**(defaults | values))


def _stored(engine: Engine) -> list[tuple[str, str | None, str | None]]:
    with Session(engine) as session:
        rows = session.exec(select(Message).order_by(col(Message.id)))
        return [(row.role, row.reply_status, row.failure_code) for row in rows]


def _raising(error: Exception) -> Callable[..., Any]:
    def fail(*args: object, **kwargs: object) -> Any:
        raise error

    return fail


def _never(*args: object, **kwargs: object) -> Any:
    pytest.fail("the service was called")


def _sections(request: SentRequest, kind: str) -> list[str]:
    """The texts of the request's marked data sections of one kind."""
    marker = request.system.split("marker is ")[1][:32]
    blocks = request.messages[-1].text.split(f"<miles-data-{marker} ")[1:]
    return [
        block.split(">\n", 1)[1].split(f"\n</miles-data-{marker}>")[0]
        for block in blocks
        if block.startswith(f'kind="{kind}"')
    ]


# A send


def test_a_question_is_answered_from_the_document_and_stored(
    ai_client: TestClient, fake_claude: FakeClaudeClient
) -> None:
    fake_claude.queue(make_reply("You told me gear 1."))
    response = _send(ai_client)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"owner_message", "reply", "failure_code", "budget"}
    question, reply = body["owner_message"], body["reply"]
    assert question == {
        "id": question["id"],
        "conversation_id": question["conversation_id"],
        "role": "owner",
        "text": "what gear am I in?",
        "created_at": "2026-12-15T12:00:00Z",
        "reply_status": "answered",
        "failure_code": None,
        "reply_to_id": None,
        "advisory": None,
        "outcome": None,
        "context_headings": None,
        "skipped_files": None,
    }
    assert reply == {
        "id": reply["id"],
        "conversation_id": question["conversation_id"],
        "role": "miles",
        "text": "You told me gear 1.",
        "created_at": "2026-12-15T12:00:00Z",
        "reply_status": None,
        "failure_code": None,
        "reply_to_id": question["id"],
        "advisory": True,
        "outcome": "ok",
        "context_headings": [
            "Example area > Gears",
            "Example area > Rotation",
        ],
        "skipped_files": [],
    }
    assert body["failure_code"] is None
    assert body["budget"] == ai_client.get("/api/ai/budget").json()
    assert Decimal(body["budget"]["spend_nzd"]) > 0

    (request,) = fake_claude.requests
    assert _sections(request, "system_document") == [
        "Gear 1 is slow. ZQdocumentZQ",
        "Swap the blue box for the red box.",
    ]
    assert "can't see" in request.system
    assert "calendar" in request.system
    assert ai_client.get(CURRENT).json() == {
        "conversation_id": question["conversation_id"],
        "messages": [question, reply],
        "older_before": None,
    }


def test_text_is_stored_as_typed(ai_client: TestClient) -> None:
    typed = "  first line\n\tsecond " + chr(0x1F600) + " \n"
    assert _send(ai_client, typed).json()["owner_message"]["text"] == typed


def test_the_longest_message_and_token_are_accepted(ai_client: TestClient) -> None:
    response = _send(ai_client, "x" * MAX_MESSAGE_CHARS, "t" * MAX_CLIENT_TOKEN_CHARS)
    assert response.status_code == 200


def test_no_setting_or_path_is_sent_or_answered(fake_claude: FakeClaudeClient) -> None:
    settings = Settings(
        anthropic_api_key="sk-ant-invented-chat-000",
        ai_monthly_cap_nzd=Decimal("47.83"),
        ai_nzd_per_usd=Decimal("1.2345"),
        port=54321,
        icloud_username="synthetic-user@example.invalid",
        icloud_app_password="synthetic-app-password",
    )
    with _started(create_app(settings, claude_client=fake_claude)) as client:
        answers = [_send(client), _send(client, token="token-2"), client.get(STATUS)]
    hidden = [
        "sk-ant-invented-chat-000",
        "1.2345",
        "54321",
        "synthetic-user",
        "synthetic-app-password",
        "active-system",
        "miles.db",
        str(settings.private_dir),
        settings.private_dir.as_posix(),
        str(settings.db_path),
        settings.db_path.parent.name,
        str(find_repo_root()),
        find_repo_root().as_posix(),
    ]
    sent = [
        part
        for request in fake_claude.requests
        for part in (request.system, *(turn.text for turn in request.messages))
    ]
    assert len(fake_claude.requests) == 2
    assert [value for value in (*hidden, "47.83") if value in "\n".join(sent)] == []
    for answer in answers:
        assert answer.status_code == 200
        shown = answer.text + str(answer.headers)
        assert [value for value in hidden if value in shown] == []


# The status, no key and the budget


def test_status(ai_client: TestClient, settings: Settings) -> None:
    assert ai_client.get(STATUS).json() == {
        "ai": "ready",
        "document": "loaded",
        "budget": ai_client.get("/api/ai/budget").json(),
    }
    (settings.private_dir / "systems" / "active-system.md").unlink()
    assert ai_client.get(STATUS).json()["document"] == "missing"


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        (None, "no_key"),
        ("   ", "no_key"),
        ("sk-ant-invented ZQinner", "bad_key"),
        ("sk-ant-invented-\u00e9", "bad_key"),
        ("sk-ant-invented-000", "ready"),
    ],
)
def test_status_tells_a_malformed_key_from_no_key(
    settings: Settings, key: str | None, expected: str
) -> None:
    keyed = Settings(
        db_path=settings.db_path,
        private_dir=settings.private_dir,
        anthropic_api_key=key,
    )
    with TestClient(create_app(keyed), base_url="http://127.0.0.1") as client:
        response = client.get(STATUS)

    assert response.json()["ai"] == expected
    assert "sk-ant" not in response.text
    assert "ZQ" not in response.text


def test_with_no_key_nothing_is_sent_and_messages_are_still_read(
    client: TestClient, app: FastAPI
) -> None:
    engine = app.state.engine
    assert client.get(STATUS).json()["ai"] == "no_key"
    refused = _send(client)
    assert refused.status_code == 409
    assert refused.json() == {
        "detail": "No Claude API key is set.",
        "code": "no_api_key",
    }
    assert client.get(CURRENT).json() == EMPTY

    (current,) = _add(engine, Conversation())
    (message_id,) = _add(engine, _owner(current))
    for path in (CURRENT, f"/api/chat/conversations/{current}/messages"):
        (message,) = client.get(path).json()["messages"]
        assert (message["id"], message["text"]) == (message_id, "Synthetic question")


@pytest.mark.parametrize("hard_stop", [True, False])
def test_at_the_cap_only_the_hard_stop_refuses(
    fake_claude: FakeClaudeClient, hard_stop: bool
) -> None:
    app = create_app(Settings(ai_hard_stop=hard_stop), claude_client=fake_claude)
    with _started(app) as client:
        _add(app.state.engine, _call(cost_nzd_micros=CAP_MICROS))
        response = _send(client)
        state = client.get(STATUS).json()["budget"]["state"]
        stored = _stored(app.state.engine)
    if hard_stop:
        assert response.status_code == 409
        assert response.json() == {
            "detail": "This month's Claude budget is used up.",
            "code": "budget_hard_stop",
        }
        assert (state, stored, fake_claude.requests) == ("stopped", [], [])
    else:
        assert response.json()["reply"]["text"] == "ok"
        assert (state, len(fake_claude.requests)) == ("degraded", 1)


# Failures


@pytest.mark.parametrize(
    ("category", "code"),
    [
        ("auth", "ai_auth_failed"),
        ("rate_limited", "ai_rate_limited"),
        ("unreachable", "ai_unreachable"),
        ("rejected", "ai_rejected"),
    ],
)
def test_a_failed_call_is_an_answer_and_can_be_retried(
    ai_client: TestClient, fake_claude: FakeClaudeClient, category: Any, code: str
) -> None:
    fake_claude.queue(_unavailable(category), make_reply("Second try"))
    response = _send(ai_client)
    assert response.status_code == 200
    body = response.json()
    assert (body["reply"], body["failure_code"]) == (None, code)
    assert body["owner_message"]["failure_code"] == code
    assert ai_client.get(CURRENT).json()["messages"] == [body["owner_message"]]

    retried = _retry(ai_client, body["owner_message"]["id"])
    assert retried.status_code == 200
    assert retried.json()["reply"]["text"] == "Second try"
    assert retried.json()["failure_code"] is None
    messages = ai_client.get(CURRENT).json()["messages"]
    assert [message["role"] for message in messages] == ["owner", "miles"]
    assert messages[0]["id"] == body["owner_message"]["id"]
    assert len(fake_claude.requests) == 2


@pytest.mark.parametrize("code", sorted(FAILURE_CODES))
def test_every_stored_code_can_be_read_and_returned(
    ai_client: TestClient, ai_app: FastAPI, code: str
) -> None:
    engine = ai_app.state.engine
    (current,) = _add(engine, Conversation())
    _add(
        engine,
        _owner(current, client_token="same", reply_status="failed", failure_code=code),
    )
    (message,) = ai_client.get(CURRENT).json()["messages"]
    assert message["failure_code"] == code
    again = _send(ai_client, token="same")
    assert again.status_code == 200
    assert (again.json()["reply"], again.json()["failure_code"]) == (None, code)


SERVICE_FAILURES = [
    (SendRefused("no_api_key"), 409, "no_api_key", "No Claude API key is set."),
    (
        SendRefused("budget_hard_stop"),
        409,
        "budget_hard_stop",
        "This month's Claude budget is used up.",
    ),
    (
        SendRefused("reply_in_progress"),
        409,
        "reply_in_progress",
        "MILES is still answering.",
    ),
    (MessageNotFound(7), 404, "not_found", "No message has this id."),
    (ConversationNotFound(7), 404, "not_found", "No conversation has this id."),
]


@pytest.mark.parametrize(
    ("error", "status", "code", "detail"),
    SERVICE_FAILURES,
    ids=["no_key", "hard_stop", "in_progress", "message", "conversation"],
)
def test_each_raised_failure_has_one_answer(
    ai_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    status: int,
    code: str,
    detail: str,
) -> None:
    for name in (
        "send_message",
        "retry_message",
        "clear_conversation",
        "delete_conversation",
    ):
        monkeypatch.setattr(conversation, name, _raising(error))
    for response in (
        _send(ai_client),
        _retry(ai_client, 7),
        _clear(ai_client),
        _delete(ai_client, 7),
    ):
        assert response.status_code == status
        assert response.json() == {"detail": detail, "code": code}


@pytest.mark.parametrize(
    ("reason", "error_type", "msg"),
    [
        ("empty", "message_empty", "The message is empty."),
        (
            "too_long",
            "message_too_long",
            "The message is longer than 4000 characters.",
        ),
    ],
)
def test_a_message_the_service_refuses_is_a_validation_error(
    ai_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    reason: str,
    error_type: str,
    msg: str,
) -> None:
    monkeypatch.setattr(conversation, "send_message", _raising(InvalidMessage(reason)))
    response = _send(ai_client)
    assert response.status_code == 422
    assert response.json() == {
        "detail": "The request isn't valid.",
        "code": "validation_failed",
        "errors": [{"loc": ["text"], "msg": msg, "type": error_type}],
    }


def test_a_new_failure_needs_a_mapping() -> None:
    """Fails when the service gains a code, a reason or an exception."""
    assert set(get_args(chat.FailureCode)) == FAILURE_CODES

    tree = ast.parse(Path(conversation.__file__).read_text(encoding="utf-8"))
    raised: dict[str, set[str]] = {"SendRefused": set(), "InvalidMessage": set()}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in raised:
                (argument,) = node.args
                value = (
                    argument.value
                    if isinstance(argument, ast.Constant)
                    else getattr(conversation, ast.unparse(argument))
                )
                raised[node.func.id].add(value)
    assert raised["SendRefused"] == set(chat.REFUSALS)
    assert set(chat.REFUSALS) == {"no_api_key", "budget_hard_stop", "reply_in_progress"}
    assert raised["InvalidMessage"] == set(chat.INVALID_MESSAGES)

    exceptions = {
        value
        for value in vars(conversation).values()
        if inspect.isclass(value)
        and issubclass(value, Exception)
        and value.__module__ == conversation.__name__
    }
    assert exceptions == {
        SendRefused,
        InvalidMessage,
        MessageNotFound,
        ConversationNotFound,
    }


def test_the_fixed_values_match_the_database() -> None:
    def allowed(model: Any, name: str) -> set[str]:
        found: set[str] = set()
        for part in (model.model_fields[name].annotation,):
            for arg in get_args(part):
                found |= set(get_args(arg)) if get_args(arg) else {arg}
        return found - {type(None)}

    assert allowed(chat.ChatMessage, "role") == set(ROLES)
    assert allowed(chat.ChatMessage, "reply_status") == set(REPLY_STATUSES)
    assert allowed(chat.ChatMessage, "outcome") == set(OUTCOMES)
    assert allowed(chat.StatusResponse, "document") == set(DocumentState)


# Unexpected errors


def _surrogate_error() -> UnicodeEncodeError:
    try:
        f"ZQ{HALF}ZQ".encode()
    except UnicodeEncodeError as error:
        return error
    raise AssertionError


def _chained_error() -> RuntimeError:
    error = RuntimeError("ZQouterZQ")
    error.__cause__ = ValueError("ZQcauseZQ")
    error.__context__ = _surrogate_error()
    return error


def _validation_error() -> Exception:
    try:
        Settings(port="ZQportZQ")  # type: ignore[arg-type]
    except Exception as error:
        return error
    raise AssertionError


UNEXPECTED = [
    ValueError("ZQvalueZQ"),
    _surrogate_error(),
    _chained_error(),
    OperationalError("SELECT 1", {"text": "ZQparamZQ"}, sqlite3.Error("ZQdriverZQ")),
    BudgetRefused("paused"),
    SendRefused("ZQ_unmapped"),
    InvalidMessage("ZQ_unmapped"),
]

ROUTES: list[tuple[str, str, str, Any]] = [
    ("post_park", "POST", "/api/chat/park", "miles.ai.journal.park"),
    ("get_status", "GET", STATUS, "miles.api.chat.load_system_document"),
    (
        "get_current_conversation",
        "GET",
        CURRENT,
        "miles.ai.conversation.current_conversation_id",
    ),
    (
        "get_messages",
        "GET",
        "/api/chat/conversations/1/messages",
        "miles.ai.conversation.read_messages",
    ),
    ("post_message", "POST", MESSAGES, "miles.ai.conversation.send_message"),
    (
        "post_retry",
        "POST",
        f"{MESSAGES}/1/retry",
        "miles.ai.conversation.retry_message",
    ),
    (
        "post_conversation",
        "POST",
        CONVERSATIONS,
        "miles.ai.conversation.clear_conversation",
    ),
    (
        "delete_conversation",
        "DELETE",
        "/api/chat/conversations/1",
        "miles.ai.conversation.delete_conversation",
    ),
]


@pytest.mark.parametrize(("name", "method", "path", "place"), ROUTES)
def test_no_exception_leaves_a_route(
    ai_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
    name: str,
    method: str,
    path: str,
    place: str,
) -> None:
    caplog.set_level(logging.DEBUG)
    body = {"text": "ZQaskedZQ", "client_token": "ZQtokenZQ"}
    sent = {MESSAGES: body, "/api/chat/park": {"text": "ZQaskedZQ"}}.get(path, {})
    options = {} if method != "POST" else {"json": sent}
    for error in (*UNEXPECTED, _validation_error()):
        monkeypatch.setattr(place, _raising(error))
        caplog.clear()
        # The test client raises any exception that leaves the app.
        response = ai_client.request(method, path, **options)
        assert response.status_code == 500
        assert response.json() == INTERNAL_ERROR
        (record,) = [r for r in caplog.records if r.name == "miles.api.chat"]
        assert record.getMessage() == f"{name} failed: {type(error).__name__}"
        assert record.exc_info is None
        assert "ZQ" not in caplog.text + repr([vars(r) for r in caplog.records])
    assert "ZQ" not in "".join(capfd.readouterr())


def test_every_route_is_checked_above() -> None:
    routes = [route for route in chat.router.routes if isinstance(route, APIRoute)]
    assert len(routes) == len(chat.router.routes) == 8
    assert {route.endpoint.__name__ for route in routes} == {r[0] for r in ROUTES}


@pytest.mark.parametrize("cause", ["error", "reply"])
def test_an_error_after_the_call_fails_the_message_and_can_be_retried(
    ai_client: TestClient,
    ai_app: FastAPI,
    fake_claude: FakeClaudeClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    cause: str,
) -> None:
    caplog.set_level(logging.DEBUG)
    with monkeypatch.context() as patch:
        if cause == "error":
            patch.setattr(
                conversation, "_store_reply", _raising(RuntimeError("ZQstoreZQ"))
            )
        else:
            fake_claude.queue(make_reply(f"ZQreplyZQ{HALF}"))
        response = _send(ai_client, "ZQaskedZQ", "ZQtokenZQ")
    assert response.status_code == 500
    assert response.json() == INTERNAL_ERROR
    assert ai_app.state.engine.pool.checkedout() == 0
    name = "RuntimeError" if cause == "error" else "UnicodeEncodeError"
    assert f"post_message failed: {name}" in caplog.text
    assert "ZQ" not in caplog.text

    (message,) = ai_client.get(CURRENT).json()["messages"]
    assert message["reply_status"] == "failed"
    assert message["failure_code"] == "internal_error"
    assert _retry(ai_client, message["id"]).json()["reply"]["text"] == "ok"


# Exactly one paid call


def test_a_repeated_token_returns_what_is_stored(
    ai_client: TestClient, ai_app: FastAPI, fake_claude: FakeClaudeClient
) -> None:
    first = _send(ai_client, token="same")
    again = _send(ai_client, "different words", "same")
    assert first.status_code == again.status_code == 200
    assert first.json() == again.json()
    assert len(fake_claude.requests) == 1
    assert len(_stored(ai_app.state.engine)) == 2


def test_retry_of_an_answered_or_unknown_message_makes_no_call(
    ai_client: TestClient, ai_app: FastAPI, fake_claude: FakeClaudeClient
) -> None:
    sent = _send(ai_client).json()
    assert _retry(ai_client, sent["owner_message"]["id"]).json() == sent
    for message_id in (sent["reply"]["id"], 9999, chat.MAX_ID):
        response = _retry(ai_client, message_id)
        assert response.status_code == 404
        assert response.json() == {
            "detail": "No message has this id.",
            "code": "not_found",
        }

    current = sent["owner_message"]["conversation_id"]
    _add(ai_app.state.engine, _owner(current, reply_status="pending"))
    for response in (
        _retry(ai_client, sent["owner_message"]["id"]),
        _send(ai_client, token="token-2"),
    ):
        assert response.status_code == 409
        assert response.json() == IN_PROGRESS
    assert len(fake_claude.requests) == 1


class WaitingClient(FakeClaudeClient):
    """Answers only once ``release`` is set. ``entered`` says a call has begun."""

    def __init__(self) -> None:
        super().__init__()
        self.entered = threading.Event()
        self.release = threading.Event()
        self.checked_out: list[int] = []
        self.engine: Any = None

    def send(self, **request: Any) -> Reply:
        self.checked_out.append(self.engine.pool.checkedout())
        self.entered.set()
        assert self.release.wait(WAIT), "the call was never released"
        return super().send(**request)


@pytest.fixture
def waiting() -> WaitingClient:
    return WaitingClient()


@pytest.fixture
def waiting_client(settings: Settings, waiting: WaitingClient) -> Iterator[TestClient]:
    app = create_app(settings, claude_client=waiting)
    with _started(app) as client:
        waiting.engine = app.state.engine
        yield client


def _in_thread(
    action: Callable[[], httpx.Response], results: list[httpx.Response]
) -> threading.Thread:
    thread = threading.Thread(target=lambda: results.append(action()), daemon=True)
    thread.start()
    return thread


def test_everything_else_is_refused_while_a_reply_is_pending(
    waiting: WaitingClient, waiting_client: TestClient
) -> None:
    client = waiting_client
    results: list[httpx.Response] = []
    thread = _in_thread(lambda: _send(client, token="same"), results)
    try:
        assert waiting.entered.wait(WAIT)
        assert waiting.checked_out == [0]
        current = client.get(CURRENT).json()
        (message,) = current["messages"]
        assert message["reply_status"] == "pending"
        for response in (
            _clear(client),
            _delete(client, current["conversation_id"]),
            _send(client, token="same"),
            _send(client, token="another"),
            _retry(client, message["id"]),
        ):
            assert response.status_code == 409
            assert response.json() == IN_PROGRESS
        assert client.get(CURRENT).json() == current
    finally:
        waiting.release.set()
        thread.join(WAIT)
    assert not thread.is_alive()
    (sent,) = results
    assert sent.status_code == 200
    assert sent.json()["reply"]["text"] == "ok"
    assert _send(client, token="same").json() == sent.json()
    assert len(waiting.requests) == 1

    deleted = _delete(client, current["conversation_id"])
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True}
    assert client.get(CURRENT).json() == EMPTY
    with Session(waiting.engine) as session:
        assert len(session.exec(select(AICall)).all()) == 1
    following = _send(client, token="next").json()["owner_message"]
    assert following["conversation_id"] > current["conversation_id"]


class MeetingLock:
    """The claim lock. Its first holder waits until a second thread wants it."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.held = threading.Event()
        self.contended = threading.Event()

    def __enter__(self) -> None:
        if not self.held.is_set():
            self.lock.acquire()
            self.held.set()
            assert self.contended.wait(WAIT), "the second request never came"
        elif not self.lock.acquire(blocking=False):
            self.contended.set()
            self.lock.acquire()

    def __exit__(self, *error: object) -> None:
        self.lock.release()

    def locked(self) -> bool:
        return self.lock.locked()


def _at_once(
    monkeypatch: pytest.MonkeyPatch,
    waiting: WaitingClient,
    first: Callable[[], httpx.Response],
    second: Callable[[], httpx.Response],
) -> list[httpx.Response]:
    """Both answers. ``second`` arrives while ``first`` holds the claim lock.

    Any call to Claude goes on only once one of the two has been answered.
    """
    lock = MeetingLock()
    monkeypatch.setattr(conversation, "_CLAIM_LOCK", lock)

    def run(action: Callable[[], httpx.Response]) -> httpx.Response:
        try:
            return action()
        finally:
            waiting.release.set()

    results: list[list[httpx.Response]] = [[], []]
    threads = [_in_thread(lambda: run(first), results[0])]
    assert lock.held.wait(WAIT)
    threads.append(_in_thread(lambda: run(second), results[1]))
    for thread in threads:
        thread.join(2 * WAIT)
        assert not thread.is_alive()
    return [answers[0] for answers in results]


@pytest.mark.parametrize("second_token", ["one", "two"], ids=["same", "different"])
def test_two_sends_at_once_make_one_call(
    waiting: WaitingClient,
    waiting_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    second_token: str,
) -> None:
    won, lost = _at_once(
        monkeypatch,
        waiting,
        lambda: _send(waiting_client, token="one"),
        lambda: _send(waiting_client, token=second_token),
    )
    assert (won.status_code, lost.status_code) == (200, 409)
    assert lost.json() == IN_PROGRESS
    assert won.json()["reply"]["text"] == "ok"
    assert len(waiting.requests) == 1
    assert len(_stored(waiting.engine)) == 2


def test_two_retries_at_once_make_one_call(
    waiting: WaitingClient, waiting_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    waiting.release.set()
    message_id = _failed(waiting_client, waiting)
    waiting.release.clear()
    won, lost = _at_once(
        monkeypatch,
        waiting,
        lambda: _retry(waiting_client, message_id),
        lambda: _retry(waiting_client, message_id),
    )
    assert (won.status_code, lost.status_code) == (200, 409)
    assert len(waiting.requests) == 2  # The failed call, then one retry.
    assert _stored(waiting.engine) == [
        ("owner", "answered", None),
        ("miles", None, None),
    ]


def test_a_delete_that_meets_a_send_being_claimed_is_refused(
    waiting: WaitingClient, waiting_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    (current,) = _add(waiting.engine, Conversation())
    sent, deleted = _at_once(
        monkeypatch,
        waiting,
        lambda: _send(waiting_client),
        lambda: _delete(waiting_client, current),
    )
    assert (sent.status_code, deleted.status_code) == (200, 409)
    assert deleted.json() == IN_PROGRESS
    assert sent.json()["reply"]["conversation_id"] == current


def test_a_send_that_meets_a_delete_starts_a_new_conversation(
    waiting: WaitingClient, waiting_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    (current,) = _add(waiting.engine, Conversation())
    deleted, sent = _at_once(
        monkeypatch,
        waiting,
        lambda: _delete(waiting_client, current),
        lambda: _send(waiting_client),
    )
    assert (deleted.status_code, sent.status_code) == (200, 200)
    assert sent.json()["reply"]["conversation_id"] > current
    assert len(waiting.requests) == 1


# Bad requests


def _json(value: object) -> dict[str, Any]:
    return {
        "content": json.dumps(value),
        "headers": {"content-type": "application/json"},
    }


GOOD = {"text": "ZQaskedZQ", "client_token": "ZQtokenZQ"}
BAD_BODIES: list[tuple[str, dict[str, Any], list[Any], str]] = [
    ("surrogate", _json(GOOD | {"text": f"ZQ{HALF}ZQ"}), ["text"], "lone_surrogate"),
    (
        "token surrogate",
        _json(GOOD | {"client_token": f"ZQ{HALF}ZQ"}),
        ["client_token"],
        "lone_surrogate",
    ),
    ("name surrogate", _json(GOOD | {f"a{HALF}": "ZQ"}), [], "string_unicode"),
    ("empty", _json(GOOD | {"text": ""}), ["text"], "string_too_short"),
    ("blank", _json(GOOD | {"text": " \n\t"}), ["text"], "message_empty"),
    ("long", _json(GOOD | {"text": "ZQ" * 2001}), ["text"], "string_too_long"),
    ("not text", _json(GOOD | {"text": ["ZQ"]}), ["text"], "string_type"),
    ("no text", _json({"client_token": "ZQ"}), ["text"], "missing"),
    ("no token", _json({"text": "ZQ"}), ["client_token"], "missing"),
    (
        "empty token",
        _json(GOOD | {"client_token": ""}),
        ["client_token"],
        "string_too_short",
    ),
    (
        "long token",
        _json(GOOD | {"client_token": "ZQ" * 101}),
        ["client_token"],
        "string_too_long",
    ),
    ("extra", _json(GOOD | {"extra": "ZQ"}), ["extra"], "extra_forbidden"),
    ("list", _json(["ZQ"]), [], "model_attributes_type"),
    ("string", _json("ZQ"), [], "model_attributes_type"),
    (
        "broken",
        _json(GOOD) | {"content": '{"text": "ZQ"'},
        [],
        "json_invalid",
    ),
    (
        "plain text",
        _json(GOOD) | {"headers": {"content-type": "text/plain"}},
        [],
        "model_attributes_type",
    ),
    ("form", {"data": GOOD}, [], "model_attributes_type"),
]


@pytest.mark.parametrize(
    ("options", "loc", "error_type"),
    [case[1:] for case in BAD_BODIES],
    ids=[case[0] for case in BAD_BODIES],
)
def test_a_bad_message_is_refused_and_never_repeated(
    ai_client: TestClient,
    ai_app: FastAPI,
    fake_claude: FakeClaudeClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    options: dict[str, Any],
    loc: list[Any],
    error_type: str,
) -> None:
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(conversation, "send_message", _never)
    response = ai_client.post(MESSAGES, **options)
    assert response.status_code == 422
    body = response.json()
    assert (body["detail"], body["code"]) == (
        "The request isn't valid.",
        "validation_failed",
    )
    assert [(entry["loc"], entry["type"]) for entry in body["errors"]] == [
        (loc, error_type)
    ]
    assert "ZQ" not in response.text + caplog.text
    assert _stored(ai_app.state.engine) == []
    assert fake_claude.requests == []


@pytest.mark.parametrize(
    "options",
    [
        {},
        _json({"text": "ZQ"}),
        _json({f"ZQ{HALF}": 1}),
        _json(["ZQ"]),
        _json(None),
        {"content": "{}", "headers": {"content-type": "text/plain"}},
    ],
    ids=["none", "field", "name surrogate", "list", "null", "plain text"],
)
def test_a_retry_needs_an_empty_json_object(
    ai_client: TestClient, monkeypatch: pytest.MonkeyPatch, options: dict[str, Any]
) -> None:
    monkeypatch.setattr(conversation, "retry_message", _never)
    response = ai_client.post(f"{MESSAGES}/1/retry", **options)
    assert response.status_code == 422
    assert response.json()["code"] == "validation_failed"
    assert "ZQ" not in response.text


def test_a_body_that_is_not_utf8_is_refused(
    ai_client: TestClient,
    ai_app: FastAPI,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    response = ai_client.post(
        MESSAGES,
        content=b'{"text": "ZQ\xff", "client_token": "ZQ"}',
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 400
    assert response.json() == {"detail": "There was an error parsing the body"}
    assert "ZQ" not in caplog.text
    assert _stored(ai_app.state.engine) == []


# Clearing


def test_a_cleared_chat_reads_as_empty_after_a_restart(
    settings: Settings, fake_claude: FakeClaudeClient
) -> None:
    with _started(create_app(settings, claude_client=fake_claude)) as client:
        sent = _send(client).json()["owner_message"]
        cleared = _clear(client)
        assert cleared.status_code == 200
        assert cleared.json() == {"cleared": True}

    app = create_app(settings, claude_client=fake_claude)
    with _started(app) as client:
        current = client.get(CURRENT).json()
        assert current["conversation_id"] > sent["conversation_id"]
        assert current["messages"] == []
        assert current["older_before"] is None
        assert len(_stored(app.state.engine)) == 2


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"data": {"a": "b"}},
        {"content": "{}", "headers": {"content-type": "text/plain"}},
        _json({"conversation_id": 1}),
    ],
    ids=["none", "form", "plain text", "extra"],
)
def test_only_an_empty_json_object_clears(
    ai_client: TestClient, monkeypatch: pytest.MonkeyPatch, options: dict[str, Any]
) -> None:
    monkeypatch.setattr(conversation, "clear_conversation", _never)
    assert ai_client.post(CONVERSATIONS, **options).status_code == 422


# Ids and paging


@pytest.mark.parametrize("value", ["0", "-1", str(2**63), "9" * 30, "abc"])
def test_ids_out_of_range_never_reach_the_service(
    ai_client: TestClient, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    for name in ("read_messages", "retry_message", "delete_conversation"):
        monkeypatch.setattr(conversation, name, _never)
    page = "/api/chat/conversations/{}/messages"
    for response, loc in (
        (ai_client.get(page.format(value)), ["path", "conversation_id"]),
        (_delete(ai_client, value), ["path", "conversation_id"]),  # type: ignore[arg-type]
        (_retry(ai_client, value), ["path", "message_id"]),  # type: ignore[arg-type]
        (ai_client.get(page.format(1), params={"before": value}), ["query", "before"]),
    ):
        assert response.status_code == 422
        body = response.json()
        assert body["code"] == "validation_failed"
        assert [entry["loc"] for entry in body["errors"]] == [loc]
        assert value not in [entry["msg"] for entry in body["errors"]]


@pytest.mark.parametrize("limit", [0, PAGE_SIZE + 1])
def test_a_limit_out_of_range_is_refused(ai_client: TestClient, limit: int) -> None:
    response = ai_client.get(
        "/api/chat/conversations/1/messages", params={"limit": limit}
    )
    assert response.status_code == 422


@pytest.mark.parametrize("conversation_id", [1, chat.MAX_ID])
def test_an_unknown_conversation_is_not_found(
    ai_client: TestClient, conversation_id: int
) -> None:
    for response in (
        ai_client.get(f"/api/chat/conversations/{conversation_id}/messages"),
        _delete(ai_client, conversation_id),
    ):
        assert response.status_code == 404
        assert response.json() == {
            "detail": "No conversation has this id.",
            "code": "not_found",
        }


def test_older_pages(ai_client: TestClient, ai_app: FastAPI) -> None:
    engine = ai_app.state.engine
    (current,) = _add(engine, Conversation())
    ids = _add(engine, *[_owner(current) for _ in range(PAGE_SIZE + 3)])
    path = f"/api/chat/conversations/{current}/messages"

    newest = ai_client.get(CURRENT).json()
    assert newest["conversation_id"] == current
    assert [message["id"] for message in newest["messages"]] == ids[3:]
    assert newest["older_before"] == ids[3]
    assert ai_client.get(path).json() == newest
    assert ai_client.get(path, params={"before": chat.MAX_ID}).json() == newest

    older = ai_client.get(path, params={"before": newest["older_before"]}).json()
    assert [message["id"] for message in older["messages"]] == ids[:3]
    assert older["older_before"] is None
    two = ai_client.get(path, params={"limit": 2}).json()
    assert [message["id"] for message in two["messages"]] == ids[-2:]


def test_a_conversation_deleted_between_the_two_reads_is_empty(
    ai_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _send(ai_client)
    monkeypatch.setattr(
        conversation, "read_messages", _raising(ConversationNotFound(1))
    )
    response = ai_client.get(CURRENT)
    assert response.status_code == 200
    assert response.json() == EMPTY


# The start


def test_the_first_request_sees_both_sweeps(
    settings: Settings, ai_app: FastAPI
) -> None:
    with _started(create_app(settings)) as client:
        engine = client.app.state.engine  # type: ignore[attr-defined]
        (current,) = _add(engine, Conversation())
        _add(engine, _owner(current, reply_status="pending"))
        _add(engine, _call(outcome="started", cost_is_estimate=True))
    with _started(ai_app) as client:
        (message,) = client.get(CURRENT).json()["messages"]
        with Session(ai_app.state.engine) as session:
            assert session.exec(select(AICall.outcome)).all() == ["unknown"]
        assert message["reply_status"] == "failed"
        assert message["failure_code"] == "interrupted"
        assert _retry(client, message["id"]).json()["reply"]["text"] == "ok"


# The shape of the routes


def test_text_travels_only_in_json_bodies(ai_client: TestClient) -> None:
    paths = ai_client.get("/openapi.json").json()["paths"]
    operations = {
        (method, path): operation
        for path, methods in paths.items()
        if path.startswith("/api/chat")
        for method, operation in methods.items()
    }
    assert len(operations) == 8
    for (method, _), operation in operations.items():
        assert ("requestBody" in operation) == (method == "post")
        for parameter in operation.get("parameters", []):
            schema = parameter["schema"]
            types = {option["type"] for option in schema.get("anyOf", [schema])}
            assert types <= {"integer", "null"}, parameter["name"]


def test_routes_run_in_threads_and_take_no_session() -> None:
    for route in chat.router.routes:
        assert isinstance(route, APIRoute)
        assert not inspect.iscoroutinefunction(inspect.unwrap(route.endpoint))
        assert not inspect.iscoroutinefunction(route.endpoint)
    path = SRC / "miles" / "api" / "chat.py"
    names = imported_names(path)
    assert "miles.api.deps.EngineDep" in names
    source = path.read_text(encoding="utf-8")
    assert "SessionDep" not in source
    assert "get_session" not in source


def test_models_never_show_their_input() -> None:
    models = [
        value
        for value in vars(chat).values()
        if inspect.isclass(value) and issubclass(value, chat._Model)
    ]
    assert len(models) == 14
    assert all(model.model_config["hide_input_in_errors"] for model in models)


# Logs of the real server


LOGGERS = ("", "uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi")


class Records(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        # format() adds the traceback, as the server's own handlers do.
        self.lines.append(f"{record.name} {self.format(record)} {vars(record)!r}")


@pytest.fixture
def log_lines() -> Iterator[Callable[[], list[str]]]:
    """Call it once the server is configured: it captures everything at DEBUG.

    Except SQLAlchemy, at INFO: every statement, but not the rows it reads. At DEBUG
    it logs those rows whole, so nothing in MILES may ever turn that on.
    """
    handler = Records()
    loggers = [logging.getLogger(name) for name in (*LOGGERS, "sqlalchemy")]
    before = [(each.level, each.propagate, each.handlers[:]) for each in loggers]

    def start() -> list[str]:
        for each in loggers:
            each.setLevel(logging.INFO if each.name == "sqlalchemy" else logging.DEBUG)
            each.addHandler(handler)
        return handler.lines

    yield start
    for each, (level, propagate, handlers) in zip(loggers, before, strict=True):
        each.setLevel(level)
        each.propagate = propagate
        each.handlers[:] = handlers


def test_the_real_server_logs_no_text(
    settings: Settings,
    fake_claude: FakeClaudeClient,
    free_port: int,
    monkeypatch: pytest.MonkeyPatch,
    log_lines: Callable[[], list[str]],
    capfd: pytest.CaptureFixture[str],
) -> None:
    app = create_app(settings, claude_client=fake_claude)
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=free_port))
    lines = log_lines()
    with bind_socket(free_port) as sock:
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        thread.start()
        try:
            deadline = time.monotonic() + 30
            while not server.started and thread.is_alive():
                assert time.monotonic() < deadline, "the server did not start"
                time.sleep(0.02)
            base = f"http://{HOST}:{free_port}"
            with httpx.Client(base_url=base, trust_env=False) as client:
                fake_claude.queue(make_reply("ZQreplyZQ"))
                sent = client.post(MESSAGES, json=GOOD)
                assert sent.json()["reply"]["text"] == "ZQreplyZQ"
                assert "ZQdocumentZQ" in fake_claude.requests[0].messages[-1].text
                assert "ZQreplyZQ" in client.get(CURRENT).text
                refused = client.post(MESSAGES, **_json(GOOD | {f"a{HALF}": "ZQ"}))
                assert refused.status_code == 422
                monkeypatch.setattr(
                    conversation, "_store_reply", _raising(_chained_error())
                )
                again = client.post(MESSAGES, json=GOOD | {"client_token": "ZQnextZQ"})
                assert again.status_code == 500
                assert again.json() == INTERNAL_ERROR
        finally:
            server.should_exit = True
            thread.join(timeout=30)
    assert not thread.is_alive()
    access = [line for line in lines if line.startswith("uvicorn.access ")]
    assert any(f"POST {MESSAGES}" in line and " 200" in line for line in access)
    assert any("post_message failed: RuntimeError" in line for line in lines)
    assert any(line.startswith("sqlalchemy") for line in lines)
    assert [line for line in lines if "ZQ" in line] == []
    assert "ZQ" not in "".join(capfd.readouterr())
