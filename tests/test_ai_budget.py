"""Tests for ``miles.ai.budget`` (synthetic data only)."""

import os
import time
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from decimal import Decimal, localcontext
from itertools import product
from typing import Any

import pytest
from sqlalchemy import Engine, event, text
from sqlmodel import Session

from conftest import SRC, imported_names
from miles import config
from miles.ai.budget import (
    DEGRADED_LIMITS,
    NORMAL_LIMITS,
    BudgetStatus,
    Decision,
    Limits,
    budget_status,
    decide,
    limits_for,
    month_spend_nzd_micros,
    state_for,
)
from miles.config import Settings
from miles.db.ai_call import OUTCOMES, AICall
from miles.db.migrate import migrate_to_head

AHEAD = timezone(timedelta(hours=13))
BEHIND = timezone(timedelta(hours=-5))
MID_DECEMBER = datetime(2026, 12, 15, 12, tzinfo=UTC)
MICROSECOND = timedelta(microseconds=1)
CAP = Decimal("30")

GO = Decision("go", None)
DOWNGRADE = Decision("downgrade", None)
PAUSED = Decision("refuse", "paused")
HARD_STOP = Decision("refuse", "hard_stop")


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_clock(monkeypatch, MID_DECEMBER)


def _set_clock(monkeypatch: pytest.MonkeyPatch, now: datetime) -> None:
    monkeypatch.setattr("miles.db.base.utc_now", lambda: now)


def _add(
    engine: Engine, micros: int, created_at: datetime = MID_DECEMBER, **overrides: Any
) -> None:
    values: dict[str, Any] = {
        "created_at": created_at,
        "request_type": "chat",
        "origin": "owner",
        "essential": True,
        "model": "synthetic-model",
        "outcome": "ok",
        "cost_usd_micros": 0,
        "cost_nzd_micros": micros,
        "cost_is_estimate": False,
        "nzd_per_usd": Decimal("1.80"),
    }
    values.update(overrides)
    with Session(engine) as session:
        session.add(AICall(**values))
        session.commit()


def _settings(hard_stop: bool = False, cap: Decimal = CAP) -> Settings:
    return Settings(ai_monthly_cap_nzd=cap, ai_hard_stop=hard_stop)


@pytest.mark.parametrize(
    ("micros", "hard_stop", "state", "percent"),
    [
        (23_700_000, False, "normal", 79),
        (23_999_999, False, "normal", 79),
        (24_000_000, False, "warning", 80),
        (29_999_999, False, "warning", 99),
        (30_000_000, False, "degraded", 100),
        (45_300_000, False, "degraded", 151),
        (23_999_999, True, "normal", 79),
        (24_000_000, True, "warning", 80),
        (29_999_999, True, "warning", 99),
        (30_000_000, True, "stopped", 100),
        (45_300_000, True, "stopped", 151),
    ],
)
def test_state_and_percent_from_rows(
    db: Engine, micros: int, hard_stop: bool, state: str, percent: int
) -> None:
    _add(db, micros - 1_000_000)
    _add(db, 1_000_000)
    status = budget_status(_settings(hard_stop), db, zone=UTC)
    assert (status.state, status.percent_used) == (state, percent)


def test_state_is_exact_for_an_awkward_cap_and_low_decimal_precision() -> None:
    cap = Decimal("0.0000012345678901234567890123456789012345")
    with localcontext(prec=2):
        assert state_for(1, cap, False) == "warning"
        assert state_for(2, cap, False) == "degraded"
        assert state_for(23_999_999, CAP, False) == "normal"


@pytest.mark.parametrize(
    ("zone", "start", "end"),
    [
        (
            AHEAD,
            datetime(2026, 11, 30, 11, tzinfo=UTC),
            datetime(2026, 12, 31, 11, tzinfo=UTC),
        ),
        (
            BEHIND,
            datetime(2026, 12, 1, 5, tzinfo=UTC),
            datetime(2027, 1, 1, 5, tzinfo=UTC),
        ),
    ],
)
def test_month_boundaries_follow_the_zone(
    monkeypatch: pytest.MonkeyPatch,
    db: Engine,
    zone: tzinfo,
    start: datetime,
    end: datetime,
) -> None:
    # Distinct powers of ten, so the sum shows exactly which rows counted.
    _add(db, 1, start - MICROSECOND)
    _add(db, 10, start)
    _add(db, 100, end - MICROSECOND)
    _add(db, 1_000, end)
    _add(db, 10_000, MID_DECEMBER.replace(month=11))
    _add(db, 100_000, MID_DECEMBER.replace(year=2025))

    assert month_spend_nzd_micros(db, zone=zone) == 110
    assert budget_status(_settings(), db, zone=zone).month == "2026-12"

    _set_clock(monkeypatch, end - MICROSECOND)
    assert budget_status(_settings(), db, zone=zone).month == "2026-12"
    assert month_spend_nzd_micros(db, zone=zone) == 110

    _set_clock(monkeypatch, end)
    assert budget_status(_settings(), db, zone=zone).month == "2027-01"
    assert month_spend_nzd_micros(db, zone=zone) == 1_000


class _ShiftingZone(tzinfo):
    """UTC+13 until the middle of the month, then UTC+12."""

    def utcoffset(self, dt: datetime | None) -> timedelta:
        assert dt is not None
        shifted = dt.replace(tzinfo=None) >= datetime(2026, 12, 10)
        return timedelta(hours=12 if shifted else 13)

    def dst(self, dt: datetime | None) -> timedelta:
        return timedelta(0)


def test_each_month_boundary_uses_its_own_offset(db: Engine) -> None:
    start = datetime(2026, 11, 30, 11, tzinfo=UTC)
    end = datetime(2026, 12, 31, 12, tzinfo=UTC)
    _add(db, 1, start - MICROSECOND)
    _add(db, 10, start)
    _add(db, 100, end - MICROSECOND)
    _add(db, 1_000, end)
    assert month_spend_nzd_micros(db, zone=_ShiftingZone()) == 110


def test_every_outcome_and_estimate_counts(db: Engine) -> None:
    for outcome, estimate in product(OUTCOMES, (True, False)):
        _add(db, 5, outcome=outcome, cost_is_estimate=estimate)
    assert month_spend_nzd_micros(db, zone=UTC) == 5 * 2 * len(OUTCOMES)


def test_no_rows_is_zero(db: Engine) -> None:
    assert month_spend_nzd_micros(db, zone=UTC) == 0
    status = budget_status(_settings(), db, zone=UTC)
    assert (status.spend_nzd, status.percent_used, status.state) == (0, 0, "normal")


def test_a_fractional_cost_is_rounded_up(db: Engine) -> None:
    _add(db, 10)
    _add(db, 20)
    with db.begin() as connection:
        connection.execute(
            text("UPDATE ai_call SET cost_nzd_micros = 10.25 WHERE id = 1")
        )
    spend = month_spend_nzd_micros(db, zone=UTC)
    assert spend == 31
    assert isinstance(spend, int)


def test_the_default_zone_is_the_system_zone(db: Engine) -> None:
    _add(db, 7)
    _add(db, 70, MID_DECEMBER.replace(month=11))
    _add(db, 700, datetime(2027, 1, 15, tzinfo=UTC))
    expected = MID_DECEMBER.astimezone().strftime("%Y-%m")
    assert budget_status(_settings(), db).month == expected
    assert month_spend_nzd_micros(db) == 7


def _local_midnight(year: int, month: int) -> datetime:
    """Midnight on the 1st, from the operating system's own clock rules."""
    seconds = time.mktime((year, month, 1, 0, 0, 0, 0, 0, -1))
    return datetime.fromtimestamp(seconds, UTC)


MONTHS = [(year, month) for year in (2026, 2027) for month in range(1, 13)]


def test_default_month_bounds_are_local_midnight(
    monkeypatch: pytest.MonkeyPatch, db: Engine
) -> None:
    starts = [_local_midnight(*month) for month in [*MONTHS, (2028, 1)]]
    # A different amount for each month's first and last instant, so a row that
    # lands in the wrong month always changes that month's sum.
    for index, start in enumerate(starts):
        _add(db, 1_000 + index, start)
        _add(db, (1_000 + index) * 10_000, start - MICROSECOND)
    for index, start in enumerate(starts[:-1]):
        _set_clock(monkeypatch, start + timedelta(days=14))
        expected = 1_000 + index + (1_001 + index) * 10_000
        assert month_spend_nzd_micros(db) == expected, MONTHS[index]


def test_the_default_now_is_local(monkeypatch: pytest.MonkeyPatch, db: Engine) -> None:
    for index, (year, month) in enumerate(MONTHS[1:]):
        start = _local_midnight(year, month)
        _set_clock(monkeypatch, start)
        assert budget_status(_settings(), db).month == f"{year}-{month:02d}"
        _set_clock(monkeypatch, start - MICROSECOND)
        before = "{}-{:02d}".format(*MONTHS[index])
        assert budget_status(_settings(), db).month == before


@pytest.mark.skipif("CI" not in os.environ, reason="only CI must set its zone")
def test_ci_runs_in_a_zone_that_is_not_utc() -> None:
    # In UTC the two tests above would pass without testing anything.
    assert datetime(2026, 1, 15).astimezone().utcoffset() != timedelta(0)


def _expected(state: str, essential: bool, quality: str) -> Decision:
    if state == "stopped":
        return HARD_STOP
    if state == "degraded":
        if not essential:
            return PAUSED
        return DOWNGRADE if quality == "high" else GO
    return GO


@pytest.mark.parametrize("quality", ["standard", "high"])
@pytest.mark.parametrize(
    ("origin", "essential"),
    [("owner", True), ("scheduled", True), ("scheduled", False)],
)
@pytest.mark.parametrize("state", ["normal", "warning", "degraded", "stopped"])
def test_decisions(state: Any, origin: Any, essential: bool, quality: Any) -> None:
    decision = decide(state, origin=origin, essential=essential, quality=quality)
    assert decision == _expected(state, essential, quality)


@pytest.mark.parametrize(
    "overrides",
    [
        {"state": "paused"},
        {"origin": "user"},
        {"quality": "low"},
        {"origin": "owner", "essential": False},
    ],
)
@pytest.mark.parametrize("state", ["normal", "stopped"])
def test_decide_refuses_bad_values(state: str, overrides: dict[str, Any]) -> None:
    values: dict[str, Any] = {
        "state": state,
        "origin": "scheduled",
        "essential": True,
        "quality": "standard",
    }
    values.update(overrides)
    with pytest.raises(ValueError):
        decide(values.pop("state"), **values)


def test_limits_per_state() -> None:
    normal = Limits(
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
    degraded = Limits(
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
    assert limits_for("normal") == limits_for("warning") == normal
    assert limits_for("degraded") == limits_for("stopped") == degraded
    bad: Any = "paused"
    with pytest.raises(ValueError):
        limits_for(bad)


def test_status_fields(db: Engine) -> None:
    _add(db, 23_997_001)
    status = budget_status(_settings(hard_stop=True), db, zone=UTC)
    assert status == BudgetStatus(
        month="2026-12",
        spend_nzd=Decimal("23.997001"),
        cap_nzd=CAP,
        percent_used=79,
        state="normal",
        hard_stop=True,
    )
    assert isinstance(status.spend_nzd, Decimal)
    assert budget_status(_settings(), db, zone=UTC).hard_stop is False


@pytest.mark.parametrize(
    ("value", "field"),
    [
        (NORMAL_LIMITS, "history_chars"),
        (DEGRADED_LIMITS, "history_chars"),
        (GO, "action"),
        (BudgetStatus("2026-12", CAP, CAP, 100, "degraded", False), "state"),
    ],
)
def test_values_are_frozen(value: Any, field: str) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(value, field, None)


def test_status_is_one_read_and_changes_nothing(
    monkeypatch: pytest.MonkeyPatch, db: Engine
) -> None:
    def rows() -> list[Any]:
        with db.connect() as connection:
            return list(connection.execute(text("SELECT * FROM ai_call ORDER BY id")))

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("load_settings must not be called")

    _add(db, 1)
    _add(db, 2, outcome="started", cost_is_estimate=True)
    settings = _settings()
    before = rows()
    monkeypatch.setattr(config, "load_settings", refuse)

    statements: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
        statements.append(statement)

    event.listen(db, "before_cursor_execute", record)
    budget_status(settings, db, zone=UTC)
    event.remove(db, "before_cursor_execute", record)

    assert len(statements) == 1
    assert statements[0].startswith("SELECT")
    assert "nzd_per_usd" not in statements[0]
    assert rows() == before


def test_imports_stay_low() -> None:
    names = imported_names(SRC / "miles" / "ai" / "budget.py")
    banned = ("miles.ai.client", "miles.privatefiles", "anthropic")
    assert not [name for name in names if name.startswith(banned)]
    assert "miles.config.load_settings" not in names
