"""The only code in MILES that talks to Claude, and the only importer of ``anthropic``.

Callers see plain data: ``Turn`` in, ``Reply`` out, and one typed failure,
``AIUnavailable``. No SDK object crosses this module's boundary in either
direction.

Safety rules, each pinned by tests:

- The SDK client is built from an explicit key and Claude's fixed address, so
  no ``ANTHROPIC_*`` variable, stored sign-in or federation set-up changes the
  outgoing request. The key goes in ``x-api-key``; ``Authorization`` and
  ``anthropic-beta`` are always removed.
- One request per ``send``: no retries, and a 60-second timeout, or 240 seconds
  for a long reply.
- A failure never carries the SDK's error, the server's message or the key:
  ``AIUnavailable`` holds only a category, the error's class name and whether
  the call may have been billed, and is raised outside the ``except`` block so
  the original error isn't left on ``__context__``.
- The SDK's own logging (switched on by ``ANTHROPIC_LOG``) and that of its
  transport, ``httpcore2``, are held at ``WARNING``. This module logs nothing.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

import anthropic
from pydantic import SecretStr

CLAUDE_API_URL = "https://api.anthropic.com"
REQUEST_TIMEOUT_SECONDS = 60.0

LONG_REPLY_TOKENS = 2_000
"""A request allowed more output than this gets the longer timeout."""

LONG_REPLY_TIMEOUT_SECONDS = 240.0
THINKING_EFFORT = "low"

Role = Literal["user", "assistant"]
Category = Literal["auth", "rate_limited", "unreachable", "rejected"]

_ROLES = ("user", "assistant")
# The first two are those the SDK turns up when ANTHROPIC_LOG is set
# (anthropic/_utils/_logs.py). httpcore2, below httpx2, logs requests at DEBUG.
_SDK_LOGGERS = ("anthropic", "httpx2", "httpcore2")


def _silence_sdk_logging() -> None:
    for name in _SDK_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


_silence_sdk_logging()


@dataclass(frozen=True)
class Turn:
    role: Role
    text: str


@dataclass(frozen=True)
class Usage:
    """Token counts, named as ``miles.ai.pricing.cost`` takes them."""

    input_tokens: int
    cache_write_5m_tokens: int
    cache_write_1h_tokens: int
    cache_read_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class Reply:
    text: str
    stop_reason: str
    usage: Usage


class AIUnavailable(Exception):
    """Claude couldn't answer. Carries no message from the SDK or the server."""

    def __init__(
        self, category: Category, error_class: str, may_be_billed: bool
    ) -> None:
        super().__init__(category, error_class, may_be_billed)
        self.category: Category = category
        self.error_class = error_class
        self.may_be_billed = may_be_billed

    def __str__(self) -> str:
        return f"Claude is unavailable ({self.category}: {self.error_class})"


class InvalidApiKey(ValueError):
    """The Claude API key can't be used. The message never contains the key."""

    def __init__(self) -> None:
        super().__init__(
            "the Claude API key is empty or contains spaces, control characters "
            "or non-ASCII characters"
        )


@runtime_checkable
class ClaudeClient(Protocol):
    def send(
        self, *, model: str, system: str, messages: Sequence[Turn], max_tokens: int
    ) -> Reply: ...


def check_request(messages: Sequence[Turn], max_tokens: int) -> None:
    """Refuse a request that is a bug in MILES. Shared with the test fake.

    The messages must start with a user turn and end with one (no prefilled
    assistant turn), and every role must be ``user`` or ``assistant``. No
    message here quotes prompt text.
    """
    if type(max_tokens) is not int or max_tokens <= 0:
        raise ValueError("max_tokens must be a positive int")
    if not messages:
        raise ValueError("messages must not be empty")
    for index, turn in enumerate(messages):
        if turn.role not in _ROLES:
            raise ValueError(f"message {index} has a role other than user or assistant")
    if messages[0].role != "user":
        raise ValueError("the first message must be a user turn")
    if messages[-1].role != "user":
        raise ValueError("the last message must be a user turn")


def _clean_key(api_key: SecretStr) -> str:
    key = api_key.get_secret_value().strip()
    # Printable ASCII with no space: anything else is unusable in a header and
    # could surface in an HTTP library error that quotes the value.
    if not key or not all("\x21" <= char <= "\x7e" for char in key):
        raise InvalidApiKey
    return key


def _count(value: object) -> int:
    if value is None:
        return 0
    if type(value) is not int or value < 0:
        raise TypeError("a usage count is not a non-negative int")
    return value


def _to_usage(usage: object) -> Usage:
    breakdown = getattr(usage, "cache_creation", None)
    write_5m = _count(getattr(breakdown, "ephemeral_5m_input_tokens", None))
    write_1h = _count(getattr(breakdown, "ephemeral_1h_input_tokens", None))
    write_total = _count(getattr(usage, "cache_creation_input_tokens", None))
    # Cache writes the breakdown doesn't account for are counted at the dearer
    # 1-hour rate, so spend is never undercounted.
    write_1h += max(0, write_total - write_5m - write_1h)
    return Usage(
        input_tokens=_count(usage.input_tokens),  # type: ignore[attr-defined]
        cache_write_5m_tokens=write_5m,
        cache_write_1h_tokens=write_1h,
        cache_read_tokens=_count(getattr(usage, "cache_read_input_tokens", None)),
        output_tokens=_count(usage.output_tokens),  # type: ignore[attr-defined]
    )


def _to_reply(message: object) -> Reply:
    text = "".join(
        block.text
        for block in message.content  # type: ignore[attr-defined]
        if block.type == "text"
    )
    stop_reason = message.stop_reason  # type: ignore[attr-defined]
    if not isinstance(text, str) or not isinstance(stop_reason, str):
        raise TypeError("the reply has no text or stop reason")
    return Reply(
        text=text,
        stop_reason=stop_reason,
        usage=_to_usage(message.usage),  # type: ignore[attr-defined]
    )


def _classify(error: BaseException) -> AIUnavailable:
    """Most specific first; anything unrecognised gets the cautious answer."""
    error_class = type(error).__name__
    if isinstance(
        error, anthropic.AuthenticationError | anthropic.PermissionDeniedError
    ):
        return AIUnavailable("auth", error_class, may_be_billed=False)
    if isinstance(error, anthropic.RateLimitError):
        return AIUnavailable("rate_limited", error_class, may_be_billed=False)
    if isinstance(error, anthropic.APIConnectionError):
        return AIUnavailable("unreachable", error_class, may_be_billed=True)
    if isinstance(error, anthropic.APIStatusError):
        status = error.status_code
        if status == 408 or status >= 500:
            return AIUnavailable("unreachable", error_class, may_be_billed=True)
        return AIUnavailable("rejected", error_class, may_be_billed=False)
    return AIUnavailable("unreachable", error_class, may_be_billed=True)


class AnthropicClaudeClient:
    """The real client. Built from an explicit key; nothing else is consulted."""

    def __init__(
        self, api_key: SecretStr, *, http_client: object | None = None
    ) -> None:
        key = _clean_key(api_key)
        _silence_sdk_logging()
        options: dict[str, object] = {}
        if http_client is not None:
            options["http_client"] = http_client
        self._sdk = anthropic.Anthropic(
            api_key=key,
            base_url=CLAUDE_API_URL,
            max_retries=0,
            timeout=REQUEST_TIMEOUT_SECONDS,
            # Later layers than the SDK's own and ANTHROPIC_CUSTOM_HEADERS: the
            # key goes in x-api-key, and no bearer or beta header is sent.
            default_headers={
                "X-Api-Key": key,
                "Authorization": anthropic.omit,  # type: ignore[dict-item]
                "anthropic-beta": anthropic.omit,  # type: ignore[dict-item]
            },
            # Overrides the ANTHROPIC_OPEN_TELEMETRY_* variables: no spans, no
            # trace header.
            open_telemetry={"traces": False, "propagation": False},
            **options,  # type: ignore[arg-type]
        )

    def __repr__(self) -> str:
        return "AnthropicClaudeClient()"

    def send(
        self, *, model: str, system: str, messages: Sequence[Turn], max_tokens: int
    ) -> Reply:
        check_request(messages, max_tokens)
        request: dict[str, object] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [
                {"role": turn.role, "content": turn.text} for turn in messages
            ],
            "output_config": {"effort": THINKING_EFFORT},
        }
        if system:
            request["system"] = system
        if max_tokens > LONG_REPLY_TOKENS:
            request["timeout"] = LONG_REPLY_TIMEOUT_SECONDS
        failure: AIUnavailable | None = None
        try:
            reply = _to_reply(self._sdk.messages.create(**request))  # type: ignore[call-overload]
        except Exception as error:
            failure = _classify(error)
        # Raised here, not inside the except block, so the SDK's error (which
        # holds the request headers) isn't kept on __context__.
        if failure is not None:
            raise failure
        return reply
