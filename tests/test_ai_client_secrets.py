"""Error mapping, and that no key, prompt or server message escapes the wrapper."""

import inspect
import logging
import os
import subprocess
import sys
import textwrap
import traceback
from typing import Any

import anthropic
import httpx2
import pytest
from pydantic import SecretStr

from miles.ai.client import AIUnavailable, AnthropicClaudeClient, Turn, _classify
from test_ai_client import (
    KEY,
    Recorder,
    error_body,
    message_body,
    raise_transport,
    reply_with,
)

SERVER_MARKER = "SERVERSAYS-7f3a"
PROMPT_MARKER = "PROMPTSAYS-91c2"
PROMPT = f"Please remember {PROMPT_MARKER}."


def status(code: int, error_type: str = "api_error", **extra: Any) -> Recorder:
    return reply_with(code, error_body(error_type, f"detail {SERVER_MARKER}", **extra))


def raw_200(content: bytes) -> Recorder:
    return Recorder(
        lambda request: httpx2.Response(
            200, content=content, headers={"content-type": "application/json"}
        )
    )


def handler_raises(request: httpx2.Request) -> httpx2.Response:
    raise RuntimeError(f"unexpected {SERVER_MARKER}")


# (id, recorder factory, category, may_be_billed, error_class or None)
CASES = [
    (
        "400",
        lambda: status(400, "invalid_request_error"),
        "rejected",
        False,
        "BadRequestError",
    ),
    (
        "401",
        lambda: status(401, "authentication_error"),
        "auth",
        False,
        "AuthenticationError",
    ),
    ("402", lambda: status(402, "billing_error"), "rejected", False, None),
    (
        "403",
        lambda: status(403, "permission_error"),
        "auth",
        False,
        "PermissionDeniedError",
    ),
    ("404", lambda: status(404, "not_found_error"), "rejected", False, "NotFoundError"),
    ("408", lambda: status(408, "timeout_error"), "unreachable", True, None),
    ("409", lambda: status(409, "conflict_error"), "rejected", False, "ConflictError"),
    (
        "413",
        lambda: status(413, "request_too_large"),
        "rejected",
        False,
        "ContentTooLargeError",
    ),
    (
        "422",
        lambda: status(422, "invalid_request_error"),
        "rejected",
        False,
        "UnprocessableEntityError",
    ),
    (
        "429",
        lambda: status(429, "rate_limit_error"),
        "rate_limited",
        False,
        "RateLimitError",
    ),
    (
        "429-spend-limit",
        lambda: status(
            429,
            "rate_limit_error",
            details={"error_code": "enforced_spend_limit_reached"},
        ),
        "rate_limited",
        False,
        None,
    ),
    ("500", lambda: status(500), "unreachable", True, "InternalServerError"),
    ("503", lambda: status(503), "unreachable", True, None),
    ("504", lambda: status(504, "timeout_error"), "unreachable", True, None),
    ("529", lambda: status(529, "overloaded_error"), "unreachable", True, None),
    (
        "connect-error",
        lambda: raise_transport(httpx2.ConnectError),
        "unreachable",
        True,
        "APIConnectionError",
    ),
    (
        "read-timeout",
        lambda: raise_transport(httpx2.ReadTimeout),
        "unreachable",
        True,
        "APITimeoutError",
    ),
    (
        "200-not-json",
        lambda: raw_200(f"not json {SERVER_MARKER}".encode()),
        "unreachable",
        True,
        None,
    ),
    (
        "200-wrong-shape",
        lambda: reply_with(200, {**message_body(), "content": f"text {SERVER_MARKER}"}),
        "unreachable",
        True,
        None,
    ),
    ("handler-raises", lambda: Recorder(handler_raises), "unreachable", True, None),
]


@pytest.fixture
def failing_send(caplog: pytest.LogCaptureFixture):
    """Sends one prompt through a real client whose transport fails as asked."""
    opened: list[httpx2.Client] = []
    caplog.set_level(logging.DEBUG)

    def run(recorder: Recorder) -> AIUnavailable:
        http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(recorder))
        opened.append(http)
        client = AnthropicClaudeClient(SecretStr(KEY), http_client=http)
        try:
            client.send(
                model="claude-haiku-5-5",
                system=f"System {PROMPT_MARKER}",
                messages=[Turn("user", PROMPT)],
                max_tokens=64,
            )
        except AIUnavailable as error:
            return error
        raise AssertionError("send did not fail")

    yield run
    for http in opened:
        http.close()


@pytest.mark.parametrize(
    ("factory", "category", "billed", "error_class"),
    [case[1:] for case in CASES],
    ids=[case[0] for case in CASES],
)
def test_failure_is_mapped_and_reveals_nothing(
    failing_send,
    caplog: pytest.LogCaptureFixture,
    factory,
    category: str,
    billed: bool,
    error_class: str | None,
) -> None:
    error = failing_send(factory())

    assert type(error) is AIUnavailable
    assert error.category == category
    assert error.may_be_billed is billed
    if error_class is None:
        assert error.error_class.isidentifier()
    else:
        assert error.error_class == error_class

    assert error.__cause__ is None
    assert error.__context__ is None
    shown = "\n".join(
        [
            str(error),
            repr(error),
            repr(error.args),
            repr(vars(error)),
            "".join(traceback.format_exception(error)),
        ]
    )
    for secret in (KEY, PROMPT_MARKER, SERVER_MARKER):
        assert secret not in shown
        for record in caplog.records:
            assert secret not in record.getMessage()
            assert secret not in logging.Formatter().format(record)


def test_client_repr_and_str_hide_the_key() -> None:
    client = AnthropicClaudeClient(SecretStr(KEY))
    assert KEY not in repr(client)
    assert KEY not in str(client)


# Every exception class the SDK exports has a deliberate answer.
# name: (status code for a status error, or None; expected category)
EXPECTED = {
    "APIError": (None, "unreachable"),
    "APIResponseValidationError": (None, "unreachable"),
    "APIWebhookValidationError": (None, "unreachable"),
    "APIConnectionError": (None, "unreachable"),
    "APITimeoutError": (None, "unreachable"),
    "APIStatusError": (400, "rejected"),
    "AuthenticationError": (401, "auth"),
    "PermissionDeniedError": (403, "auth"),
    "LinkedBillingRequiredError": (403, "auth"),
    "SandboxEgressRestrictedError": (403, "auth"),
    "RateLimitError": (429, "rate_limited"),
    "ContractSpendLimitReachedError": (429, "rate_limited"),
    "EnforcedSpendLimitReachedError": (429, "rate_limited"),
    "RampLimitExceededError": (429, "rate_limited"),
    "RequestTimeoutError": (408, "unreachable"),
    "InternalServerError": (500, "unreachable"),
    "HTTPNotImplementedError": (501, "unreachable"),
    "ServiceUnavailableError": (503, "unreachable"),
    "CMEKContextUnavailableError": (503, "unreachable"),
    "CMEKKeyUnreachableError": (503, "unreachable"),
    "StorageNotReadyError": (503, "unreachable"),
    "GatewayTimeoutError": (504, "unreachable"),
    "DeadlineExceededError": (504, "unreachable"),
    "OverloadedError": (529, "unreachable"),
    "BadRequestError": (400, "rejected"),
    "CMEKKeyDisabledError": (400, "rejected"),
    "CMEKKeyNetworkBlockedError": (400, "rejected"),
    "ClaudeCodeKeyCreatorNotMemberError": (400, "rejected"),
    "ClaudeCodeVersionTooOldError": (400, "rejected"),
    "InferenceGeoRequiredError": (400, "rejected"),
    "OrganizationOnHoldError": (400, "rejected"),
    "OrganizationTypeNotSupportedError": (400, "rejected"),
    "OrganizationURLFetchDisabledError": (400, "rejected"),
    "ParentOrganizationRequiredError": (400, "rejected"),
    "RequestBodyEncodingInvalidError": (400, "rejected"),
    "RequestBodyEncodingUnsupportedError": (400, "rejected"),
    "RequestJSONValuesLimitExceededError": (400, "rejected"),
    "UnsupportedCharsetError": (400, "rejected"),
    "WorkspaceHumanReviewDisabledError": (400, "rejected"),
    "PaymentRequiredError": (402, "rejected"),
    "LinkedOrganizationBillingUnavailableError": (402, "rejected"),
    "LinkedOrganizationSpendLimitReachedError": (402, "rejected"),
    "NotFoundError": (404, "rejected"),
    "ConflictError": (409, "rejected"),
    "SkillNameTakenError": (409, "rejected"),
    "PreconditionFailedError": (412, "rejected"),
    "ContentTooLargeError": (413, "rejected"),
    "RequestTooLargeError": (413, "rejected"),
    "RequestBodyTooLargeAfterDecodingError": (413, "rejected"),
    "UnprocessableEntityError": (422, "rejected"),
    "RequestHeaderFieldsTooLargeError": (431, "rejected"),
    "ClientClosedRequestError": (499, "rejected"),
}
NOT_BILLED = {"auth", "rate_limited", "rejected"}


def exported_api_errors() -> dict[str, type[anthropic.APIError]]:
    return {
        name: value
        for name in dir(anthropic)
        if inspect.isclass(value := getattr(anthropic, name))
        and issubclass(value, anthropic.APIError)
    }


def test_every_exported_sdk_error_class_has_a_deliberate_answer() -> None:
    exported = exported_api_errors()
    assert set(exported) == set(EXPECTED), (
        "the SDK's exception classes changed; decide each new one's category"
    )
    for name, cls in exported.items():
        code, category = EXPECTED[name]
        error = cls.__new__(
            cls
        )  # built by hand: _classify needs only the type and status
        if issubclass(cls, anthropic.APIStatusError):
            assert code is not None
            error.status_code = code
        failure = _classify(error)
        assert (name, failure.category) == (name, category)
        assert failure.may_be_billed is (category not in NOT_BILLED)
        assert failure.error_class == cls.__name__  # some names are aliases


@pytest.mark.parametrize("level", ["debug", "info"])
def test_sdk_logging_stays_off_with_anthropic_log(level: str) -> None:
    code = textwrap.dedent(
        f"""
        import logging, sys
        logging.basicConfig(level=logging.DEBUG, stream=sys.stderr)
        import anthropic, httpx2
        from pydantic import SecretStr
        from miles.ai.client import AIUnavailable, AnthropicClaudeClient, Turn
        from test_ai_client import error_body, message_body

        bodies = [
            (200, message_body()),
            (401, error_body("authentication_error", "bad")),
        ]

        def handler(request):
            code, body = bodies.pop(0)
            return httpx2.Response(code, json=body)

        http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler))
        client = AnthropicClaudeClient(SecretStr({KEY!r}), http_client=http)
        prompt = [Turn("user", {PROMPT!r})]
        def send():
            client.send(model="m", system="", messages=prompt, max_tokens=8)

        send()
        logging.getLogger().debug("CANARY root logging works")
        try:
            send()
        except AIUnavailable:
            pass
        else:
            sys.exit(3)
        http.close()
        """
    )
    environment = {**os.environ, "ANTHROPIC_LOG": level}
    tests_dir = os.path.dirname(__file__)
    environment["PYTHONPATH"] = os.pathsep.join(
        filter(None, [tests_dir, environment.get("PYTHONPATH")])
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env=environment,
        cwd=tests_dir,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "CANARY" in output
    assert KEY not in output
    assert PROMPT_MARKER not in output
