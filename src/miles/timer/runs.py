"""The run lifecycle: start, pause, resume, stop and fix, and the state they give.

Every function takes the caller's session. An action sends its changes but never
commits: the caller does, and rolls back (or closes the session) after a refusal.
An action holds SQLite's write lock from before it reads until then, so of two
racing requests the second sees what the first did.

"Now" is always the server's clock, ``base.utc_now()``.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlmodel import Session, col, select

from miles.db import base
from miles.db.timer import PAUSE_KINDS, WorkPause, WorkRun
from miles.timer import rules
from miles.timer.errors import (
    CODE_ALREADY_PAUSED,
    CODE_ALREADY_RUNNING,
    CODE_NEEDS_FIX,
    CODE_NOT_FLAGGED,
    CODE_NOT_PAUSED,
    CODE_NOT_RUNNING,
    InvalidTimerValue,
    TimerRefused,
)
from miles.timer.lapses import lapse_spans

IDLE = "idle"
RUNNING = "running"
PAUSED = "paused"
FLAGGED = "flagged"


@dataclass(frozen=True)
class TimerState:
    """The timer as at ``as_of``. Everything else is ``None`` when idle.

    A flagged run's seconds are those up to the start of the stretch that was
    left going. ``pause_id`` and ``pause_kind`` are those of an open pause.

    ``warn_in_seconds`` and ``flag_in_seconds`` count from ``as_of``, for a
    running or paused run only. The warning is due from 0; the run is flagged
    only below 0.
    """

    state: str
    as_of: datetime
    run_id: int | None = None
    started_at: datetime | None = None
    pause_id: int | None = None
    pause_kind: str | None = None
    stretch_started_at: datetime | None = None
    on_task_seconds: int | None = None
    interval_seconds: int | None = None
    warn_in_seconds: float | None = None
    flag_in_seconds: float | None = None


@dataclass(frozen=True)
class FinishedRun:
    """A run that a stop or a fix has just closed."""

    run_id: int
    started_at: datetime
    ended_at: datetime
    on_task_seconds: int


@dataclass
class _Open:
    """The open run and its pauses."""

    run: WorkRun
    pauses: list[WorkPause]

    @property
    def pause(self) -> WorkPause | None:
        return next((p for p in self.pauses if p.ended_at is None), None)


def read_state(session: Session) -> TimerState:
    """The state now. Reads only the open run, its pauses and the lapses in it."""
    return _state(session, _load_open(session), base.utc_now())


def start(session: Session) -> TimerState:
    """Start a new run. Only when idle."""
    current, now = lock_open(session)
    if current is not None:
        flagged = rules.is_flagged(current.run, current.pauses, now)
        raise TimerRefused(CODE_NEEDS_FIX if flagged else CODE_ALREADY_RUNNING)
    run = WorkRun(created_at=now, updated_at=now, started_at=now)
    session.add(run)
    session.flush()
    return _state(session, _Open(run, []), now)


def pause(session: Session, kind: str) -> TimerState:
    """Pause a running run. ``kind`` is ``needs`` or ``off_task``."""
    if kind not in PAUSE_KINDS:
        raise InvalidTimerValue("The pause kind must be one of the known kinds.")
    current, now = _lock_unflagged(session)
    if current.pause is not None:
        raise TimerRefused(CODE_ALREADY_PAUSED)
    assert current.run.id is not None
    opened = WorkPause(
        created_at=now,
        updated_at=now,
        run_id=current.run.id,
        kind=kind,
        started_at=_not_before_stretch(current, now),
    )
    session.add(opened)
    session.flush()
    current.pauses.append(opened)
    return _state(session, current, now)


def resume(session: Session) -> TimerState:
    """End the open pause. Only when paused."""
    current, now = _lock_unflagged(session)
    open_pause = current.pause
    if open_pause is None:
        raise TimerRefused(CODE_NOT_PAUSED)
    open_pause.ended_at = _not_before_stretch(current, now)
    session.flush()
    return _state(session, current, now)


def stop(session: Session) -> FinishedRun:
    """End the run, and its open pause if there is one. Not when flagged."""
    current, now = _lock_unflagged(session)
    return _finish(session, current, _not_before_stretch(current, now), "stopped")


def fix(session: Session, minutes: int = 0) -> FinishedRun:
    """End a flagged run, keeping ``minutes`` of the stretch that was left going."""
    if type(minutes) is not int or not 0 <= minutes <= rules.FIX_MAX_MINUTES:
        raise InvalidTimerValue(
            f"The minutes must be a whole number from 0 to {rules.FIX_MAX_MINUTES}."
        )
    current, now = lock_open(session)
    if current is None:
        raise TimerRefused(CODE_NOT_RUNNING)
    if not rules.is_flagged(current.run, current.pauses, now):
        raise TimerRefused(CODE_NOT_FLAGGED)
    end = rules.stretch_start(current.run, current.pauses) + timedelta(minutes=minutes)
    return _finish(session, current, end, "fixed")


def interval(session: Session) -> int | None:
    """On-task seconds since the interval last reset (for #122).

    ``None`` when idle or flagged: no block is under way.
    """
    state = read_state(session)
    return None if state.state == FLAGGED else state.interval_seconds


def just_started(session: Session) -> bool:
    """Whether a new work block has just started (for #122).

    True while a run is running, has never been paused or had a lapse and is under
    its first ``INTERVAL_SECONDS``.
    """
    current = _load_open(session)
    if current is None or current.pauses:
        return False
    if lapse_spans(session, current.run.started_at):
        return False
    state = _state(session, current, base.utc_now())
    return state.state == RUNNING and state.on_task_seconds < rules.INTERVAL_SECONDS


def off_task_pause_seconds(session: Session, pause_id: int) -> int | None:
    """The length of a finished off-task pause (for #122).

    ``None`` for an unknown id, a pause still open or another kind.
    """
    found = session.get(WorkPause, pause_id, populate_existing=True)
    if found is None or found.kind != "off_task" or found.ended_at is None:
        return None
    return rules.whole_seconds([(found.started_at, found.ended_at)])


def _load_open(session: Session) -> _Open | None:
    # One statement, so another write can't land between the run and its pauses.
    rows = session.exec(
        select(WorkRun, WorkPause)
        .outerjoin(WorkPause, col(WorkPause.run_id) == col(WorkRun.id))
        .where(col(WorkRun.ended_at).is_(None))
        .order_by(col(WorkPause.id))
        .execution_options(populate_existing=True)
    ).all()
    if not rows:
        return None
    return _Open(rows[0][0], [pause for _, pause in rows if pause is not None])


def lock_open(session: Session) -> tuple[_Open | None, datetime]:
    """Take the write lock, then read the open run and the time."""
    # Changes nothing. SQLite takes the write lock even when no row matches.
    session.exec(
        update(WorkRun)
        .where(col(WorkRun.ended_at).is_(None))
        .values(updated_at=col(WorkRun.updated_at))
        .execution_options(synchronize_session=False)
    )
    current = _load_open(session)
    return current, base.utc_now()


def _lock_unflagged(session: Session) -> tuple[_Open, datetime]:
    """:func:`lock_open` for an action that needs an open run that isn't flagged."""
    current, now = lock_open(session)
    if current is None:
        raise TimerRefused(CODE_NOT_RUNNING)
    if rules.is_flagged(current.run, current.pauses, now):
        raise TimerRefused(CODE_NEEDS_FIX)
    return current, now


def _not_before_stretch(current: _Open, now: datetime) -> datetime:
    """``now``, unless the clock went back past the start of the stretch."""
    return max(now, rules.stretch_start(current.run, current.pauses))


def _finish(
    session: Session, current: _Open, end: datetime, end_kind: str
) -> FinishedRun:
    open_pause = current.pause
    if open_pause is not None:
        open_pause.ended_at = end
    current.run.ended_at = end
    current.run.end_kind = end_kind
    session.flush()
    assert current.run.id is not None
    return FinishedRun(
        run_id=current.run.id,
        started_at=current.run.started_at,
        ended_at=end,
        on_task_seconds=rules.on_task_seconds(current.run, current.pauses, end),
    )


def _state(session: Session, current: _Open | None, now: datetime) -> TimerState:
    if current is None:
        return TimerState(state=IDLE, as_of=now)
    run, pauses, open_pause = current.run, current.pauses, current.pause
    stretch = rules.stretch_start(run, pauses)
    # Read here, not with the run: a stop or a fix must not depend on the history.
    lapses = lapse_spans(session, run.started_at)
    warn_in = flag_in = None
    if rules.is_flagged(run, pauses, now):
        name, until = FLAGGED, stretch
    else:
        name = RUNNING if open_pause is None else PAUSED
        until = _not_before_stretch(current, now)
        warn_in = rules.seconds_until(rules.WARN_AFTER, run, pauses, now)
        flag_in = rules.seconds_until(rules.CAP, run, pauses, now)
    return TimerState(
        state=name,
        as_of=now,
        run_id=run.id,
        started_at=run.started_at,
        pause_id=None if open_pause is None else open_pause.id,
        pause_kind=None if open_pause is None else open_pause.kind,
        stretch_started_at=stretch,
        on_task_seconds=rules.on_task_seconds(run, pauses, until, lapses),
        interval_seconds=rules.interval_seconds(run, pauses, until, lapses),
        warn_in_seconds=warn_in,
        flag_in_seconds=flag_in,
    )
