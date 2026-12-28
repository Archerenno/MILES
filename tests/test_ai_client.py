"""The real Claude client, driven through the SDK against an ``httpx2`` mock transport.

No test here reaches the network: every client that sends is built by
``client_factory``, which always passes a mock transport.
"""

import json
import logging
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest
from pydantic import SecretStr

from miles.ai.client import (
    REQUEST_TIMEOUT_SECONDS,
    AIUnavailable,
    AnthropicClaudeClient,
    InvalidApiKey,
    Reply,
    Turn,
    Usage,
)

KEY = "sk-ant-invented-miles-000"
OTHER_KEY = "sk-ant-invented-other-000"
OTHER_TOKEN = "sk-ant-oat-invented-token-000"
UNUSED_URL = "http://127.0.0.1:9"
MESSAGES_URL = "https://api.anthropic.com/v1/messages"

Handler = Callable[[httpx2.Request], httpx2.Response]


def message_body(
    content: list[dict[str, Any]] | None = None,
    *,
    stop_reason: str = "end_turn",
    stop_details: dict[str, Any] | None = None,
    usage: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """A full "Create a Message" response, with invented ids."""
    if content is None:
        content = [{"type": "text", "text": "Hello.", "citations": None}]
    if usage is None:
        usage = {
            "input_tokens": 2095,
            "output_tokens": 503,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
            "cache_creation": {
                "ephemeral_5m_input_tokens": 0,
                "ephemeral_1h_input_tokens": 0,
            },
            "output_tokens_details": {"thinking_tokens": 120},
            "server_tool_use": None,
            "service_tier": "standard",
            "speed": "standard",
            "inference_geo": "global",
        }
    return {
        "id": "msg_test_0001",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "stop_details": stop_details,
        "usage": usage,
    }


def error_body(error_type: str, message: str, **extra: Any) -> dict[str, Any]:
    return {
        "type": "error",
        "error": {"type": error_type, "message": message, **extra},
        "request_id": "req_test_0001",
    }


class Recorder:
    """A mock-transport handler that records every request."""

    def __init__(self, respond: Handler) -> None:
        self.respond = respond
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return self.respond(request)


def reply_with(status: int, body: object) -> Recorder:
    return Recorder(lambda request: httpx2.Response(status, json=body))


@pytest.fixture
def client_factory() -> Iterator[Callable[..., AnthropicClaudeClient]]:
    """Builds real clients on mock transports, and closes them afterwards."""
    opened: list[httpx2.Client] = []

    def build(handler: Handler, key: str = KEY) -> AnthropicClaudeClient:
        http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler))
        opened.append(http)
        return AnthropicClaudeClient(SecretStr(key), http_client=http)

    yield build
    for http in opened:
        http.close()


def send(
    client: AnthropicClaudeClient, system: str = "Be brief.", **kwargs: Any
) -> Reply:
    messages = kwargs.pop("messages", [Turn("user", "Hi")])
    return client.send(
        model="claude-haiku-5-5",
        system=system,
        messages=messages,
        max_tokens=kwargs.pop("max_tokens", 1024),
    )


# Happy paths


def test_reply_text_is_the_text_blocks_joined_without_thinking(client_factory) -> None:
    content = [
        {"type": "thinking", "thinking": "secret plan", "signature": "sig-invented"},
        {"type": "text", "text": "First part. ", "citations": None},
        {"type": "redacted_thinking", "data": "invented"},
        {"type": "text", "text": "Second part.", "citations": None},
    ]
    client = client_factory(reply_with(200, message_body(content)))
    reply = send(client)
    assert reply.text == "First part. Second part."
    assert reply.stop_reason == "end_turn"


def test_refusal_stop_reason_is_passed_through(client_factory) -> None:
    body = message_body(
        [{"type": "text", "text": "I can't help with that.", "citations": None}],
        stop_reason="refusal",
        stop_details={"type": "refusal", "category": None, "explanation": None},
    )
    reply = send(client_factory(reply_with(200, body)))
    assert reply.stop_reason == "refusal"
    assert reply.text == "I can't help with that."


def test_max_tokens_with_only_thinking_gives_empty_text(client_factory) -> None:
    body = message_body(
        [{"type": "thinking", "thinking": "Let me", "signature": "sig-invented"}],
        stop_reason="max_tokens",
    )
    reply = send(client_factory(reply_with(200, body)))
    assert reply == Reply(text="", stop_reason="max_tokens", usage=reply.usage)


def test_unknown_stop_reason_is_passed_through(client_factory) -> None:
    body = message_body(stop_reason="something_new")
    assert send(client_factory(reply_with(200, body))).stop_reason == "something_new"


def test_every_usage_field_arrives_in_the_right_place(client_factory) -> None:
    usage = {
        "input_tokens": 11,
        "output_tokens": 22,
        "cache_creation_input_tokens": 33 + 44,
        "cache_read_input_tokens": 55,
        "cache_creation": {
            "ephemeral_5m_input_tokens": 33,
            "ephemeral_1h_input_tokens": 44,
        },
        "output_tokens_details": {"thinking_tokens": 7},
        "server_tool_use": None,
        "service_tier": "standard",
        "speed": "standard",
        "inference_geo": "global",
    }
    reply = send(client_factory(reply_with(200, message_body(usage=usage))))
    assert reply.usage == Usage(
        input_tokens=11,
        cache_write_5m_tokens=33,
        cache_write_1h_tokens=44,
        cache_read_tokens=55,
        output_tokens=22,
    )


def test_cache_writes_without_a_breakdown_count_as_one_hour(client_factory) -> None:
    usage = {
        "input_tokens": 5,
        "output_tokens": 6,
        "cache_creation_input_tokens": 70,
        "cache_read_input_tokens": None,
    }
    reply = send(client_factory(reply_with(200, message_body(usage=usage))))
    assert reply.usage == Usage(5, 0, 70, 0, 6)


def test_cache_writes_the_breakdown_misses_go_to_one_hour(client_factory) -> None:
    usage = {
        "input_tokens": 5,
        "output_tokens": 6,
        "cache_creation_input_tokens": 100,
        "cache_creation": {"ephemeral_5m_input_tokens": 30},
    }
    reply = send(client_factory(reply_with(200, message_body(usage=usage))))
    assert reply.usage == Usage(5, 30, 70, 0, 6)


def test_missing_optional_usage_counts_are_zero(client_factory) -> None:
    usage = {"input_tokens": 5, "output_tokens": 6}
    reply = send(client_factory(reply_with(200, message_body(usage=usage))))
    assert reply.usage == Usage(5, 0, 0, 0, 6)


def assert_request_is_miles_own(request: httpx2.Request) -> None:
    assert request.method == "POST"
    assert str(request.url) == MESSAGES_URL
    assert request.headers["x-api-key"] == KEY
    assert "authorization" not in request.headers
    assert "anthropic-beta" not in request.headers
    assert "anthropic-workspace-id" not in request.headers
    assert "traceparent" not in request.headers


def test_outgoing_request_has_only_the_allowed_fields(client_factory) -> None:
    recorder = reply_with(200, message_body())
    client = client_factory(recorder)
    messages = [Turn("user", "Hi"), Turn("assistant", "Hello"), Turn("user", "Bye")]
    send(client, system="Be brief.", messages=messages, max_tokens=321)

    [request] = recorder.requests
    assert_request_is_miles_own(request)
    body = json.loads(request.content)
    assert set(body) == {"model", "max_tokens", "messages", "system", "output_config"}
    assert body["model"] == "claude-haiku-5-5"
    assert body["max_tokens"] == 321
    assert body["system"] == "Be brief."
    assert body["output_config"] == {"effort": "low"}
    assert body["messages"] == [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Hello"},
        {"role": "user", "content": "Bye"},
    ]


def test_empty_system_prompt_is_left_out(client_factory) -> None:
    recorder = reply_with(200, message_body())
    send(client_factory(recorder), system="")
    body = json.loads(recorder.requests[0].content)
    assert set(body) == {"model", "max_tokens", "messages", "output_config"}


def test_timeout_is_sixty_seconds_in_every_phase(client_factory) -> None:
    recorder = reply_with(200, message_body())
    send(client_factory(recorder))
    timeout = recorder.requests[0].extensions["timeout"]
    assert REQUEST_TIMEOUT_SECONDS == 60.0
    assert timeout == {"connect": 60.0, "read": 60.0, "write": 60.0, "pool": 60.0}


@pytest.mark.parametrize(("max_tokens", "seconds"), [(2_000, 60.0), (2_001, 240.0)])
def test_only_a_long_reply_waits_longer(client_factory, max_tokens, seconds) -> None:
    recorder = reply_with(200, message_body())
    send(client_factory(recorder), max_tokens=max_tokens)
    assert recorder.requests[0].extensions["timeout"]["read"] == seconds


# Ambient credential and address sources


def write_stored_sign_in(config_dir: Path) -> None:
    """A stored sign-in in the SDK's profile format, with a base_url of its own."""
    (config_dir / "configs").mkdir(parents=True)
    (config_dir / "credentials").mkdir()
    (config_dir / "configs" / "default.json").write_text(
        json.dumps(
            {
                "authentication": {"type": "user_oauth"},
                "base_url": UNUSED_URL,
                "workspace_id": "wrkspc_invented",
            }
        ),
        encoding="utf-8",
    )
    (config_dir / "credentials" / "default.json").write_text(
        json.dumps({"access_token": OTHER_TOKEN, "expires_at": 4102444800}),
        encoding="utf-8",
    )


API_KEY = {"ANTHROPIC_API_KEY": OTHER_KEY}
AUTH_TOKEN = {"ANTHROPIC_AUTH_TOKEN": OTHER_TOKEN}
BASE_URL = {"ANTHROPIC_BASE_URL": UNUSED_URL}
FEDERATION = {
    "ANTHROPIC_FEDERATION_RULE_ID": "fdrl_invented",
    "ANTHROPIC_ORGANIZATION_ID": "org-invented",
    "ANTHROPIC_IDENTITY_TOKEN": "eyJ.invented.jwt",
}
CUSTOM_HEADERS = {
    "ANTHROPIC_CUSTOM_HEADERS": (
        f"Authorization: Bearer {OTHER_TOKEN}\n"
        f"x-api-key: {OTHER_KEY}\n"
        "anthropic-beta: invented-beta"
    )
}
TELEMETRY = {
    "ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE": "content",
    "ANTHROPIC_OPEN_TELEMETRY_PROPAGATION": "true",
}
EMPTY = {
    name: ""
    for name in (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_PROFILE",
        "ANTHROPIC_CONFIG_DIR",
        "ANTHROPIC_FEDERATION_RULE_ID",
        "ANTHROPIC_ORGANIZATION_ID",
        "ANTHROPIC_IDENTITY_TOKEN",
        "ANTHROPIC_CUSTOM_HEADERS",
    )
}


@pytest.mark.parametrize(
    ("variables", "stored_sign_in"),
    [
        (API_KEY, False),
        (AUTH_TOKEN, False),
        (BASE_URL, False),
        ({}, True),
        ({"ANTHROPIC_PROFILE": "default"}, True),
        (FEDERATION, False),
        (CUSTOM_HEADERS, False),
        (TELEMETRY, False),
        (
            {
                **API_KEY,
                **AUTH_TOKEN,
                **BASE_URL,
                **FEDERATION,
                **CUSTOM_HEADERS,
                **TELEMETRY,
                "ANTHROPIC_PROFILE": "default",
            },
            True,
        ),
        (EMPTY, False),
    ],
    ids=[
        "api-key",
        "auth-token",
        "base-url",
        "stored-sign-in",
        "stored-sign-in-with-profile",
        "federation",
        "custom-headers",
        "telemetry",
        "all-together",
        "all-empty",
    ],
)
def test_ambient_sources_change_nothing(
    client_factory,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    variables: dict[str, str],
    stored_sign_in: bool,
) -> None:
    if stored_sign_in:
        config_dir = tmp_path / "anthropic-config"
        write_stored_sign_in(config_dir)
        monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(config_dir))
    for name, value in variables.items():
        monkeypatch.setenv(name, value)

    recorder = reply_with(200, message_body())
    send(client_factory(recorder))

    [request] = recorder.requests
    assert_request_is_miles_own(request)


def test_open_telemetry_is_turned_off_in_the_constructor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # With no OpenTelemetry SDK installed, leaving the setting out changes no
    # request, so the argument itself is what's checked.
    built: list[dict[str, Any]] = []
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kwargs: built.append(kwargs))
    AnthropicClaudeClient(SecretStr(KEY))
    [arguments] = built
    assert arguments["open_telemetry"] == {"traces": False, "propagation": False}


def test_telemetry_variables_do_not_turn_propagation_on(
    client_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in TELEMETRY.items():
        monkeypatch.setenv(name, value)
    client = client_factory(reply_with(200, message_body()))
    assert client._sdk.open_telemetry["propagation"] is False


def test_the_transport_logger_is_held_at_warning(
    client_factory,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv("ANTHROPIC_LOG", "debug")
    caplog.set_level(logging.DEBUG)
    logging.getLogger("httpcore2").setLevel(logging.NOTSET)
    client_factory(reply_with(200, message_body()))
    for name in ("httpcore2.http11", "httpcore2.connection"):
        assert logging.getLogger(name).getEffectiveLevel() >= logging.WARNING


# One request per send


def raise_transport(error: type[Exception]) -> Recorder:
    def respond(request: httpx2.Request) -> httpx2.Response:
        raise error("invented transport failure", request=request)

    return Recorder(respond)


@pytest.mark.parametrize(
    "recorder_factory",
    [
        lambda: reply_with(429, error_body("rate_limit_error", "slow down")),
        lambda: reply_with(500, error_body("api_error", "oops")),
        lambda: reply_with(529, error_body("overloaded_error", "busy")),
        lambda: raise_transport(httpx2.ConnectError),
        lambda: raise_transport(httpx2.ReadTimeout),
    ],
    ids=["429", "500", "529", "connect-error", "read-timeout"],
)
def test_a_failure_sends_exactly_one_request(client_factory, recorder_factory) -> None:
    recorder = recorder_factory()
    with pytest.raises(AIUnavailable):
        send(client_factory(recorder))
    assert len(recorder.requests) == 1


# Key handling


def test_surrounding_whitespace_is_stripped_from_the_key(client_factory) -> None:
    recorder = reply_with(200, message_body())
    send(client_factory(recorder, key=f"  {KEY}\n"))
    assert recorder.requests[0].headers["x-api-key"] == KEY


@pytest.mark.parametrize(
    "bad_key",
    [
        "",
        "   ",
        "sk-ant-invented inner",
        "sk-ant-invented\nline",
        "sk-ant-invented-é",
        "sk\x00ant",
    ],
    ids=["empty", "whitespace-only", "inner-space", "newline", "non-ascii", "control"],
)
def test_unusable_key_is_refused_without_showing_it(
    client_factory, bad_key: str
) -> None:
    with pytest.raises(InvalidApiKey) as raised:
        client_factory(reply_with(200, message_body()), key=bad_key)
    error = raised.value
    assert isinstance(error, ValueError)
    shown = str(error) + repr(error) + repr(error.args)
    if bad_key.strip():
        assert bad_key.strip() not in shown
        assert "sk-ant-invented" not in shown


# Argument checks


@pytest.mark.parametrize(
    ("messages", "max_tokens"),
    [
        ([], 10),
        ([Turn("assistant", "PROMPTTEXT-a"), Turn("user", "PROMPTTEXT-b")], 10),
        ([Turn("user", "PROMPTTEXT-a"), Turn("assistant", "PROMPTTEXT-b")], 10),
        ([Turn("system", "PROMPTTEXT-a")], 10),  # type: ignore[arg-type]
        ([Turn("user", "PROMPTTEXT-a")], 0),
        ([Turn("user", "PROMPTTEXT-a")], -5),
        ([Turn("user", "PROMPTTEXT-a")], True),
        ([Turn("user", "PROMPTTEXT-a")], 10.0),
    ],
    ids=[
        "empty",
        "first-assistant",
        "last-assistant",
        "unknown-role",
        "zero-max-tokens",
        "negative-max-tokens",
        "bool-max-tokens",
        "float-max-tokens",
    ],
)
def test_caller_bugs_raise_value_error_and_send_nothing(
    client_factory, messages: list[Turn], max_tokens: Any
) -> None:
    recorder = reply_with(200, message_body())
    client = client_factory(recorder)
    with pytest.raises(ValueError) as raised:
        send(client, messages=messages, max_tokens=max_tokens)
    assert not isinstance(raised.value, AIUnavailable)
    assert "PROMPTTEXT" not in str(raised.value)
    assert recorder.requests == []
