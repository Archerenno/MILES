"""The focus timer's constants, and the arithmetic over a run and its pauses.

Pure functions over rows already read, so that the state and the totals count the
same way. A *stretch* is the time since a run's last start, pause or resume. No
length here is ever negative, whatever the clock did.
"""

from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta

from miles.db.timer import WorkPause, WorkRun

CAP = timedelta(hours=4)
"""A stretch longer than this flags its run, running or paused."""

WARN_AFTER = timedelta(hours=3, minutes=30)
"""A stretch this old is warned about, before ``CAP`` flags its run.

The one place to adjust the point. Keep it below ``CAP``.
"""

FIX_MAX_MINUTES = 240
"""The most of a flagged stretch that a fix can keep."""

INTERVAL_SECONDS = 900
"""The on-task time, 15 minutes, after which a break is due."""

RESETTING_KINDS = frozenset({"off_task"})
"""The kinds of pause after which the interval starts again from zero."""

Span = tuple[datetime, datetime]


def stretch_start(run: WorkRun, pauses: Iterable[WorkPause]) -> datetime:
    """When the run was last started, paused or resumed."""
    instants = [run.started_at]
    for pause in pauses:
        instants.append(pause.started_at)
        if pause.ended_at is not None:
            instants.append(pause.ended_at)
    return max(instants)


def is_flagged(run: WorkRun, pauses: Iterable[WorkPause], now: datetime) -> bool:
    """Whether the run is open and was left going for longer than ``CAP``."""
    return run.ended_at is None and now - stretch_start(run, pauses) > CAP


def seconds_until(
    age: timedelta, run: WorkRun, pauses: Iterable[WorkPause], now: datetime
) -> float:
    """Seconds until the current stretch is ``age`` old. Negative once it is older."""
    return (stretch_start(run, pauses) + age - now).total_seconds()


def without(spans: Iterable[Span], cuts: Iterable[Span]) -> list[Span]:
    """What is left of the spans outside the cuts. The cuts can overlap."""
    ordered = sorted(cuts)
    left: list[Span] = []
    for start, end in spans:
        cursor = start
        for first, last in ordered:
            if last <= cursor or first >= end:
                continue
            if first > cursor:
                left.append((cursor, first))
            cursor = last
        if end > cursor:
            left.append((cursor, end))
    return left


def on_task_spans(
    run: WorkRun,
    pauses: Sequence[WorkPause],
    until: datetime,
    lapses: Sequence[Span] = (),
) -> list[Span]:
    """The parts of the run outside its pauses and the lapses, in order.

    A finished run ends at its own end, and an open one at ``until``.
    """
    end = until if run.ended_at is None else run.ended_at
    spans: list[Span] = []
    cursor = run.started_at
    for pause in sorted(pauses, key=lambda p: p.started_at):
        stop = min(pause.started_at, end)
        if stop > cursor:
            spans.append((cursor, stop))
        cursor = max(cursor, end if pause.ended_at is None else pause.ended_at)
    if end > cursor:
        spans.append((cursor, end))
    return without(spans, lapses)


def on_task_seconds(
    run: WorkRun,
    pauses: Sequence[WorkPause],
    until: datetime,
    lapses: Sequence[Span] = (),
) -> int:
    """Whole seconds on task: the run's length minus its pauses and lapses."""
    return whole_seconds(on_task_spans(run, pauses, until, lapses))


def interval_seconds(
    run: WorkRun,
    pauses: Sequence[WorkPause],
    until: datetime,
    lapses: Sequence[Span] = (),
) -> int:
    """Whole seconds on task since the last lapse or finished pause that resets."""
    resets = [
        pause.ended_at
        for pause in pauses
        if pause.kind in RESETTING_KINDS and pause.ended_at is not None
    ]
    resets += [end for _, end in lapses]
    since = max(resets, default=run.started_at)
    return whole_seconds(
        (start, end)
        for start, end in on_task_spans(run, pauses, until, lapses)
        if start >= since
    )


def whole_seconds(spans: Iterable[Span]) -> int:
    """The spans' total length, rounded down to whole seconds."""
    total = sum((end - start for start, end in spans), timedelta())
    return total // timedelta(seconds=1)
