"""Work blocks the owner adds or corrects by hand.

A block added here is an ordinary finished run, with its off-task time as
off-task pauses, so the totals need no rule of their own. Both writes take the
timer's write lock before they read, send their changes and never commit.

A block's off-task time is its off-task pauses plus the logged lapses inside it,
each instant once, and not the lapses during a need pause. The number the owner
types is that whole time, so a logged lapse is never counted twice.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo

from sqlmodel import Session, col, select

from miles.db.timer import WorkPause, WorkRun
from miles.timer import rules, runs
from miles.timer.lapses import lapse_spans
from miles.timer.localday import instant, local_day

MAX_MINUTES = 24 * 60
"""The longest block that can be entered."""

FIRST_DAY = date(2000, 1, 1)
"""An earlier day is taken for a mistyped year."""

RECENT = 20
"""How many finished blocks can be picked for a correction."""

_LENGTH = f"A block must be from 1 to {MAX_MINUTES} minutes long."
_FUTURE = "The block would end in the future. Check the end and the length."
_TOO_MUCH_OFF = "The off-task time is longer than the block has room for."


class InvalidBlock(ValueError):
    """A block that can't be stored. The message is fixed text with no value."""


class BlockNotFound(LookupError):
    """There is no finished block with the given id."""


@dataclass(frozen=True)
class Moment:
    """A local day and time, as the owner types it."""

    day: date
    time: time


@dataclass(frozen=True)
class Block:
    """One finished block. Lapses are off its on-task time."""

    id: int
    started_at: datetime
    ended_at: datetime
    on_task_seconds: int
    off_task_seconds: int
    by_hand: bool


@dataclass(frozen=True)
class Stored:
    """What a write left stored. ``recorded_seconds`` is for its history entry.

    It is the length less the pauses, as a stop records it.
    """

    run_id: int
    started_at: datetime
    recorded_seconds: int
    changed: bool


def recent_blocks(session: Session) -> list[Block]:
    """The finished blocks that ended last, the latest first."""
    found = session.exec(
        select(WorkRun)
        .where(col(WorkRun.ended_at).is_not(None))
        .order_by(col(WorkRun.ended_at).desc(), col(WorkRun.id).desc())
        .limit(RECENT)
    ).all()
    if not found:
        return []
    pauses = session.exec(
        select(WorkPause).where(col(WorkPause.run_id).in_([run.id for run in found]))
    ).all()
    lapses = lapse_spans(session, min(run.started_at for run in found))
    blocks = []
    for run in found:
        assert run.id is not None and run.ended_at is not None
        own = [p for p in pauses if p.run_id == run.id]
        span = (run.started_at, run.ended_at)
        needs = _clipped(own, "needs", span)
        off = _clipped(own, "off_task", span)
        logged = _logged(span, needs, lapses)
        blocks.append(
            Block(
                id=run.id,
                started_at=run.started_at,
                ended_at=run.ended_at,
                on_task_seconds=rules.on_task_seconds(run, own, run.ended_at, lapses),
                off_task_seconds=rules.whole_seconds(
                    [*rules.without(off, lapses), *logged]
                ),
                by_hand=run.by_hand_at is not None,
            )
        )
    return blocks


def add_block(
    session: Session,
    minutes: int,
    *,
    off_task_minutes: int = 0,
    day: date | None = None,
    end: time | None = None,
    zone: tzinfo | None = None,
) -> Stored:
    """Store a finished block of ``minutes``. The caller commits.

    With no ``day`` and no ``end`` it ends now. An ``end`` alone is today's.
    """
    if not 1 <= minutes <= MAX_MINUTES:
        raise InvalidBlock(_LENGTH)
    _check_off(off_task_minutes, timedelta(minutes=minutes))
    _, now = runs.lock_open(session)
    today = local_day(now, zone)
    if end is None:
        if day is not None and day != today:
            raise InvalidBlock("Give the time the block ended on that day.")
        ended_at = now
    else:
        ended_at = _instant(Moment(day or today, end), today, zone)
    span = (ended_at - timedelta(minutes=minutes), ended_at)
    if ended_at > now:
        raise InvalidBlock(_FUTURE)
    _check_overlap(session, span, None)

    lapses = lapse_spans(session, span[0])
    logged = _length(_logged(span, [], lapses))
    target = max(timedelta(minutes=off_task_minutes) - logged, timedelta())
    off = _fill(span, lapses, target)
    run = WorkRun(
        created_at=now,
        updated_at=now,
        started_at=span[0],
        ended_at=ended_at,
        end_kind="stopped",
        by_hand_at=now,
    )
    session.add(run)
    session.flush()
    assert run.id is not None
    session.add_all(_pause(run.id, "off_task", s, now) for s in off)
    session.flush()
    return Stored(
        run_id=run.id,
        started_at=span[0],
        recorded_seconds=rules.whole_seconds(rules.without([span], off)),
        changed=True,
    )


def correct_block(
    session: Session,
    run_id: int,
    *,
    start: Moment | None = None,
    end: Moment | None = None,
    off_task_minutes: int | None = None,
    zone: tzinfo | None = None,
) -> Stored:
    """Change a finished block. ``None`` leaves that part as it is.

    With no ``off_task_minutes``, the block keeps its own off-task pause time,
    moved to its end where the new times cut through it. The caller commits.
    """
    _, now = runs.lock_open(session)
    run = session.get(WorkRun, run_id, populate_existing=True)
    if run is None or run.ended_at is None:
        raise BlockNotFound()
    pauses = list(
        session.exec(select(WorkPause).where(col(WorkPause.run_id) == run_id)).all()
    )
    old = (run.started_at, run.ended_at)
    today = local_day(now, zone)
    span = (
        old[0] if start is None else _instant(start, today, zone),
        old[1] if end is None else _instant(end, today, zone),
    )
    # Only a changed time is checked: runs can already overlap if the clock was
    # set back, and their off-task minutes must still be correctable.
    if span != old:
        if (
            not timedelta(minutes=1)
            <= span[1] - span[0]
            <= timedelta(minutes=MAX_MINUTES)
        ):
            raise InvalidBlock(_LENGTH)
        if span[1] != old[1] and span[1] > now:
            raise InvalidBlock(_FUTURE)
        _check_overlap(session, span, run_id)

    lapses = lapse_spans(session, min(old[0], span[0]))
    needs = _clipped(pauses, "needs", span)
    kept = _clipped(pauses, "off_task", span)
    if off_task_minutes is None:
        # What the pauses themselves added before, apart from the lapses.
        target = _length(rules.without(_clipped(pauses, "off_task", old), lapses))
    else:
        _check_off(off_task_minutes, span[1] - span[0])
        logged = _length(_logged(span, needs, lapses))
        asked = timedelta(minutes=off_task_minutes)
        # Less than a minute over is the rounding of the number the owner was shown.
        if logged - asked >= timedelta(minutes=1):
            raise InvalidBlock(
                "Lapses logged in this block already take more off-task time than that."
            )
        target = max(asked - logged, timedelta())
    own = rules.without(kept, lapses)
    have = _length(own)
    if have > target:
        off = _first(own, target)
    else:
        off = kept + _fill(span, [*needs, *kept, *lapses], target - have)

    wanted = sorted(
        [("needs", *s) for s in needs] + [("off_task", *s) for s in off],
        key=lambda p: p[1],
    )
    stored = sorted(
        [(p.kind, p.started_at, p.ended_at) for p in pauses], key=lambda p: p[1]
    )
    changed = span != old or wanted != stored
    if changed:
        run.started_at, run.ended_at = span
        run.by_hand_at = now
        if wanted != stored:
            for pause in pauses:
                session.delete(pause)
            session.add_all(_pause(run_id, k, (a, b), now) for k, a, b in wanted)
        session.flush()
    return Stored(
        run_id=run_id,
        started_at=span[0],
        recorded_seconds=rules.whole_seconds(rules.without([span], [*needs, *off])),
        changed=changed,
    )


def _instant(moment: Moment, today: date, zone: tzinfo | None) -> datetime:
    # Checked before the conversion, which a day far away would fail.
    if moment.day > today:
        raise InvalidBlock(_FUTURE)
    if moment.day < FIRST_DAY:
        raise InvalidBlock("The day is too far back. Check the year.")
    return instant(moment.day, moment.time, zone)


def _check_off(minutes: int, length: timedelta) -> None:
    if minutes < 0:
        raise InvalidBlock("The off-task minutes can't be below 0.")
    # Compared as numbers: a huge one would not fit a timedelta.
    if minutes > length // timedelta(minutes=1):
        raise InvalidBlock(_TOO_MUCH_OFF)


def _check_overlap(session: Session, span: rules.Span, own_id: int | None) -> None:
    """Refuse a span that shares time with another run. The open one has no end."""
    query = select(WorkRun).where(
        col(WorkRun.started_at) < span[1],
        col(WorkRun.ended_at).is_(None) | (col(WorkRun.ended_at) > span[0]),
    )
    if own_id is not None:
        query = query.where(col(WorkRun.id) != own_id)
    found = session.exec(query).all()
    if any(run.ended_at is None for run in found):
        raise InvalidBlock("The block overlaps the one the timer has open.")
    if found:
        raise InvalidBlock("The block overlaps another block.")


def _clipped(
    pauses: Iterable[WorkPause], kind: str, span: rules.Span
) -> list[rules.Span]:
    """The parts of the pauses of ``kind`` that lie inside ``span``, in order."""
    found = []
    for pause in pauses:
        if pause.kind != kind:
            continue
        # A finished run has no open pause.
        assert pause.ended_at is not None
        first = max(pause.started_at, span[0])
        last = min(pause.ended_at, span[1])
        if first < last:
            found.append((first, last))
    return sorted(found)


def _logged(
    span: rules.Span, needs: list[rules.Span], lapses: list[rules.Span]
) -> list[rules.Span]:
    """The lapse time inside ``span`` and outside the need pauses."""
    room = rules.without([span], needs)
    return rules.without(room, rules.without(room, lapses))


def _length(spans: Iterable[rules.Span]) -> timedelta:
    return sum((end - start for start, end in spans), timedelta())


def _first(spans: list[rules.Span], length: timedelta) -> list[rules.Span]:
    """The earliest ``length`` of the spans."""
    kept = []
    for start, end in spans:
        if length <= timedelta():
            break
        take = min(end - start, length)
        kept.append((start, start + take))
        length -= take
    return kept


def _fill(
    span: rules.Span, taken: list[rules.Span], length: timedelta
) -> list[rules.Span]:
    """``length`` of the free time in ``span``, as late in it as it can be."""
    found = []
    for start, end in reversed(rules.without([span], taken)):
        if length <= timedelta():
            break
        take = min(end - start, length)
        found.append((end - take, end))
        length -= take
    if length > timedelta():
        raise InvalidBlock(_TOO_MUCH_OFF)
    return found[::-1]


def _pause(run_id: int, kind: str, span: rules.Span, now: datetime) -> WorkPause:
    return WorkPause(
        created_at=now,
        updated_at=now,
        run_id=run_id,
        kind=kind,
        started_at=span[0],
        ended_at=span[1],
    )
