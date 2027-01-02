"""The only way MILES makes a Claude call: budget-checked, logged and typed.

One call runs at a time in the whole process. ``AIService.call`` holds one lock
from the budget read until the call's ``ai_call`` row has its final cost, so two
calls can't both see room under the cap. The row is committed with a worst-case
cost before anything is sent, so a call that is cut off still counts. No
database transaction is open while Claude is answering.

Nothing here logs, and no failure or row carries prompt or reply text.
"""

import math
import re
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import tzinfo
from types import MappingProxyType
from typing import Any, Literal

from sqlalchemy import Engine, update
from sqlmodel import Session

from miles.ai import pricing
from miles.ai.budget import (
    Origin,
    Quality,
    Refusal,
    budget_status,
    decide,
    limits_for,
)
from miles.ai.client import (
    AIUnavailable,
    AnthropicClaudeClient,
    ClaudeClient,
    InvalidApiKey,
    Reply,
    Turn,
    check_request,
)
from miles.ai.pricing import UnknownModel
from miles.config import Settings
from miles.db.ai_call import AICall

__all__ = [
    "MODELS",
    "AIRequest",
    "AIResult",
    "AIService",
    "AIUnavailable",
    "DESIGN_DRAFT",
    "BudgetRefused",
    "ClientBuildFailed",
    "NoApiKey",
    "Outcome",
    "UnknownModel",
    "build_ai_service",
    "sweep_started_calls",
]

Outcome = Literal["ok", "truncated", "refused"]

MODELS: Mapping[Quality, str] = MappingProxyType(
    {"standard": "claude-haiku-5-5", "high": "claude-sonnet-5-5"}
)

_OUTCOMES: Mapping[str, Outcome] = MappingProxyType(
    {"max_tokens": "truncated", "refusal": "refused"}
)
"""Stop reasons that aren't ``ok``."""

DESIGN_DRAFT = "design_draft"
"""The request type that gets the longer output limit."""

_AI_LOCK = threading.Lock()
"""Shared by every service in the process, so it is never one per instance."""


@dataclass(frozen=True)
class AIRequest:
    request_type: str
    """What the call is for, such as ``chat``: lower-case letters and underscores."""

    origin: Origin
    essential: bool
    quality: Quality
    system: str = field(repr=False)
    messages: tuple[Turn, ...] = field(repr=False)

    max_output_tokens: int
    """Lowered to the budget state's limit for ``request_type`` when that is
    smaller."""


@dataclass(frozen=True)
class AIResult:
    text: str = field(repr=False)
    outcome: Outcome
    model: str
    downgraded: bool
    """Whether ``high`` was asked for and the budget allowed only Haiku."""

    call_id: int
    """The id of the call's ``ai_call`` row."""


class NoApiKey(Exception):
    """No Claude API key is set, so nothing was sent or logged."""

    def __init__(self) -> None:
        super().__init__("no Claude API key is set")


class BudgetRefused(Exception):
    """The monthly budget doesn't allow this call. Nothing was sent or logged."""

    def __init__(self, reason: Refusal) -> None:
        super().__init__(reason)
        self.reason: Refusal = reason

    def __str__(self) -> str:
        return f"the Claude budget refused this call ({self.reason})"


class ClientBuildFailed(Exception):
    """The real Claude client couldn't be built. Holds only an error class name."""

    def __init__(self, error_class: str) -> None:
        super().__init__(error_class)
        self.error_class = error_class

    def __str__(self) -> str:
        return f"the Claude client could not be built ({self.error_class})"


def _check(request: AIRequest) -> None:
    """Raise ``ValueError`` for a request that is a bug in the caller."""
    check_request(request.messages, request.max_output_tokens)
    if not re.fullmatch("[a-z_]+", request.request_type):
        raise ValueError("request_type must be lower-case letters and underscores")
    # Only for its checks on these values; the real decision is made under the lock.
    decide(
        "normal",
        origin=request.origin,
        essential=request.essential,
        quality=request.quality,
    )


def _whole(micros: float) -> int:
    # SQLite would store a fraction unchanged, whatever the column's type.
    return micros if type(micros) is int else math.ceil(micros)


def _cost_columns(cost: pricing.Cost) -> dict[str, int]:
    return {
        "cost_usd_micros": _whole(cost.usd_micros),
        "cost_nzd_micros": _whole(cost.nzd_micros),
    }


class AIService:
    """Makes Claude calls. Blocks, so a route that uses it must be plain ``def``."""

    def __init__(
        self,
        settings: Settings,
        engine: Engine,
        client: ClaudeClient | None = None,
        *,
        zone: tzinfo | None = None,
        key_unusable: bool = False,
    ) -> None:
        self._key_unusable = key_unusable
        self._settings = settings
        self._engine = engine
        self._client = client
        self._zone = zone

    @property
    def has_client(self) -> bool:
        """Whether there is a Claude client, which needs an API key."""
        return self._client is not None

    @property
    def key_unusable(self) -> bool:
        """Whether a key is set but malformed, so there is no client."""
        return self._key_unusable

    def call(self, request: AIRequest) -> AIResult:
        """Send one request to Claude, at most once, and log what it cost.

        Raises ``NoApiKey``, ``BudgetRefused``, ``AIUnavailable`` or
        ``UnknownModel``; ``ValueError`` for a bad request; and a database error
        unchanged. Only ``AIUnavailable``, or a database error from the final
        update, can come after the request was sent.
        """
        if self._client is None:
            raise NoApiKey
        _check(request)
        with _AI_LOCK:
            return self._call_locked(self._client, request)

    def _call_locked(self, client: ClaudeClient, request: AIRequest) -> AIResult:
        state = budget_status(self._settings, self._engine, zone=self._zone).state
        decision = decide(
            state,
            origin=request.origin,
            essential=request.essential,
            quality=request.quality,
        )
        if decision.refusal is not None:
            raise BudgetRefused(decision.refusal)
        downgraded = decision.action == "downgrade"
        model = MODELS["standard" if downgraded else request.quality]
        limits = limits_for(state)
        limit = (
            limits.design_output_tokens
            if request.request_type == DESIGN_DRAFT
            else limits.max_output_tokens
        )
        max_tokens = min(request.max_output_tokens, limit)
        rate = self._settings.ai_nzd_per_usd
        worst_case = pricing.worst_case_cost(
            model,
            sent_chars=len(request.system)
            + sum(len(turn.text) for turn in request.messages),
            max_output_tokens=max_tokens,
            nzd_per_usd=rate,
        )
        call_id = self._log_started(request, model, worst_case)

        failure: AIUnavailable | None = None
        try:
            reply = client.send(
                model=model,
                system=request.system,
                messages=request.messages,
                max_tokens=max_tokens,
            )
            values = self._reply_columns(model, reply)
        except AIUnavailable as error:
            failure = error
        except Exception as error:
            failure = AIUnavailable(
                "unreachable", type(error).__name__, may_be_billed=True
            )
        # Outside the except block, so the original error isn't kept on
        # __context__ of whatever is raised from here on.
        if failure is not None:
            values = {"outcome": "error", "error_type": failure.error_class}
            if not failure.may_be_billed:
                values |= _cost_columns(pricing.Cost(0, 0))
                values["cost_is_estimate"] = False
        self._finish(call_id, values)
        if failure is not None:
            raise failure
        return AIResult(
            text=reply.text,
            outcome=values["outcome"],
            model=model,
            downgraded=downgraded,
            call_id=call_id,
        )

    def _log_started(
        self, request: AIRequest, model: str, worst_case: pricing.Cost
    ) -> int:
        row = AICall(
            request_type=request.request_type,
            origin=request.origin,
            essential=request.essential,
            model=model,
            outcome="started",
            cost_is_estimate=True,
            nzd_per_usd=self._settings.ai_nzd_per_usd,
            **_cost_columns(worst_case),
        )
        with Session(self._engine) as session:
            session.add(row)
            session.flush()
            # Read before the commit: afterwards it would be a second query.
            call_id = row.id
            session.commit()
        assert call_id is not None
        return call_id

    def _reply_columns(self, model: str, reply: Reply) -> dict[str, Any]:
        tokens = {
            "input_tokens": reply.usage.input_tokens,
            "cache_write_5m_tokens": reply.usage.cache_write_5m_tokens,
            "cache_write_1h_tokens": reply.usage.cache_write_1h_tokens,
            "cache_read_tokens": reply.usage.cache_read_tokens,
            "output_tokens": reply.usage.output_tokens,
        }
        cost = pricing.cost(model, **tokens, nzd_per_usd=self._settings.ai_nzd_per_usd)
        return {
            **tokens,
            **_cost_columns(cost),
            "cost_is_estimate": False,
            "outcome": _OUTCOMES.get(reply.stop_reason, "ok"),
        }

    def _finish(self, call_id: int, values: dict[str, Any]) -> None:
        with Session(self._engine) as session:
            session.execute(update(AICall).where(AICall.id == call_id).values(**values))
            session.commit()


def build_ai_service(
    settings: Settings, engine: Engine, client: ClaudeClient | None = None
) -> AIService:
    """The one AI service of an app or a script. Sends nothing.

    With ``client`` given, it is used. Otherwise the real client is built when a
    usable key is set, and none when the key is unset, blank or malformed. Any
    other failure to build it raises ``ClientBuildFailed``.
    """
    if client is not None or settings.anthropic_api_key is None:
        return AIService(settings, engine, client)
    failure: ClientBuildFailed | None = None
    key_unusable = False
    try:
        client = AnthropicClaudeClient(settings.anthropic_api_key)
    except InvalidApiKey:
        key_unusable = True
    except Exception as error:
        failure = ClientBuildFailed(type(error).__name__)
    # Outside the except block, so the SDK's error isn't kept on __context__.
    if failure is not None:
        raise failure
    return AIService(settings, engine, client, key_unusable=key_unusable)


def sweep_started_calls(engine: Engine) -> int:
    """Mark calls that were cut off as ``unknown``, and return how many there were.

    Run once at startup. They keep their worst-case cost, because the bill can't
    be known. Takes the AI lock, so it never touches a call in progress here.
    """
    with _AI_LOCK, Session(engine) as session:
        result = session.execute(
            update(AICall).where(AICall.outcome == "started").values(outcome="unknown")
        )
        session.commit()
        return result.rowcount
