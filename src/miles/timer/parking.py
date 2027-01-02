"""Parking a task and the flow block: what is allowed, its price and what comes back.

Every rule is here, with no route or UI code, so that the rules engine (#7) can
take them over. The numbers come from ``Settings``, which the caller passes in.
Days are the computer's local ones.

What has come back is worked out from the stored runs when something asks, so
nothing runs on a timer. Returned tasks get their on-task time one after another,
oldest first, counted from the first start of the timer on a day after the park
until that day ends.

Every function takes SQLite's write lock before it reads, sends its changes and
never commits. The caller commits, or rolls back after a refusal. A park's name
and reason are personal: nothing here logs them or puts them in an error.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo

from sqlalchemy import func, update
from sqlmodel import Session, col, select

from miles.config import Settings
from miles.db import base
from miles.db.parking import CHANGES, NAME_MAX, REASON_MAX, FlowBlock, Park
from miles.db.timer import WorkPause, WorkRun
from miles.timer import localday, rules, runs
from miles.timer.lapses import lapse_spans

CODE_NEEDS_CHANGE = "park_needs_change"
CODE_UNKNOWN_TASK = "park_unknown_task"
CODE_FLOW_LIMIT = "flow_limit_reached"
CODE_FLOW_RUNNING = "flow_already_running"
CODE_TIMER_NEEDS_FIX = "timer_needs_fix"

DROPPED = "dropped"

_NOTHING = timedelta()


class ParkingRefused(Exception):
    """The rules don't allow it. ``code`` says why."""

    def __init__(self, code: str) -> None:
        super().__init__(f"parking refused the action: {code}")
        self.code = code


class InvalidParkValue(ValueError):
    """A name, reason or change that isn't accepted.

    ``field`` names it, and the message is fixed text that never holds the value.
    """

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


@dataclass(frozen=True)
class Returned:
    """A park that has just been marked as returned."""

    park_id: int
    returned_at: datetime
    seconds: int


@dataclass(frozen=True)
class Waiting:
    """A task that is back today and hasn't had its time yet."""

    park_id: int
    name: str
    reason: str
    remaining_seconds: float


@dataclass(frozen=True)
class Flow:
    """The flow block of the open run. ``remaining_seconds`` is 0 once it is over."""

    block_id: int
    remaining_seconds: float
    counting: bool


@dataclass(frozen=True)
class Status:
    debt_seconds: int
    price_seconds: int
    """What the next park will cost."""
    tasks: list[str]
    """Every task parked before and not dropped since, last parked first."""
    waiting: list[Waiting]
    """In the order they get their time."""
    counting: bool
    """Whether the first waiting task's time is running now."""
    flow: Flow | None
    flow_refusal: str | None
    """Why a flow block can't be started now, or ``None`` if it can."""


@dataclass(frozen=True)
class Parked:
    """What :func:`park` did."""

    park_id: int
    """The new park, or the last one of a dropped task."""
    dropped: bool
    returned: list[Returned]


def name_key(name: str) -> str:
    """The name as compared: two parks are one task when these are equal."""
    return name.strip().casefold()


def read_status(
    session: Session, settings: Settings, *, zone: tzinfo | None
) -> tuple[Status, list[Returned]]:
    """Mark what has come back since the last look, then say how everything stands."""
    now = _lock(session)
    today = localday.local_day(now, zone)
    returned, waiting, counting = _settle(session, settings, now, zone)
    state = runs.read_state(session)
    status = Status(
        debt_seconds=session.exec(select(func.sum(col(Park.price_seconds)))).one() or 0,
        price_seconds=settings.park_price_minutes * 60,
        tasks=_known_tasks(session),
        waiting=waiting,
        counting=counting,
        flow=_flow(session, state, now),
        flow_refusal=_flow_refusal(session, settings, state, today, now),
    )
    return status, returned


def park(
    session: Session,
    settings: Settings,
    name: str,
    reason: str,
    change: str | None = None,
    *,
    zone: tzinfo | None,
) -> Parked:
    """Park the task ``name``, or drop it. The timer is left as it is.

    A task parked before needs ``change``. ``dropped`` stores no new park and
    costs nothing: the task just stops coming back.
    """
    name, reason = name.strip(), reason.strip()
    if not 1 <= len(name) <= NAME_MAX:
        raise InvalidParkValue("name", f"Give a name of at most {NAME_MAX} characters.")
    if change is not None and change not in CHANGES:
        raise InvalidParkValue("change", "The change must be one of the known ones.")
    if change != DROPPED and (len(reason.split()) != 1 or len(reason) > REASON_MAX):
        raise InvalidParkValue(
            "reason", f"Give one word of at most {REASON_MAX} characters."
        )
    now = _lock(session)
    # First, so that time already earned counts before anything is closed.
    returned, _, _ = _settle(session, settings, now, zone)
    key = name_key(name)
    earlier = session.exec(
        select(Park).where(col(Park.name_key) == key).order_by(col(Park.id))
    ).all()
    # A dropped task is still the same task.
    if earlier and change is None:
        raise ParkingRefused(CODE_NEEDS_CHANGE)
    if not earlier and change == DROPPED:
        raise ParkingRefused(CODE_UNKNOWN_TASK)
    closed_as = DROPPED if change == DROPPED else "replaced"
    for old in earlier:
        if old.returned_at is None and old.closed_at is None:
            old.closed_at, old.closed_as = now, closed_as
    if change == DROPPED:
        last = earlier[-1]
        # Also when it had already come back, so that it isn't offered again.
        if last.closed_at is None:
            last.closed_at = now
        last.closed_as = DROPPED
        session.flush()
        assert last.id is not None
        return Parked(last.id, True, returned)
    added = Park(
        name=name,
        name_key=key,
        reason=reason,
        change=change if earlier else None,
        price_seconds=settings.park_price_minutes * 60,
        parked_at=now,
        parked_day=localday.local_day(now, zone),
    )
    session.add(added)
    session.flush()
    assert added.id is not None
    return Parked(added.id, False, returned)


def start_flow_block(
    session: Session, settings: Settings, *, zone: tzinfo | None
) -> tuple[runs.TimerState, int]:
    """Start a flow block, and the timer if it is idle. Gives the block's id."""
    now = _lock(session)
    today = localday.local_day(now, zone)
    state = runs.read_state(session)
    refusal = _flow_refusal(session, settings, state, today, now)
    if refusal is not None:
        raise ParkingRefused(refusal)
    if state.state == runs.IDLE:
        state = runs.start(session)
        assert state.started_at is not None
        now = state.started_at
    assert state.run_id is not None
    block = FlowBlock(
        day=today,
        run_id=state.run_id,
        started_at=now,
        length_seconds=settings.flow_block_minutes * 60,
    )
    session.add(block)
    session.flush()
    assert block.id is not None
    return state, block.id


def _lock(session: Session) -> datetime:
    """Take the write lock, then read the time."""
    # Changes nothing. SQLite takes the write lock even when no row matches.
    session.exec(
        update(Park)
        .where(col(Park.id).is_(None))
        .values(updated_at=col(Park.updated_at))
        .execution_options(synchronize_session=False)
    )
    return base.utc_now()


def _known_tasks(session: Session) -> list[str]:
    latest: dict[str, Park] = {}
    for found in session.exec(select(Park).order_by(col(Park.id))).all():
        latest.pop(found.name_key, None)
        latest[found.name_key] = found
    return [p.name for p in reversed(latest.values()) if p.closed_as != DROPPED]


def _spans(
    session: Session, since: datetime, now: datetime
) -> list[tuple[WorkRun, list[rules.Span]]]:
    """Each run started since ``since``, with its on-task spans.

    As in the timer's totals, neither the stretch that flagged a run nor a
    lapse's time is on task.
    """
    rows = session.exec(
        select(WorkRun, WorkPause)
        .outerjoin(WorkPause, col(WorkPause.run_id) == col(WorkRun.id))
        .where(col(WorkRun.started_at) >= since)
        .order_by(col(WorkRun.started_at), col(WorkRun.id), col(WorkPause.id))
        .execution_options(populate_existing=True)
    ).all()
    found: dict[int, tuple[WorkRun, list[WorkPause]]] = {}
    for run, pause in rows:
        assert run.id is not None
        _, pauses = found.setdefault(run.id, (run, []))
        if pause is not None:
            pauses.append(pause)
    lapses = lapse_spans(session, since)
    result = []
    for run, pauses in found.values():
        until = now
        if rules.is_flagged(run, pauses, now):
            until = rules.stretch_start(run, pauses)
        result.append((run, rules.on_task_spans(run, pauses, until, lapses)))
    return result


def _time_by(spans: Sequence[rules.Span], instant: datetime) -> timedelta:
    """The on-task time before ``instant``."""
    return sum((max(min(e, instant) - s, _NOTHING) for s, e in spans), _NOTHING)


def _reached(spans: Sequence[rules.Span], amount: timedelta) -> datetime | None:
    """The instant at which the on-task time reaches ``amount``, or ``None``."""
    for start, end in spans:
        if end - start >= amount:
            return start + amount
        amount -= end - start
    return None


def _settle(
    session: Session, settings: Settings, now: datetime, zone: tzinfo | None
) -> tuple[list[Returned], list[Waiting], bool]:
    """Mark what has had its time, and say what of today's is still waiting.

    Goes through every day since the oldest park still out, because its time may
    have passed while nothing was looking.
    """
    out = session.exec(
        select(Park)
        .where(col(Park.returned_at).is_(None), col(Park.closed_at).is_(None))
        .order_by(col(Park.parked_at), col(Park.id))
        .execution_options(populate_existing=True)
    ).all()
    if not out:
        return [], [], False
    today = localday.local_day(now, zone)
    first = min(p.parked_day for p in out) + timedelta(days=1)
    # Those that came back or were closed since then took their turn on their day.
    parks = session.exec(
        select(Park)
        .where(
            (col(Park.returned_day).is_(None)) | (col(Park.returned_day) >= first),
        )
        .order_by(col(Park.parked_at), col(Park.id))
    ).all()
    days: dict[date, list[tuple[WorkRun, list[rules.Span]]]] = {}
    for run, spans in _spans(session, localday.midnight(first, zone), now):
        days.setdefault(localday.local_day(run.started_at, zone), []).append(
            (run, spans)
        )
    length = timedelta(minutes=settings.park_return_minutes)
    returned: list[Returned] = []
    waiting: list[Waiting] = []
    counting = False
    for day, of_day in sorted(days.items()):
        ends = localday.midnight(day + timedelta(days=1), zone)
        spans = [
            (start, min(end, ends))
            for _, run_spans in of_day
            for start, end in run_spans
            if start < ends
        ]
        total = _time_by(spans, ends)
        used = _NOTHING
        for found in parks:
            if found.parked_day >= day:
                continue
            if found.returned_day is not None and found.returned_day < day:
                continue
            if found.returned_at is not None:
                # It takes only the time that still exists up to its return, one
                # turn at most. A fix may since have removed some or all of it.
                had = _time_by(spans, found.returned_at)
                used = max(used, min(used + length, had))
                continue
            if found.closed_at is not None:
                closed_by = _time_by(spans, found.closed_at)
                if closed_by < used + length:
                    # It had only the time up to when it was closed.
                    used = max(used, closed_by)
                    continue
            used += length
            # A closed park takes its turn but never returns, even if a fixed run
            # or a shorter return time now says it had all of it.
            if found.closed_at is not None:
                continue
            at = _reached(spans, used)
            if at is not None:
                found.returned_at, found.returned_day = at, day
                assert found.id is not None
                returned.append(Returned(found.id, at, length // timedelta(seconds=1)))
            elif day == today:
                assert found.id is not None
                left = min(used - total, length)
                waiting.append(
                    Waiting(found.id, found.name, found.reason, left.total_seconds())
                )
        if day == today and waiting:
            state = runs.read_state(session)
            counting = state.state == runs.RUNNING and state.run_id in {
                run.id for run, _ in of_day
            }
    session.flush()
    return returned, waiting, counting


def _flow_left(session: Session, block: FlowBlock, now: datetime) -> timedelta:
    """What is left of a block whose run is open and unflagged."""
    run = session.get(WorkRun, block.run_id)
    assert run is not None
    pauses = session.exec(
        select(WorkPause).where(col(WorkPause.run_id) == run.id)
    ).all()
    lapses = lapse_spans(session, run.started_at)
    spans = rules.on_task_spans(run, pauses, now, lapses)
    done = _time_by(spans, now) - _time_by(spans, block.started_at)
    return max(timedelta(seconds=block.length_seconds) - done, _NOTHING)


def _flow(session: Session, state: runs.TimerState, now: datetime) -> Flow | None:
    if state.state not in (runs.RUNNING, runs.PAUSED):
        return None
    block = session.exec(
        select(FlowBlock)
        .where(col(FlowBlock.run_id) == state.run_id)
        .order_by(col(FlowBlock.id).desc())
    ).first()
    if block is None:
        return None
    left = _flow_left(session, block, now)
    assert block.id is not None
    return Flow(
        block.id,
        left.total_seconds(),
        state.state == runs.RUNNING and left > _NOTHING,
    )


def _flow_refusal(
    session: Session,
    settings: Settings,
    state: runs.TimerState,
    today: date,
    now: datetime,
) -> str | None:
    if state.state == runs.FLAGGED:
        return CODE_TIMER_NEEDS_FIX
    current = _flow(session, state, now)
    if current is not None and current.remaining_seconds > 0:
        return CODE_FLOW_RUNNING
    had = session.exec(
        select(func.count()).select_from(FlowBlock).where(col(FlowBlock.day) == today)
    ).one()
    return CODE_FLOW_LIMIT if had >= settings.flow_blocks_per_day else None
