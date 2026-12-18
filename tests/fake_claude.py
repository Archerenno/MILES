"""A stand-in for ``miles.ai.client.AnthropicClaudeClient``, for tests only.

It satisfies the ``ClaudeClient`` protocol, records every request, and returns
queued replies or raises queued failures in order. It applies the real client's
argument checks, so a test can't pass with a message list the real client would
refuse. It never imports ``anthropic`` or ``httpx2``.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from miles.ai.client import AIUnavailable, Reply, Turn, Usage, check_request


def make_reply(
    text: str = "ok",
    *,
    stop_reason: str = "end_turn",
    input_tokens: int = 10,
    cache_write_5m_tokens: int = 0,
    cache_write_1h_tokens: int = 0,
    cache_read_tokens: int = 0,
    output_tokens: int = 5,
) -> Reply:
    return Reply(
        text=text,
        stop_reason=stop_reason,
        usage=Usage(
            input_tokens=input_tokens,
            cache_write_5m_tokens=cache_write_5m_tokens,
            cache_write_1h_tokens=cache_write_1h_tokens,
            cache_read_tokens=cache_read_tokens,
            output_tokens=output_tokens,
        ),
    )


DEFAULT_REPLY = make_reply()


@dataclass(frozen=True)
class SentRequest:
    model: str
    system: str
    messages: tuple[Turn, ...]
    max_tokens: int


class FakeClaudeClient:
    def __init__(self, replies: Iterable[Reply | AIUnavailable] = ()) -> None:
        self.requests: list[SentRequest] = []
        self._queue: list[Reply | AIUnavailable] = list(replies)

    def queue(self, *items: Reply | AIUnavailable) -> None:
        self._queue.extend(items)

    def send(
        self, *, model: str, system: str, messages: Sequence[Turn], max_tokens: int
    ) -> Reply:
        check_request(messages, max_tokens)
        self.requests.append(SentRequest(model, system, tuple(messages), max_tokens))
        if not self._queue:
            return DEFAULT_REPLY
        item = self._queue.pop(0)
        if isinstance(item, AIUnavailable):
            raise item
        return item
