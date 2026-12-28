"""The monthly Claude budget: spend so far, the state it puts MILES in, and what
each state allows.

Everything here is a pure read. Spend is the sum of ``cost_nzd_micros`` over the
``ai_call`` rows created in the current local calendar month, whatever their
outcome, so worst-case rows count too.
"""

import math
from dataclasses import dataclass
from datetime import datetime, tzinfo
from decimal import Decimal
from typing import Literal, get_args

from sqlalchemy import Engine, func
from sqlmodel import Session, select

from miles.config import Settings
from miles.db import base
from miles.db.ai_call import AICall

State = Literal["normal", "warning", "degraded", "stopped"]
Origin = Literal["owner", "scheduled"]
Quality = Literal["standard", "high"]
Action = Literal["go", "downgrade", "refuse"]
Refusal = Literal["hard_stop", "paused"]

WARNING_PERCENT = 80
"""Percent of the cap at which the state becomes ``warning``."""

_MICROS_PER_DOLLAR = 1_000_000


@dataclass(frozen=True)
class Limits:
    """The most a request may send and receive."""

    history_messages: int
    history_chars: int
    document_chars: int
    whole_document: bool
    """Send every part if they all fit ``document_chars``, without selecting."""

    outline_chars: int
    """For the outline alone; ``document_chars`` doesn't count it."""

    file_chars: int
    """For the matches from the owner's other files, counted on their own."""

    max_output_tokens: int

    design_output_tokens: int
    """For a system draft, which is far longer than a chat reply (ML-42)."""

    design_example_chars: int
    """For the parts of the other system documents sent to a design."""


# Starting values, to be tuned once real chats exist.
NORMAL_LIMITS = Limits(
    history_messages=12,
    history_chars=6_000,
    document_chars=40_000,
    whole_document=True,
    outline_chars=6_000,
    file_chars=12_000,
    max_output_tokens=2_000,
    design_output_tokens=8_000,
    design_example_chars=24_000,
)
DEGRADED_LIMITS = Limits(
    history_messages=4,
    history_chars=2_000,
    document_chars=8_000,
    whole_document=False,
    outline_chars=2_000,
    file_chars=3_000,
    max_output_tokens=1_000,
    design_output_tokens=6_000,
    design_example_chars=6_000,
)


@dataclass(frozen=True)
class Decision:
    """Whether a request may go ahead. ``downgrade`` means use Haiku instead."""

    action: Action
    refusal: Refusal | None
    """Why it was refused; ``None`` unless ``action`` is ``refuse``."""


@dataclass(frozen=True)
class BudgetStatus:
    """The current month's budget, for the UI and the AI service."""

    month: str
    """The local calendar month, as ``YYYY-MM``."""

    spend_nzd: Decimal
    cap_nzd: Decimal

    percent_used: int
    """Rounded down, and over 100 once spend passes the cap."""

    state: State
    hard_stop: bool


def _percent_used(spend_nzd_micros: int, cap_nzd: Decimal) -> int:
    # Whole-number arithmetic only, so the result is exact before rounding down.
    numerator, denominator = cap_nzd.as_integer_ratio()
    cap_micros_scaled = numerator * _MICROS_PER_DOLLAR
    return spend_nzd_micros * denominator * 100 // cap_micros_scaled


def state_for(spend_nzd_micros: int, cap_nzd: Decimal, hard_stop: bool) -> State:
    """The state for this much spend. The hard stop matters only at the cap."""
    # Rounding down can't cross a whole-number threshold, so this is exact.
    percent = _percent_used(spend_nzd_micros, cap_nzd)
    if percent >= 100:
        return "stopped" if hard_stop else "degraded"
    return "warning" if percent >= WARNING_PERCENT else "normal"


def _check_choice(name: str, value: str, choices: tuple[str, ...]) -> None:
    if value not in choices:
        raise ValueError(f"unknown {name} {value!r}")


def limits_for(state: State) -> Limits:
    """The size limits in this state."""
    _check_choice("state", state, get_args(State))
    return NORMAL_LIMITS if state in ("normal", "warning") else DEGRADED_LIMITS


def decide(
    state: State, *, origin: Origin, essential: bool, quality: Quality
) -> Decision:
    """Whether a request may go ahead in this state.

    Raises ``ValueError`` for an unknown value, or for an owner request marked
    as not essential, which the ``ai_call`` table refuses too.
    """
    _check_choice("state", state, get_args(State))
    _check_choice("origin", origin, get_args(Origin))
    _check_choice("quality", quality, get_args(Quality))
    if origin == "owner" and not essential:
        raise ValueError("an owner request is always essential")

    if state == "stopped":
        return Decision("refuse", "hard_stop")
    if state == "degraded":
        if not essential:
            return Decision("refuse", "paused")
        if quality == "high":
            return Decision("downgrade", None)
    return Decision("go", None)


def _first_of_month(year: int, month: int, zone: tzinfo | None) -> datetime:
    first = datetime(year, month, 1, tzinfo=zone)
    # With no zone, astimezone() reads the naive value as system local time.
    return first if zone is not None else first.astimezone()


def _local_now(zone: tzinfo | None) -> datetime:
    # Looked up on the module at each call, so tests can patch the clock.
    return base.utc_now().astimezone(zone)


def _spend_in_month(engine: Engine, local: datetime, zone: tzinfo | None) -> int:
    start = _first_of_month(local.year, local.month, zone)
    if local.month == 12:
        end = _first_of_month(local.year + 1, 1, zone)
    else:
        end = _first_of_month(local.year, local.month + 1, zone)
    query = select(func.sum(AICall.cost_nzd_micros)).where(
        AICall.created_at >= start, AICall.created_at < end
    )
    with Session(engine) as session:
        total = session.exec(query).one()
    # SQLite can hold a fractional cost; round up so spend is never undercounted.
    return 0 if total is None else math.ceil(total)


def month_spend_nzd_micros(engine: Engine, *, zone: tzinfo | None = None) -> int:
    """Spend so far this month, in millionths of an NZ dollar.

    ``zone`` sets where the month starts and ends; by default, the computer's
    own time zone.
    """
    return _spend_in_month(engine, _local_now(zone), zone)


def budget_status(
    settings: Settings, engine: Engine, *, zone: tzinfo | None = None
) -> BudgetStatus:
    """This month's spend against the cap, and the resulting state."""
    # One clock reading, so the month shown is always the month summed.
    local = _local_now(zone)
    spend = _spend_in_month(engine, local, zone)
    cap = settings.ai_monthly_cap_nzd
    return BudgetStatus(
        month=f"{local.year:04d}-{local.month:02d}",
        spend_nzd=Decimal(f"{spend}e-6"),
        cap_nzd=cap,
        percent_used=_percent_used(spend, cap),
        state=state_for(spend, cap, settings.ai_hard_stop),
        hard_stop=settings.ai_hard_stop,
    )
