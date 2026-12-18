"""The test fake behaves as the ``ClaudeClient`` protocol says."""

import pytest
from pydantic import SecretStr

from fake_claude import DEFAULT_REPLY, FakeClaudeClient, SentRequest, make_reply
from miles.ai.client import AIUnavailable, AnthropicClaudeClient, ClaudeClient, Turn

HELLO = (Turn("user", "hello"),)


def test_fake_and_real_client_satisfy_the_protocol() -> None:
    assert isinstance(FakeClaudeClient(), ClaudeClient)
    real = AnthropicClaudeClient(SecretStr("sk-ant-invented-miles-000"))
    assert isinstance(real, ClaudeClient)


def test_records_requests_in_order() -> None:
    fake = FakeClaudeClient()
    second = (Turn("user", "a"), Turn("assistant", "b"), Turn("user", "c"))
    fake.send(model="m1", system="s1", messages=list(HELLO), max_tokens=10)
    fake.send(model="m2", system="", messages=second, max_tokens=20)
    assert fake.requests == [
        SentRequest("m1", "s1", HELLO, 10),
        SentRequest("m2", "", second, 20),
    ]


def test_returns_and_raises_queued_items_in_order() -> None:
    first = make_reply("first")
    failure = AIUnavailable("rate_limited", "RateLimitError", may_be_billed=False)
    third = make_reply("third", stop_reason="max_tokens")
    fake = FakeClaudeClient([first])
    fake.queue(failure, third)

    assert fake.send(model="m", system="", messages=HELLO, max_tokens=5) is first
    with pytest.raises(AIUnavailable) as raised:
        fake.send(model="m", system="", messages=HELLO, max_tokens=5)
    assert raised.value is failure
    assert fake.send(model="m", system="", messages=HELLO, max_tokens=5) is third
    assert len(fake.requests) == 3


def test_returns_the_default_when_nothing_is_queued() -> None:
    reply = FakeClaudeClient().send(model="m", system="", messages=HELLO, max_tokens=5)
    assert reply == DEFAULT_REPLY
    assert reply.text == "ok"
    assert reply.stop_reason == "end_turn"
    assert reply.usage.input_tokens > 0 and reply.usage.output_tokens > 0


@pytest.mark.parametrize(
    ("messages", "max_tokens"),
    [
        ((), 5),
        ((Turn("assistant", "x"), Turn("user", "y")), 5),
        ((Turn("user", "x"), Turn("assistant", "y")), 5),
        ((Turn("system", "x"),), 5),  # type: ignore[arg-type]
        (HELLO, 0),
        (HELLO, True),
    ],
)
def test_applies_the_real_clients_argument_checks(
    messages: tuple[Turn, ...], max_tokens: int
) -> None:
    fake = FakeClaudeClient()
    with pytest.raises(ValueError):
        fake.send(model="m", system="", messages=messages, max_tokens=max_tokens)
    assert fake.requests == []
