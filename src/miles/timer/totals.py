"""The productive hours: on-task and off-task time by local day.

Worked out from the stored runs, pauses, days off and lapses each time it is
asked for. Only the lapses come from the activity history. Time is cut at the UTC
instants of local midnights, so a day can last 23 or 25 hours.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo

from sqlalchemy import or_
from sqlmodel import Session, col, select

from miles.db import base
from miles.db.timer import DayOff, WorkPause, WorkRun
from miles.timer import rules
from miles.timer.lapses import lapse_spans
from miles.timer.localday import local_day, midnight


@dataclass(frozen=True)
class HoursSummary:
    """The totals for ``day`` and for its week, which starts on ``week_start``.

    ``working_days`` counts the days from ``week_start`` to the day before
    ``day`` that aren't days off. ``average_seconds`` is the on-task time on them
    divided by that number, and ``None`` when there are none. ``flagged`` says
    that the open run is flagged, and so is in none of the figures.
    """

    day: date
    week_start: date
    today_seconds: int
    week_seconds: int
    working_days: int
    average_seconds: int | None
    off_task_today_seconds: int
    flagged: bool


def read_hours(session: Session, *, zone: tzinfo | None = None) -> HoursSummary:
    """The hours as at now. Reads the runs of one week only."""
    now = base.utc_now()
    today = local_day(now, zone)
    week_start = today - timedelta(days=today.weekday())
    days = [week_start + timedelta(days=n) for n in range(today.weekday() + 1)]
    edges = [midnight(day, zone) for day in [*days, today + timedelta(days=1)]]
    bounds = dict(zip(days, zip(edges[:-1], edges[1:], strict=True), strict=True))

    on_task: list[rules.Span] = []
    off_task: list[rules.Span] = []
    needs: list[rules.Span] = []
    lapses = lapse_spans(session, edges[0])
    flagged = False
    for run, pauses in _runs_since(session, edges[0]):
        if rules.is_flagged(run, pauses, now):
            flagged = True
            continue
        # As in the state read: a clock set back must not cut an earlier stretch.
        until = max(now, rules.stretch_start(run, pauses))
        on_task += rules.on_task_spans(run, pauses, until)
        for p in pauses:
            span = (p.started_at, until if p.ended_at is None else p.ended_at)
            (off_task if p.kind == "off_task" else needs).append(span)

    # Cut after merging, so a run that overlaps another can't bring a lapse back.
    on_task = rules.without(_merged(on_task), lapses)
    # A lapse during a "need" pause stays a need.
    off_task += rules.without(lapses, needs)
    by_day = {day: _inside(on_task, *bounds[day]) for day in days}
    off = set(
        session.exec(
            select(DayOff.day).where(col(DayOff.day).between(week_start, today))
        )
    )
    # Today is left out: an unfinished day would make the average read low.
    working = [day for day in days if day < today and day not in off]
    return HoursSummary(
        day=today,
        week_start=week_start,
        today_seconds=_seconds(by_day[today]),
        week_seconds=_seconds(sum(by_day.values(), timedelta())),
        working_days=len(working),
        average_seconds=(
            _seconds(sum((by_day[d] for d in working), timedelta()) / len(working))
            if working
            else None
        ),
        off_task_today_seconds=_seconds(_inside(_merged(off_task), *bounds[today])),
        flagged=flagged,
    )


def _runs_since(
    session: Session, since: datetime
) -> list[tuple[WorkRun, list[WorkPause]]]:
    """The open run and the runs that ended after ``since``, with their pauses."""
    # One statement, so another write can't land between a run and its pauses.
    rows = session.exec(
        select(WorkRun, WorkPause)
        .outerjoin(WorkPause, col(WorkPause.run_id) == col(WorkRun.id))
        .where(or_(col(WorkRun.ended_at).is_(None), col(WorkRun.ended_at) > since))
        .execution_options(populate_existing=True)
    ).all()
    found: dict[int | None, tuple[WorkRun, list[WorkPause]]] = {}
    for run, pause in rows:
        pauses = found.setdefault(run.id, (run, []))[1]
        if pause is not None:
            pauses.append(pause)
    return list(found.values())


def _merged(spans: Iterable[rules.Span]) -> list[rules.Span]:
    """The spans in order, with no instant in two of them.

    Runs overlap only if the clock was set back between them.
    """
    merged: list[rules.Span] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _inside(spans: Iterable[rules.Span], first: datetime, last: datetime) -> timedelta:
    """How much of the spans lies between ``first`` and ``last``."""
    return sum(
        (max(min(end, last) - max(start, first), timedelta()) for start, end in spans),
        timedelta(),
    )


def _seconds(length: timedelta) -> int:
    return length // timedelta(seconds=1)
