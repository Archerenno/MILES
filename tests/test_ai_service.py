"""Tests for ``miles.ai.service``, with a fake Claude client and made-up text only."""

import logging
import math
import sqlite3
import threading
import traceback
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from pydantic import SecretStr
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, select

from conftest import table_names
from fake_claude import FakeClaudeClient, make_reply
from miles.ai import pricing, service
from miles.ai.budget import DEGRADED_LIMITS, NORMAL_LIMITS
from miles.ai.client import AIUnavailable, Reply, Turn
from miles.ai.pricing import UnknownModel
from miles.ai.service import (
    MODELS,
    AIRequest,
    AIService,
    BudgetRefused,
    ClientBuildFailed,
    NoApiKey,
    build_ai_service,
    sweep_started_calls,
)
from miles.config import Settings
from miles.db.ai_call import TOKEN_COLUMNS, AICall
from miles.db.migrate import migrate_to_head

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-5"
NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
CAP_MICROS = 30_000_000
WAIT = 10.0
MARKERS = ("ZQsystemZQ", "ZQearlierZQ", "ZQmessageZQ", "ZQreplyZQ")
SYSTEM, EARLIER, MESSAGE, REPLY = MARKERS
TIMEOUT = AIUnavailable("unreachable", "APITimeoutError", may_be_billed=True)


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("miles.db.base.utc_now", lambda: NOW)


@pytest.fixture(autouse=True)
def _lock_is_free_afterwards() -> Iterator[None]:
    yield
    assert not service._AI_LOCK.locked()


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    migrate_to_head(settings)
    return engine


def _request(**overrides: Any) -> AIRequest:
    values: dict[str, Any] = {
        "request_type": "test_caller",
        "origin": "owner",
        "essential": True,
        "quality": "standard",
        "system": SYSTEM,
        "messages": (
            Turn("user", EARLIER),
            Turn("assistant", "noted"),
            Turn("user", MESSAGE),
        ),
        "max_output_tokens": 500,
    }
    return AIRequest(**(values | overrides))


SENT_CHARS = len(SYSTEM + EARLIER + "noted" + MESSAGE)


def _service(
    db: Engine, client: Any = None, *, hard_stop: bool = False, **settings: Any
) -> AIService:
    return AIService(Settings(ai_hard_stop=hard_stop, **settings), db, client, zone=UTC)


def _rows(db: Engine) -> list[AICall]:
    with Session(db) as session:
        return list(session.exec(select(AICall).order_by(AICall.id)))


def _spend(db: Engine, micros: int, outcome: str = "ok") -> None:
    with Session(db) as session:
        session.add(
            AICall(
                request_type="earlier",
                origin="owner",
                essential=True,
                model="synthetic-model",
                outcome=outcome,
                cost_usd_micros=0,
                cost_nzd_micros=micros,
                cost_is_estimate=outcome == "started",
                nzd_per_usd=Decimal("1.90"),
            )
        )
        session.commit()


def _worst_case(
    model: str = HAIKU, max_tokens: int = 500, chars: int = SENT_CHARS
) -> pricing.Cost:
    return pricing.worst_case_cost(
        model,
        sent_chars=chars,
        max_output_tokens=max_tokens,
        nzd_per_usd=Decimal("1.90"),
    )


def _row_cost(row: AICall) -> pricing.Cost:
    return pricing.Cost(row.cost_usd_micros, row.cost_nzd_micros)


class HookClient(FakeClaudeClient):
    """Runs ``hook`` while the call is in progress, then answers as the fake does."""

    def __init__(self, hook: Callable[[], object]) -> None:
        super().__init__()
        self.hook = hook

    def send(
        self, *, model: str, system: str, messages: Sequence[Turn], max_tokens: int
    ) -> Reply:
        reply = super().send(
            model=model, system=system, messages=messages, max_tokens=max_tokens
        )
        self.hook()
        return reply


def _raiser(error: BaseException) -> Callable[[], object]:
    def hook() -> None:
        raise error

    return hook


@contextmanager
def _statements(db: Engine) -> Iterator[list[str]]:
    seen: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
        seen.append(statement)

    event.listen(db, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(db, "before_cursor_execute", record)


# A reply


def test_a_call_is_sent_logged_and_returned(db: Engine) -> None:
    client = FakeClaudeClient(
        [
            make_reply(
                REPLY,
                input_tokens=1_000,
                cache_write_5m_tokens=40,
                cache_write_1h_tokens=30,
                cache_read_tokens=20,
                output_tokens=200,
            )
        ]
    )
    result = _service(db, client).call(_request())

    [sent] = client.requests
    assert (sent.model, sent.system, sent.max_tokens) == (HAIKU, SYSTEM, 500)
    assert sent.messages == _request().messages
    [row] = _rows(db)
    assert (result.text, result.outcome, result.model) == (REPLY, "ok", HAIKU)
    assert (result.downgraded, result.call_id) == (False, row.id)
    assert (row.request_type, row.origin, row.essential) == (
        "test_caller",
        "owner",
        True,
    )
    assert (row.model, row.outcome, row.error_type) == (HAIKU, "ok", None)
    assert [getattr(row, name) for name in TOKEN_COLUMNS] == [1_000, 40, 30, 20, 200]
    # 1000*0.10 + 40*0.125 + 30*0.20 + 20*0.01 + 200*0.50 = 211.2; x1.90 = 401.28
    assert _row_cost(row) == pricing.Cost(212, 402)
    assert row.cost_is_estimate is False
    assert row.nzd_per_usd == Decimal("1.90")


@pytest.mark.parametrize(
    ("stop_reason", "outcome"),
    [
        ("end_turn", "ok"),
        ("stop_sequence", "ok"),
        ("max_tokens", "truncated"),
        ("refusal", "refused"),
    ],
)
def test_stop_reasons(db: Engine, stop_reason: str, outcome: str) -> None:
    client = FakeClaudeClient([make_reply("", stop_reason=stop_reason)])
    result = _service(db, client).call(_request())
    [row] = _rows(db)
    assert (result.text, result.outcome, row.outcome) == ("", outcome, outcome)
    assert (row.input_tokens, row.output_tokens) == (10, 5)
    # 10*0.10 + 5*0.50 = 3.5; x1.90 = 6.65
    assert _row_cost(row) == pricing.Cost(4, 7)
    assert row.cost_is_estimate is False


def test_the_two_models_are_priced() -> None:
    assert dict(MODELS) == {"standard": HAIKU, "high": SONNET}
    assert set(MODELS.values()) <= set(pricing.PRICES)


# Privacy


def test_no_text_reaches_the_database_the_log_or_a_repr(
    settings: Settings, db: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    client = FakeClaudeClient([make_reply(REPLY), TIMEOUT])
    ai = _service(db, client)
    result = ai.call(_request())
    with pytest.raises(AIUnavailable) as raised:
        ai.call(_request())
    broken = _service(db, HookClient(_raiser(RuntimeError(MESSAGE))))
    with pytest.raises(AIUnavailable) as unexpected:
        broken.call(_request())

    shown = [repr(_request()), repr(result), caplog.text]
    for error in (raised.value, unexpected.value):
        shown += [str(error), repr(error)]
    tables = table_names(db)
    assert "ai_call" in tables
    with db.connect() as connection:
        for table in tables:
            rows = connection.execute(text(f'SELECT * FROM "{table}"'))
            shown += [str(tuple(row)) for row in rows]
    db.dispose()
    raw = settings.db_path.read_bytes()
    for marker in MARKERS:
        assert not [value for value in shown if marker in value]
        assert marker.encode() not in raw
    assert b"test_caller" in raw


# Failures


def test_a_timeout_keeps_the_worst_case(db: Engine) -> None:
    with pytest.raises(AIUnavailable) as raised:
        _service(db, FakeClaudeClient([TIMEOUT])).call(_request())
    assert raised.value.category == "unreachable"
    [row] = _rows(db)
    assert (row.outcome, row.error_type) == ("error", "APITimeoutError")
    assert _row_cost(row) == _worst_case()
    assert row.cost_is_estimate is True
    assert row.input_tokens is None


@pytest.mark.parametrize("category", ["auth", "rate_limited", "rejected"])
def test_a_failure_that_was_not_billed_costs_nothing(db: Engine, category: Any) -> None:
    failure = AIUnavailable(category, "SyntheticError", may_be_billed=False)
    with pytest.raises(AIUnavailable) as raised:
        _service(db, FakeClaudeClient([failure])).call(_request())
    assert raised.value.category == category
    [row] = _rows(db)
    assert (row.outcome, row.error_type) == ("error", "SyntheticError")
    assert _row_cost(row) == pricing.Cost(0, 0)
    assert row.cost_is_estimate is False


def _assert_unexpected(db: Engine, error: AIUnavailable, name: str) -> None:
    assert (error.category, error.error_class) == ("unreachable", name)
    assert error.may_be_billed is True
    assert error.__cause__ is None
    assert error.__context__ is None
    [row] = _rows(db)
    assert (row.outcome, row.error_type) == ("error", name)
    assert _row_cost(row) == _worst_case()
    assert row.cost_is_estimate is True


def test_an_unexpected_client_error_is_typed_and_costed(db: Engine) -> None:
    client = HookClient(_raiser(RuntimeError("synthetic")))
    with pytest.raises(AIUnavailable) as raised:
        _service(db, client).call(_request())
    _assert_unexpected(db, raised.value, "RuntimeError")


def test_a_reply_that_cannot_be_costed_keeps_the_worst_case(db: Engine) -> None:
    client = FakeClaudeClient([make_reply(input_tokens=-1)])
    with pytest.raises(AIUnavailable) as raised:
        _service(db, client).call(_request())
    _assert_unexpected(db, raised.value, "ValueError")


def test_an_interrupt_frees_the_lock_and_leaves_the_row_started(db: Engine) -> None:
    client = HookClient(_raiser(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        _service(db, client).call(_request())
    assert not service._AI_LOCK.locked()
    [row] = _rows(db)
    assert (row.outcome, row.cost_is_estimate) == ("started", True)
    assert _row_cost(row) == _worst_case()


def test_no_client_means_no_key_and_no_sql(db: Engine) -> None:
    with _statements(db) as statements, pytest.raises(NoApiKey):
        _service(db).call(_request())
    assert statements == []
    assert _rows(db) == []


def test_an_unpriced_model_is_not_sent(
    db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "MODELS", {"standard": "synthetic-model"})
    client = FakeClaudeClient()
    with pytest.raises(UnknownModel):
        _service(db, client).call(_request())
    assert client.requests == []
    assert _rows(db) == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"messages": ()},
        {"messages": (Turn("user", "a"), Turn("assistant", "b"))},
        {"request_type": ""},
        {"request_type": "Chat"},
        {"request_type": "chat\n"},
        {"origin": "robot"},
        {"quality": "best"},
        {"origin": "owner", "essential": False},
        {"max_output_tokens": 0},
        {"max_output_tokens": 1.5},
        {"max_output_tokens": True},
    ],
)
def test_a_bad_request_is_not_sent(db: Engine, overrides: dict[str, Any]) -> None:
    client = FakeClaudeClient()
    with _statements(db) as statements, pytest.raises(ValueError):
        _service(db, client).call(_request(**overrides))
    assert statements == []
    assert client.requests == []
    assert _rows(db) == []


# Budget


def test_high_quality_is_sonnet_under_the_cap(db: Engine) -> None:
    client = FakeClaudeClient()
    result = _service(db, client).call(_request(quality="high"))
    assert (client.requests[0].model, result.model) == (SONNET, SONNET)
    assert result.downgraded is False
    assert _rows(db)[0].model == SONNET


def test_past_the_cap_the_owner_still_gets_an_answer_from_haiku(db: Engine) -> None:
    _spend(db, CAP_MICROS + 1)
    client = FakeClaudeClient()
    # Default settings, so this also pins that there is no hard stop by default.
    result = AIService(Settings(), db, client, zone=UTC).call(_request(quality="high"))
    assert (client.requests[0].model, result.model) == (HAIKU, HAIKU)
    assert result.downgraded is True
    assert _rows(db)[-1].model == HAIKU


@pytest.mark.parametrize(
    ("hard_stop", "origin", "essential", "reason"),
    [
        (False, "scheduled", False, "paused"),
        (True, "scheduled", False, "hard_stop"),
        (True, "scheduled", True, "hard_stop"),
        (True, "owner", True, "hard_stop"),
    ],
)
def test_the_budget_refuses(
    db: Engine, hard_stop: bool, origin: str, essential: bool, reason: str
) -> None:
    _spend(db, CAP_MICROS)
    client = FakeClaudeClient()
    with pytest.raises(BudgetRefused) as raised:
        _service(db, client, hard_stop=hard_stop).call(
            _request(origin=origin, essential=essential)
        )
    assert raised.value.reason == reason
    assert client.requests == []
    assert len(_rows(db)) == 1


@pytest.mark.parametrize(
    ("spent", "limit"),
    [
        (0, NORMAL_LIMITS.max_output_tokens),
        (CAP_MICROS, DEGRADED_LIMITS.max_output_tokens),
    ],
)
def test_output_never_passes_the_states_limit(
    db: Engine, spent: int, limit: int
) -> None:
    _spend(db, spent)
    client = FakeClaudeClient([TIMEOUT, TIMEOUT])
    ai = _service(db, client)
    for asked in (limit + 1, limit - 1):
        with pytest.raises(AIUnavailable):
            ai.call(_request(max_output_tokens=asked))
    assert [sent.max_tokens for sent in client.requests] == [limit, limit - 1]
    assert _row_cost(_rows(db)[1]) == _worst_case(max_tokens=limit)


# Database failures


def test_a_failed_budget_read_sends_nothing(
    db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    error = OperationalError("synthetic", None, Exception("synthetic"))

    def fail(*args: object, **kwargs: object) -> None:
        raise error

    client = FakeClaudeClient()
    ai = _service(db, client)
    with monkeypatch.context() as patch:
        patch.setattr(service, "budget_status", fail)
        with pytest.raises(OperationalError) as raised:
            ai.call(_request())
    assert raised.value is error
    assert client.requests == []
    assert _rows(db) == []
    assert ai.call(_request()).outcome == "ok"


@contextmanager
def _trigger(db: Engine, when: str) -> Iterator[None]:
    with db.begin() as connection:
        connection.execute(
            text(
                f"CREATE TRIGGER block BEFORE {when} ON ai_call "
                "BEGIN SELECT RAISE(ABORT, 'synthetic'); END"
            )
        )
    yield
    with db.begin() as connection:
        connection.execute(text("DROP TRIGGER block"))


def test_a_failed_insert_sends_nothing(db: Engine) -> None:
    client = FakeClaudeClient()
    ai = _service(db, client)
    with _trigger(db, "INSERT"), pytest.raises(Exception, match="synthetic"):
        ai.call(_request())
    assert client.requests == []
    assert _rows(db) == []
    assert ai.call(_request()).outcome == "ok"


def test_a_failed_final_update_still_counts_the_worst_case(db: Engine) -> None:
    client = FakeClaudeClient()
    ai = _service(db, client)
    with _trigger(db, "UPDATE"), pytest.raises(Exception, match="synthetic"):
        ai.call(_request())
    assert len(client.requests) == 1
    [row] = _rows(db)
    assert (row.outcome, row.cost_is_estimate) == ("started", True)
    assert _row_cost(row) == _worst_case()
    assert ai.call(_request()).outcome == "ok"


# What is stored


def test_every_cost_is_stored_as_an_integer(
    db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    rejected = AIUnavailable("rejected", "SyntheticError", may_be_billed=False)
    client = FakeClaudeClient([make_reply(), TIMEOUT, rejected])
    ai = _service(db, client)
    fraction = pricing.Cost(Decimal("1.25"), 2.5)  # type: ignore[arg-type]
    monkeypatch.setattr(pricing, "cost", lambda *args, **kwargs: fraction)
    monkeypatch.setattr(pricing, "worst_case_cost", lambda *args, **kwargs: fraction)
    ai.call(_request())
    for _ in range(2):
        with pytest.raises(AIUnavailable):
            ai.call(_request())
    with db.connect() as connection:
        stored = connection.execute(
            text(
                "SELECT cost_usd_micros, cost_nzd_micros, typeof(cost_usd_micros), "
                "typeof(cost_nzd_micros) FROM ai_call ORDER BY id"
            )
        ).all()
    integers = ("integer", "integer")
    assert [tuple(row) for row in stored] == [
        (2, 3, *integers),
        (2, 3, *integers),
        (0, 0, *integers),
    ]


def test_whole_numbers_are_kept_exactly() -> None:
    large = 2**60 + 1
    assert service._whole(large) == large
    assert service._whole(math.nextafter(2.0, 3.0)) == 3


def test_the_rate_is_only_ever_inserted(db: Engine) -> None:
    client = FakeClaudeClient([make_reply(), TIMEOUT])
    ai = _service(db, client)
    with _statements(db) as statements:
        ai.call(_request())
        with pytest.raises(AIUnavailable):
            ai.call(_request())
        sweep_started_calls(db)
    naming = [sql for sql in statements if "nzd_per_usd" in sql]
    assert len(naming) == 2
    assert all(sql.startswith("INSERT") for sql in naming)


# One at a time, with no transaction open


def test_nothing_is_open_while_claude_answers(settings: Settings, db: Engine) -> None:
    seen: list[Any] = []

    def look() -> None:
        seen.append(db.pool.checkedout())  # type: ignore[attr-defined]
        other = sqlite3.connect(settings.db_path, timeout=0, isolation_level=None)
        try:
            seen.extend(
                other.execute(
                    "SELECT outcome, cost_nzd_micros, cost_is_estimate FROM ai_call"
                )
            )
            other.execute("BEGIN IMMEDIATE")
            other.execute("UPDATE ai_call SET error_type = error_type")
            other.execute("COMMIT")
        finally:
            other.close()
        seen.append("written")

    _service(db, HookClient(look)).call(_request())
    assert seen == [0, ("started", _worst_case().nzd_micros, 1), "written"]


def _concurrently(
    db: Engine, monkeypatch: pytest.MonkeyPatch, **settings: Any
) -> tuple[list[Any], list[str]]:
    """Start a second service's call while the first one's is with the client."""
    log: list[str] = []
    results: list[Any] = []
    sending, release = threading.Event(), threading.Event()
    waiting = threading.Event()
    read, finish = service.budget_status, AIService._finish

    def logged_read(*args: Any, **kwargs: Any) -> Any:
        log.append("read")
        return read(*args, **kwargs)

    def logged_finish(self: AIService, *args: Any) -> None:
        finish(self, *args)
        log.append("finished")

    def check(request: AIRequest) -> None:
        if sending.is_set():
            waiting.set()

    def hold() -> None:
        log.append("sent")
        sending.set()
        assert release.wait(WAIT)

    monkeypatch.setattr(service, "budget_status", logged_read)
    monkeypatch.setattr(AIService, "_finish", logged_finish)
    # The last step before the lock, so the second call is known to be there.
    monkeypatch.setattr(service, "_check", check)

    def run() -> None:
        try:
            results.append(_service(db, HookClient(hold), **settings).call(_request()))
        except Exception as error:
            results.append(error)

    threads = [threading.Thread(target=run, daemon=True) for _ in range(2)]
    threads[0].start()
    assert sending.wait(WAIT)
    threads[1].start()
    assert waiting.wait(WAIT)
    # A second call that ignored the lock would read the budget within this time.
    threads[1].join(0.2)
    assert log == ["read", "sent"]
    release.set()
    for thread in threads:
        thread.join(WAIT)
        assert not thread.is_alive()
    return results, log


def test_calls_from_two_services_run_one_at_a_time(
    db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    results, log = _concurrently(db, monkeypatch)
    assert log == ["read", "sent", "finished"] * 2
    assert [result.outcome for result in results] == ["ok", "ok"]
    assert [row.outcome for row in _rows(db)] == ["ok", "ok"]


def test_two_calls_cannot_share_the_last_room_under_the_cap(
    db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    _spend(db, CAP_MICROS - 1)
    results, log = _concurrently(db, monkeypatch, hard_stop=True)
    assert log == ["read", "sent", "finished", "read"]
    assert results[0].outcome == "ok"
    assert isinstance(results[1], BudgetRefused)
    assert results[1].reason == "hard_stop"
    assert len(_rows(db)) == 2


# Building the service

KEY = "sk-ant-invented-service-000"


@pytest.fixture
def built(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Replaces the real client. Holds the key of each one built."""
    keys: list[Any] = []

    class StandIn(FakeClaudeClient):
        def __init__(self, api_key: SecretStr) -> None:
            super().__init__()
            keys.append(api_key)

    monkeypatch.setattr(service, "AnthropicClaudeClient", StandIn)
    return keys


def test_has_client(engine: Engine) -> None:
    assert _service(engine, FakeClaudeClient()).has_client is True
    assert _service(engine).has_client is False


@pytest.mark.parametrize("key", [None, KEY, "sk-ant-invented inner"])
def test_a_given_client_is_used_whatever_the_key(
    engine: Engine, built: list[Any], key: str | None
) -> None:
    client = FakeClaudeClient()
    ai = build_ai_service(Settings(anthropic_api_key=key), engine, client)
    assert ai._client is client
    assert built == []


@pytest.mark.parametrize("key", [None, "", "  "])
def test_no_key_builds_no_client(
    engine: Engine, built: list[Any], key: str | None
) -> None:
    ai = build_ai_service(Settings(anthropic_api_key=key), engine)
    assert ai.has_client is False
    assert built == []
    with pytest.raises(NoApiKey):
        ai.call(_request())


def test_a_key_builds_the_real_client_once(engine: Engine, built: list[Any]) -> None:
    settings = Settings(anthropic_api_key=KEY)
    ai = build_ai_service(settings, engine)
    assert ai.has_client is True
    assert built == [settings.anthropic_api_key]
    assert KEY not in repr(ai) + repr(vars(ai))


@pytest.mark.parametrize(
    "key", ["sk-ant-invented inner", "sk-ant-invented\nline", "sk-ant-invented-é"]
)
def test_a_malformed_key_builds_no_client(engine: Engine, key: str) -> None:
    # The real class refuses these before it reaches the SDK.
    assert build_ai_service(Settings(anthropic_api_key=key), engine).has_client is False


def test_a_failed_build_shows_only_the_class_name(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(api_key: SecretStr) -> None:
        raise RuntimeError(f"made-up detail {api_key.get_secret_value()}")

    monkeypatch.setattr(service, "AnthropicClaudeClient", fail)
    with pytest.raises(ClientBuildFailed) as raised:
        build_ai_service(Settings(anthropic_api_key=KEY), engine)
    error = raised.value
    assert str(error) == "the Claude client could not be built (RuntimeError)"
    assert error.args == ("RuntimeError",)
    assert error.__cause__ is None
    assert error.__context__ is None
    shown = "".join(traceback.format_exception(error))
    assert KEY not in shown
    assert "made-up detail" not in shown


# The startup sweep


def test_the_sweep_marks_only_started_calls_unknown(db: Engine) -> None:
    for outcome in ("started", "ok", "error", "started"):
        _spend(db, 7, outcome)
    assert sweep_started_calls(db) == 2
    rows = _rows(db)
    assert [row.outcome for row in rows] == ["unknown", "ok", "error", "unknown"]
    assert [row.cost_nzd_micros for row in rows] == [7] * 4
    assert [row.cost_is_estimate for row in rows] == [True, False, False, True]
    assert sweep_started_calls(db) == 0


def test_the_sweep_waits_for_a_call_in_progress(db: Engine) -> None:
    swept: list[int] = []
    sweep = threading.Thread(
        target=lambda: swept.append(sweep_started_calls(db)), daemon=True
    )

    def start_sweep() -> None:
        sweep.start()
        sweep.join(0.2)
        assert sweep.is_alive()

    _service(db, HookClient(start_sweep)).call(_request())
    sweep.join(WAIT)
    assert swept == [0]
    assert _rows(db)[0].outcome == "ok"
