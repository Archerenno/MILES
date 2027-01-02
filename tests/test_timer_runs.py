"""Tests for the focus timer's run lifecycle (synthetic data only)."""

import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, event
from sqlmodel import Session, col, select

from miles.config import Settings
from miles.db import base
from miles.db.migrate import migrate_to_head
from miles.db.timer import WorkPause, WorkRun
from miles.timer import rules, runs
from miles.timer.errors import InvalidTimerValue, TimerRefused

T0 = datetime(2030, 1, 2, 9, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def at(self, **since_start: float) -> None:
        self.now = T0 + timedelta(**since_start)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(base, "utc_now", lambda: clock.now)
    return clock


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    migrate_to_head(settings)
    return engine


def act(db: Engine, action: Callable[..., Any], *args: Any) -> Any:
    """Run one action as a route would: its own session, then commit."""
    with Session(db) as session:
        result = action(session, *args)
        session.commit()
    return result


def read(db: Engine, function: Callable[..., Any] = runs.read_state, *args: Any) -> Any:
    with Session(db) as session:
        return function(session, *args)


def stored(db: Engine) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    with Session(db) as session:
        return tuple(  # type: ignore[return-value]
            [row.model_dump() for row in session.exec(select(t).order_by(col(t.id)))]
            for t in (WorkRun, WorkPause)
        )


def refused(db: Engine, action: Callable[..., Any], *args: Any) -> str:
    """The refusal's code. Commits anyway, to show that nothing was stored."""
    before = stored(db)
    with Session(db) as session:
        with pytest.raises(TimerRefused) as caught:
            action(session, *args)
        session.commit()
    assert stored(db) == before
    return caught.value.code


def test_the_constants() -> None:
    assert rules.CAP == timedelta(hours=4)
    assert rules.WARN_AFTER == timedelta(hours=3, minutes=30) < rules.CAP
    assert rules.FIX_MAX_MINUTES == 240
    assert rules.INTERVAL_SECONDS == 900
    assert rules.RESETTING_KINDS == {"off_task"}


def test_idle(db: Engine, clock: Clock) -> None:
    assert read(db) == runs.TimerState(state="idle", as_of=T0)
    assert read(db, runs.interval) is None
    assert read(db, runs.just_started) is False


def test_start_pause_resume_stop(db: Engine, clock: Clock) -> None:
    started = act(db, runs.start)
    assert started == read(db)
    assert (started.state, started.started_at) == ("running", T0)
    assert (started.stretch_started_at, started.on_task_seconds) == (T0, 0)

    clock.at(minutes=10)
    paused = act(db, runs.pause, "needs")
    assert paused == read(db)
    assert (paused.state, paused.pause_kind) == ("paused", "needs")
    assert paused.stretch_started_at == clock.now
    assert paused.pause_id is not None

    clock.at(minutes=15)
    assert read(db).on_task_seconds == 600
    resumed = act(db, runs.resume)
    assert resumed == read(db)
    assert (resumed.state, resumed.pause_kind, resumed.pause_id) == (
        "running",
        None,
        None,
    )
    assert resumed.stretch_started_at == clock.now

    clock.at(minutes=20)
    finished = act(db, runs.stop)
    assert finished == runs.FinishedRun(started.run_id, T0, clock.now, 900)
    assert read(db).state == "idle"
    (run,), (pause,) = stored(db)
    assert (run["ended_at"], run["end_kind"]) == (clock.now, "stopped")
    assert pause["ended_at"] == T0 + timedelta(minutes=15)


def test_stop_while_paused_ends_the_pause_too(db: Engine, clock: Clock) -> None:
    act(db, runs.start)
    clock.at(minutes=5)
    act(db, runs.pause, "off_task")
    clock.at(minutes=9)

    assert act(db, runs.stop).on_task_seconds == 300

    (run,), (pause,) = stored(db)
    assert run["ended_at"] == pause["ended_at"] == clock.now


def test_a_new_run_can_follow_a_finished_one(db: Engine, clock: Clock) -> None:
    first = act(db, runs.start)
    act(db, runs.pause, "needs")
    act(db, runs.stop)
    clock.at(hours=5)

    second = act(db, runs.start)

    assert second.run_id != first.run_id
    assert read(db).state == "running"
    assert read(db).on_task_seconds == 0


@pytest.mark.parametrize(
    ("state", "action", "args", "code"),
    [
        ("idle", runs.pause, ("needs",), "timer_not_running"),
        ("idle", runs.resume, (), "timer_not_running"),
        ("idle", runs.stop, (), "timer_not_running"),
        ("idle", runs.fix, (), "timer_not_running"),
        ("running", runs.start, (), "timer_already_running"),
        ("running", runs.resume, (), "timer_not_paused"),
        ("running", runs.fix, (), "timer_not_flagged"),
        ("paused", runs.start, (), "timer_already_running"),
        ("paused", runs.pause, ("needs",), "timer_already_paused"),
        ("paused", runs.pause, ("off_task",), "timer_already_paused"),
        ("paused", runs.fix, (), "timer_not_flagged"),
        ("flagged", runs.start, (), "timer_needs_fix"),
        ("flagged", runs.pause, ("needs",), "timer_needs_fix"),
        ("flagged", runs.resume, (), "timer_needs_fix"),
        ("flagged", runs.stop, (), "timer_needs_fix"),
        ("flagged_paused", runs.start, (), "timer_needs_fix"),
        ("flagged_paused", runs.pause, ("needs",), "timer_needs_fix"),
        ("flagged_paused", runs.resume, (), "timer_needs_fix"),
        ("flagged_paused", runs.stop, (), "timer_needs_fix"),
    ],
)
def test_an_action_in_another_state_is_refused_and_stores_nothing(
    db: Engine,
    clock: Clock,
    state: str,
    action: Callable[..., Any],
    args: tuple[Any, ...],
    code: str,
) -> None:
    if state != "idle":
        act(db, runs.start)
    if state.endswith("paused"):
        act(db, runs.pause, "needs")
    if state.startswith("flagged"):
        clock.at(hours=4)
    clock.now += timedelta(seconds=1)

    assert refused(db, action, *args) == code


@pytest.mark.parametrize("kind", ["", "served", "NEEDS", None])
def test_an_unknown_pause_kind_is_refused(db: Engine, clock: Clock, kind: Any) -> None:
    act(db, runs.start)
    before = stored(db)

    with pytest.raises(InvalidTimerValue):
        act(db, runs.pause, kind)

    assert stored(db) == before


@pytest.mark.parametrize("paused", [False, True])
def test_a_stretch_is_flagged_only_past_the_cap(
    db: Engine, clock: Clock, paused: bool
) -> None:
    act(db, runs.start)
    clock.at(hours=2)
    if paused:
        act(db, runs.pause, "needs")
    else:
        act(db, runs.pause, "needs")
        act(db, runs.resume)
    plain = "paused" if paused else "running"

    clock.at(hours=6)
    assert read(db).state == plain
    clock.at(hours=6, microseconds=1)
    state = read(db)

    assert state.state == "flagged"
    assert state.stretch_started_at == T0 + timedelta(hours=2)
    assert state.on_task_seconds == state.interval_seconds == 7200
    assert state.pause_kind == ("needs" if paused else None)
    assert read(db, runs.interval) is None


def countdown(db: Engine) -> tuple[float | None, float | None]:
    state = read(db)
    return state.warn_in_seconds, state.flag_in_seconds


def test_each_pause_and_resume_starts_the_countdown_again(
    db: Engine, clock: Clock
) -> None:
    act(db, runs.start)
    clock.at(hours=2)
    assert countdown(db) == (5400, 7200)

    assert act(db, runs.pause, "needs").flag_in_seconds == 14400
    # A run left paused counts down too.
    clock.at(hours=5, minutes=40)
    assert read(db).state == "paused"
    assert countdown(db) == (-600, 1200)

    assert act(db, runs.resume).flag_in_seconds == 14400
    clock.at(hours=6)
    assert countdown(db) == (11400, 13200)


def test_the_countdown_follows_a_clock_set_back(db: Engine, clock: Clock) -> None:
    act(db, runs.start)
    clock.at(minutes=-10)

    assert countdown(db) == (13200, 15000)


def test_the_warning_point_is_read_from_the_rules(
    db: Engine, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rules, "WARN_AFTER", timedelta(hours=1))
    act(db, runs.start)

    assert countdown(db) == (3600, 14400)


def test_fix_keeps_nothing_by_default(db: Engine, clock: Clock) -> None:
    started = act(db, runs.start)
    clock.at(hours=1)
    act(db, runs.pause, "needs")
    clock.at(hours=1, minutes=5)
    act(db, runs.resume)
    clock.at(days=2)

    finished = act(db, runs.fix)

    end = T0 + timedelta(hours=1, minutes=5)
    assert finished == runs.FinishedRun(started.run_id, T0, end, 3600)
    (run,), _ = stored(db)
    assert (run["ended_at"], run["end_kind"]) == (end, "fixed")
    assert read(db).state == "idle"


@pytest.mark.parametrize("minutes", [0, 1, 45, 240])
def test_fix_keeps_minutes_of_a_running_stretch(
    db: Engine, clock: Clock, minutes: int
) -> None:
    act(db, runs.start)
    clock.at(hours=10)

    finished = act(db, runs.fix, minutes)

    assert finished.ended_at == T0 + timedelta(minutes=minutes)
    assert finished.on_task_seconds == minutes * 60


def test_fix_of_a_paused_stretch_closes_the_pause_with_the_run(
    db: Engine, clock: Clock
) -> None:
    act(db, runs.start)
    clock.at(minutes=30)
    act(db, runs.pause, "off_task")
    clock.at(hours=8)

    finished = act(db, runs.fix, 20)

    (run,), (pause,) = stored(db)
    assert run["ended_at"] == pause["ended_at"] == T0 + timedelta(minutes=50)
    assert run["end_kind"] == "fixed"
    assert finished.on_task_seconds == 1800


@pytest.mark.parametrize("minutes", [-1, 241, 1.0, 1.5, "5", True, None])
def test_fix_refuses_other_minutes(db: Engine, clock: Clock, minutes: Any) -> None:
    act(db, runs.start)
    clock.at(hours=5)
    before = stored(db)

    with pytest.raises(InvalidTimerValue, match="from 0 to 240"):
        act(db, runs.fix, minutes)

    assert stored(db) == before


@pytest.mark.parametrize(("kind", "interval"), [("needs", 900), ("off_task", 300)])
def test_only_an_off_task_pause_resets_the_interval(
    db: Engine, clock: Clock, kind: str, interval: int
) -> None:
    act(db, runs.start)
    clock.at(minutes=10)
    act(db, runs.pause, kind)
    clock.at(minutes=12)
    # The pause is still open, so it hasn't reset anything yet.
    assert read(db).interval_seconds == 600
    act(db, runs.resume)
    clock.at(minutes=17)

    state = read(db)

    assert (state.on_task_seconds, state.interval_seconds) == (900, interval)
    assert read(db, runs.interval) == interval


def test_the_interval_starts_at_the_last_resetting_pause(
    db: Engine, clock: Clock
) -> None:
    act(db, runs.start)
    for minute, action, args in [
        (10, runs.pause, ("off_task",)),
        (11, runs.resume, ()),
        (15, runs.pause, ("off_task",)),
        (16, runs.resume, ()),
        (18, runs.pause, ("needs",)),
        (25, runs.resume, ()),
    ]:
        clock.at(minutes=minute)
        act(db, action, *args)
    clock.at(minutes=26)

    state = read(db)

    assert state.on_task_seconds == (10 + 4 + 2 + 1) * 60
    assert state.interval_seconds == (2 + 1) * 60


def test_seconds_are_rounded_down_once_over_the_whole_run(
    db: Engine, clock: Clock
) -> None:
    act(db, runs.start)
    clock.at(seconds=1.6)
    act(db, runs.pause, "needs")
    clock.at(seconds=10)
    act(db, runs.resume)
    clock.at(seconds=11.6)

    assert read(db).on_task_seconds == 3


def test_a_clock_set_back_never_gives_a_negative_length(
    db: Engine, clock: Clock
) -> None:
    act(db, runs.start)
    clock.at(minutes=-5)
    assert read(db).on_task_seconds == 0
    paused = act(db, runs.pause, "off_task")
    assert paused.stretch_started_at == T0
    clock.at(minutes=-10)
    act(db, runs.resume)
    pause_id = paused.pause_id
    assert read(db, runs.off_task_pause_seconds, pause_id) == 0
    finished = act(db, runs.stop)

    assert (finished.ended_at, finished.on_task_seconds) == (T0, 0)
    (run,), (pause,) = stored(db)
    assert run["ended_at"] == pause["started_at"] == pause["ended_at"] == T0


@pytest.mark.parametrize("action", [runs.resume, runs.stop])
def test_a_clock_set_back_during_a_pause_ends_it_at_its_start(
    db: Engine, clock: Clock, action: Callable[..., Any]
) -> None:
    act(db, runs.start)
    clock.at(minutes=10)
    act(db, runs.pause, "needs")
    clock.at(minutes=3)
    assert read(db).on_task_seconds == 600

    act(db, action)

    _, (pause,) = stored(db)
    assert pause["ended_at"] == T0 + timedelta(minutes=10)


def test_just_started(db: Engine, clock: Clock) -> None:
    act(db, runs.start)
    assert read(db, runs.just_started) is True
    clock.at(seconds=899)
    assert read(db, runs.just_started) is True
    clock.at(seconds=900)
    assert read(db, runs.just_started) is False


def test_a_paused_or_resumed_run_has_not_just_started(db: Engine, clock: Clock) -> None:
    act(db, runs.start)
    act(db, runs.pause, "needs")
    assert read(db, runs.just_started) is False
    act(db, runs.resume)
    assert read(db, runs.just_started) is False


def test_the_length_of_a_finished_off_task_pause(db: Engine, clock: Clock) -> None:
    act(db, runs.start)
    off_task = act(db, runs.pause, "off_task").pause_id
    clock.at(seconds=90.9)
    assert read(db, runs.off_task_pause_seconds, off_task) is None
    act(db, runs.resume)
    needs = act(db, runs.pause, "needs").pause_id
    clock.at(seconds=200)
    act(db, runs.resume)

    assert read(db, runs.off_task_pause_seconds, off_task) == 90
    assert read(db, runs.off_task_pause_seconds, needs) is None
    assert read(db, runs.off_task_pause_seconds, 999) is None


@pytest.mark.parametrize(
    ("action", "args"),
    [(runs.start, ()), (runs.pause, ("needs",)), (runs.stop, ())],
)
def test_an_action_leaves_the_commit_to_the_caller(
    db: Engine, clock: Clock, action: Callable[..., Any], args: tuple[Any, ...]
) -> None:
    if action is not runs.start:
        act(db, runs.start)
    before = stored(db)

    with Session(db) as session:
        action(session, *args)

    assert stored(db) == before


def test_a_state_read_touches_only_the_open_run(db: Engine, clock: Clock) -> None:
    act(db, runs.start)
    act(db, runs.pause, "off_task")
    act(db, runs.stop)
    act(db, runs.start)
    statements: list[str] = []

    def note(*args: Any) -> None:
        statements.append(args[2])

    event.listen(db, "before_cursor_execute", note)
    state = read(db)
    event.remove(db, "before_cursor_execute", note)

    assert (state.state, state.interval_seconds, state.pause_id) == ("running", 0, None)
    run_read, lapse_read = statements
    assert "work_run.ended_at IS NULL" in run_read
    assert "activity_entry.occurred_at >" in lapse_read


def _setup(db: Engine, clock: Clock, state: str) -> None:
    if state != "idle":
        act(db, runs.start)
    if state == "paused":
        act(db, runs.pause, "needs")
    if state == "flagged":
        clock.at(hours=5)


@pytest.mark.parametrize(
    ("state", "first", "second", "code"),
    [
        ("idle", (runs.start,), (runs.start,), "timer_already_running"),
        (
            "running",
            (runs.pause, "needs"),
            (runs.pause, "off_task"),
            "timer_already_paused",
        ),
        ("paused", (runs.resume,), (runs.resume,), "timer_not_paused"),
        ("running", (runs.stop,), (runs.stop,), "timer_not_running"),
        ("running", (runs.stop,), (runs.pause, "needs"), "timer_not_running"),
        ("flagged", (runs.fix, 10), (runs.fix, 20), "timer_not_running"),
    ],
)
def test_only_one_of_two_racing_actions_wins(
    db: Engine,
    clock: Clock,
    state: str,
    first: tuple[Any, ...],
    second: tuple[Any, ...],
    code: str,
) -> None:
    _setup(db, clock, state)
    outcome: list[Any] = []

    def race() -> None:
        try:
            outcome.append(act(db, *second))
        except Exception as error:
            outcome.append(error)

    with Session(db) as session:
        first[0](session, *first[1:])
        # The first has not committed when the second arrives.
        thread = threading.Thread(target=race)
        thread.start()
        thread.join(0.3)
        assert thread.is_alive()
        session.commit()
    thread.join(10)

    assert not thread.is_alive()
    assert isinstance(outcome[0], TimerRefused), outcome
    assert outcome[0].code == code
    run_rows, pause_rows = stored(db)
    assert len(run_rows) == 1
    assert len(pause_rows) <= 1
