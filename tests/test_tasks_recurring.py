"""Tests for recurring tasks: the rule, completing, reopening and catch-up."""

from collections.abc import Callable
from datetime import date, timedelta

import pytest
from sqlalchemy import Engine, event, text
from sqlmodel import Session, col, select

from conftest import FIXED_TODAY, TaskFactory
from miles.db.tasks import Task, TaskList, TaskOccurrence
from miles.tasks import catchup, service
from miles.tasks.catchup import catch_up
from miles.tasks.clock import FixedClock
from miles.tasks.errors import TaskError
from miles.tasks.service import Repeat

DAILY = Repeat("day", 1)
WEEKLY = Repeat("day", 7)
MONTHLY = Repeat("month", 1)


def _day(day: int, month: int = 6, year: int = 2031) -> date:
    return date(year, month, day)


def _clock(today: date = FIXED_TODAY) -> FixedClock:
    return FixedClock(today)


def _refused(call: Callable[[], object]) -> tuple[int, str]:
    with pytest.raises(TaskError) as excinfo:
        call()
    return excinfo.value.status, excinfo.value.code


def _update(session: Session, task: Task, today: date, **fields: object) -> Task:
    return service.update_task(session, task.id, clock=_clock(today), **fields)


def _repeating(
    session: Session,
    make: TaskFactory,
    due: date,
    rule: Repeat = DAILY,
    *,
    today: date | None = None,
    policy: str = "must_do",
) -> Task:
    """A new task that repeats, made through the service on ``today``."""
    task = make.task()
    return _update(
        session,
        task,
        today or due,
        due_date=due,
        recurrence=rule,
        overdue_policy=policy,
    )


def _complete(session: Session, task: Task, due: date, today: date) -> Task:
    return service.complete_task(
        session, task.id, clock=_clock(today), occurrence_due=due
    )


def _log(session: Session, task: Task) -> list[tuple[date, str, date]]:
    query = select(TaskOccurrence).where(TaskOccurrence.task_id == task.id)
    rows = session.exec(query.order_by(col(TaskOccurrence.due_date)))
    return [(row.due_date, row.outcome, row.closed_on) for row in rows]


def _stored(session: Session) -> tuple[list[dict], list[dict]]:
    """Every task and occurrence, without the times of writing."""
    session.expire_all()
    skip = {"created_at", "updated_at"}
    return tuple(
        [
            row.model_dump(exclude=skip)
            for row in session.exec(select(model).order_by(col(model.id)))
        ]
        for model in (Task, TaskOccurrence)
    )


def test_setting_a_rule_takes_the_task_out_of_its_list(
    task_session: Session, make: TaskFactory
) -> None:
    target: TaskList = make.list()
    first, task, last = (make.task(target, tags=["desk"]) for _ in range(3))
    service.block_task(task_session, task.id, "waiting")

    _update(
        task_session, task, FIXED_TODAY, due_date=_day(9), recurrence=Repeat("day", 14)
    )
    task_session.commit()

    assert (task.place, task.list_id, task.position) == ("recurring", None, None)
    assert (task.recur_unit, task.recur_interval, task.recur_anchor) == (
        "day",
        14,
        _day(9),
    )
    assert (task.due_date, task.deadline_type) == (_day(9), "soft")
    assert (task.overdue_policy, task.overdue_gear_max) == ("must_do", None)
    assert task.blocked_reason == "waiting"
    assert [(first.id, first.position), (last.id, last.position)] == [
        (first.id, 0),
        (last.id, 1),
    ]


def test_removing_the_rule_puts_the_task_at_the_end_of_the_inbox(
    task_session: Session, make: TaskFactory
) -> None:
    task = _repeating(task_session, make, _day(3), policy="skip_to_next")
    _complete(task_session, task, _day(3), _day(3))
    make.task()
    make.task()

    # The date can be cleared by the same change.
    _update(task_session, task, _day(3), recurrence=None, due_date=None)
    task_session.commit()

    assert (task.place, task.position, task.due_date) == ("inbox", 2, None)
    assert (
        task.recur_unit,
        task.recur_interval,
        task.recur_anchor,
        task.overdue_policy,
        task.overdue_gear_max,
    ) == (None,) * 5
    assert _log(task_session, task) == [(_day(3), "done", _day(3))]


def test_the_anchor_moves_only_when_the_date_or_rule_changes(
    task_session: Session, make: TaskFactory
) -> None:
    task = _repeating(task_session, make, _day(31, 1), MONTHLY)
    _complete(task_session, task, _day(31, 1), _day(31, 1))
    assert task.due_date == _day(28, 2)

    # Saving what is already there keeps "the 31st".
    _update(task_session, task, _day(1, 2), due_date=_day(28, 2), recurrence=MONTHLY)
    assert task.recur_anchor == _day(31, 1)

    _update(task_session, task, _day(1, 2), recurrence=Repeat("month", 2))
    assert task.recur_anchor == _day(28, 2)

    _update(task_session, task, _day(1, 2), due_date=_day(5, 3))
    assert (task.recur_anchor, task.recur_interval) == (_day(5, 3), 2)


@pytest.mark.parametrize(
    ("rule", "due", "today", "following"),
    [
        (DAILY, _day(2), _day(5), _day(6)),
        (DAILY, _day(6), _day(5), _day(7)),
        (WEEKLY, _day(2), _day(2), _day(9)),
        (MONTHLY, _day(31, 1), _day(2, 2), _day(28, 2)),
    ],
    ids=["late", "early", "on time", "month end"],
)
def test_completing_an_occurrence(
    task_session: Session,
    make: TaskFactory,
    rule: Repeat,
    due: date,
    today: date,
    following: date,
) -> None:
    task = _repeating(task_session, make, due, rule)
    service.block_task(task_session, task.id, "purchase")

    _complete(task_session, task, due, today)
    task_session.commit()

    assert _log(task_session, task) == [(due, "done", today)]
    assert (task.due_date, task.status, task.completed_at) == (following, "open", None)
    assert task.blocked_reason is None


def test_completing_the_same_occurrence_twice_records_one(
    task_session: Session, make: TaskFactory
) -> None:
    """Scope §1.4 item 10."""
    task = _repeating(task_session, make, _day(2))
    _complete(task_session, task, _day(2), _day(2))
    service.block_task(task_session, task.id, "waiting")
    before = _stored(task_session)

    _complete(task_session, task, _day(2), _day(4))

    assert _stored(task_session) == before


def test_completing_needs_the_current_date(
    task_session: Session, make: TaskFactory
) -> None:
    task = _repeating(task_session, make, _day(2), policy="skip_to_next")
    catch_up(task_session, _day(3))
    before = _stored(task_session)

    # A date that was missed, and one that never was an occurrence.
    for due in (_day(2), _day(20)):
        call = lambda: _complete(task_session, task, due, _day(3))  # noqa: E731, B023
        assert _refused(call) == (409, "stale_occurrence")
    call = lambda: service.complete_task(task_session, task.id, clock=_clock())  # noqa: E731
    assert _refused(call) == (422, "validation_failed")
    assert _stored(task_session) == before


def test_a_task_that_does_not_repeat_takes_no_occurrence_date(
    task_session: Session, make: TaskFactory
) -> None:
    task = make.task()

    call = lambda: _complete(task_session, task, FIXED_TODAY, FIXED_TODAY)  # noqa: E731

    assert _refused(call) == (409, "stale_occurrence")
    assert task.status == "open"


def test_there_is_no_completing_past_the_last_date(
    task_session: Session, make: TaskFactory
) -> None:
    last = date(2100, 12, 31)
    task = _repeating(task_session, make, last)
    before = _stored(task_session)

    call = lambda: _complete(task_session, task, last, FIXED_TODAY)  # noqa: E731

    assert _refused(call) == (409, "no_next_date")
    assert _stored(task_session) == before


def test_reopening_undoes_the_newest_completion(
    task_session: Session, make: TaskFactory
) -> None:
    task = _repeating(task_session, make, _day(31, 1), MONTHLY)
    _complete(task_session, task, _day(31, 1), _day(31, 1))
    _complete(task_session, task, _day(28, 2), _day(28, 2))

    service.reopen_task(task_session, task.id)
    task_session.commit()

    # Still on the schedule, so the anchor stays.
    assert (task.due_date, task.recur_anchor) == (_day(28, 2), _day(31, 1))
    assert _log(task_session, task) == [(_day(31, 1), "done", _day(31, 1))]
    service.reopen_task(task_session, task.id)
    assert (task.due_date, _log(task_session, task)) == (_day(31, 1), [])
    call = lambda: service.reopen_task(task_session, task.id)  # noqa: E731
    assert _refused(call) == (409, "nothing_to_reopen")


def test_reopening_after_a_new_schedule_restarts_it_from_the_old_date(
    task_session: Session, make: TaskFactory
) -> None:
    task = _repeating(task_session, make, _day(2), WEEKLY)
    _complete(task_session, task, _day(2), _day(2))
    _update(task_session, task, _day(2), due_date=_day(11))

    service.reopen_task(task_session, task.id)

    assert (task.due_date, task.recur_anchor) == (_day(2), _day(2))


def test_a_missed_occurrence_is_not_reopened(
    task_session: Session, make: TaskFactory
) -> None:
    task = _repeating(task_session, make, _day(2), policy="skip_to_next")
    _complete(task_session, task, _day(2), _day(2))
    catch_up(task_session, _day(4))
    before = _stored(task_session)

    call = lambda: service.reopen_task(task_session, task.id)  # noqa: E731

    assert _refused(call) == (409, "nothing_to_reopen")
    assert _stored(task_session) == before


def test_completing_a_date_that_was_closed_before_replaces_its_row(
    task_session: Session, make: TaskFactory
) -> None:
    task = _repeating(task_session, make, _day(2))
    _complete(task_session, task, _day(2), _day(2))
    _complete(task_session, task, _day(3), _day(3))
    _update(task_session, task, _day(5), due_date=_day(2))

    _complete(task_session, task, _day(2), _day(5))
    task_session.commit()

    assert _log(task_session, task) == [
        (_day(2), "done", _day(5)),
        (_day(3), "done", _day(3)),
    ]
    # It is now the newest completion.
    service.reopen_task(task_session, task.id)
    assert task.due_date == _day(2)


def test_catch_up_keeps_a_row_that_a_date_already_has(
    task_session: Session, make: TaskFactory
) -> None:
    task = _repeating(task_session, make, _day(3), policy="skip_to_next")
    _complete(task_session, task, _day(3), _day(3))

    _update(task_session, task, _day(5), due_date=_day(2))
    task_session.commit()

    assert _log(task_session, task) == [
        (_day(2), "missed", _day(3)),
        (_day(3), "done", _day(3)),
        (_day(4), "missed", _day(5)),
    ]
    assert task.due_date == _day(5)


@pytest.mark.parametrize(
    ("rule", "today", "missed", "due"),
    [
        (DAILY, _day(5), [_day(2), _day(3), _day(4)], _day(5)),
        (WEEKLY, _day(8), [], _day(2)),
        (WEEKLY, _day(9), [_day(2)], _day(9)),
    ],
    ids=["daily", "weekly, not yet", "weekly"],
)
def test_catch_up_closes_missed_occurrences(
    task_session: Session,
    make: TaskFactory,
    rule: Repeat,
    today: date,
    missed: list[date],
    due: date,
) -> None:
    task = _repeating(task_session, make, _day(2), rule, policy="skip_to_next")
    service.block_task(task_session, task.id, "waiting")

    catch_up(task_session, today)
    task_session.commit()

    step = timedelta(days=rule.interval)
    assert _log(task_session, task) == [(d, "missed", d + step) for d in missed]
    assert (task.due_date, task.status) == (due, "open")
    assert task.blocked_reason == "waiting"


def test_three_missed_periods_give_three_rows_however_often_it_runs(
    task_session: Session, make: TaskFactory
) -> None:
    """Scope §1.4 item 9, and day 10 at once equals every day from 1 to 10."""
    task = _repeating(task_session, make, _day(1), Repeat("day", 3))
    other = _repeating(task_session, make, _day(2), WEEKLY)
    for row in (task, other):
        row.overdue_policy = "skip_to_next"
    task_session.commit()

    def outcome() -> tuple:
        """What is stored, apart from the order in which the rows were written."""
        tasks, occurrences = _stored(task_session)
        for row in occurrences:
            del row["id"]
        return tasks, sorted(occurrences, key=lambda r: (r["task_id"], r["due_date"]))

    catch_up(task_session, _day(10))
    at_once = outcome()
    task_session.rollback()
    for day in range(1, 11):
        catch_up(task_session, _day(day))
        task_session.commit()

    assert outcome() == at_once
    assert _log(task_session, task) == [
        (_day(1), "missed", _day(4)),
        (_day(4), "missed", _day(7)),
        (_day(7), "missed", _day(10)),
    ]
    assert _log(task_session, other) == [(_day(2), "missed", _day(9))]

    # Again, and with the PC clock set back: nothing changes.
    written = _stored(task_session)
    for day in (10, 1):
        catch_up(task_session, _day(day))
        assert _stored(task_session) == written


@pytest.mark.parametrize("policy", ["must_do", "low_gears"])
def test_catch_up_leaves_other_overdue_settings(
    task_session: Session, make: TaskFactory, policy: str
) -> None:
    task = make.task()
    extra = {"overdue_gear_max": 0} if policy == "low_gears" else {}
    _update(
        task_session,
        task,
        _day(1),
        due_date=_day(1),
        recurrence=DAILY,
        overdue_policy=policy,
        **extra,
    )
    before = _stored(task_session)

    catch_up(task_session, _day(20))
    catchup.close_missed(task_session, task, _day(20))

    assert _stored(task_session) == before


def test_catch_up_with_nothing_to_do_is_an_indexed_read(
    task_session: Session, make: TaskFactory, engine: Engine
) -> None:
    _repeating(task_session, make, _day(9), policy="skip_to_next")
    _repeating(task_session, make, _day(1))
    task_session.commit()
    statements: list[tuple[str, tuple]] = []

    def record(conn, cursor, statement, parameters, context, executemany) -> None:
        statements.append((statement, parameters))

    event.listen(engine, "before_cursor_execute", record)
    try:
        catch_up(task_session, _day(9))
    finally:
        event.remove(engine, "before_cursor_execute", record)

    # One query for missed occurrences and one for checklist series.
    assert len(statements) == 2
    assert all(statement.startswith("SELECT") for statement, _ in statements)
    assert "FROM checklist_series" in statements[1][0]
    statement, parameters = statements[0]
    plan = task_session.connection().exec_driver_sql(
        f"EXPLAIN QUERY PLAN {statement}", parameters
    )
    assert any("USING INDEX" in row[-1] for row in plan)
    assert task_session.exec(text("SELECT count(*) FROM task_occurrence")).one() == (0,)


@pytest.mark.parametrize(
    "change",
    [
        {"overdue_policy": "skip_to_next"},
        {"overdue_policy": "skip_to_next", "recurrence": Repeat("day", 1)},
        {"overdue_policy": "skip_to_next", "due_date": date(2031, 6, 2)},
    ],
    ids=["setting", "rule", "date"],
)
def test_an_edit_closes_the_missed_occurrences_of_that_task(
    task_session: Session, make: TaskFactory, change: dict
) -> None:
    task = _repeating(task_session, make, _day(2))

    _update(task_session, task, _day(4), **change)
    task_session.commit()

    assert [row[0] for row in _log(task_session, task)] == [_day(2), _day(3)]
    assert task.due_date == _day(4)


def test_a_new_date_or_rule_closes_at_once(
    task_session: Session, make: TaskFactory
) -> None:
    task = _repeating(task_session, make, _day(9), policy="skip_to_next")

    _update(task_session, task, _day(9), due_date=_day(7))
    assert task.due_date == _day(9)

    other = make.task()
    _update(
        task_session,
        other,
        _day(9),
        due_date=_day(7),
        recurrence=DAILY,
        overdue_policy="skip_to_next",
    )
    assert other.due_date == _day(9)


def test_an_unrelated_edit_closes_nothing(
    task_session: Session, make: TaskFactory
) -> None:
    task = _repeating(task_session, make, _day(2), policy="skip_to_next")

    _update(task_session, task, _day(9), title="Synthetic renamed")

    assert (task.due_date, _log(task_session, task)) == (_day(2), [])


def test_the_gear_level_goes_with_low_gears(
    task_session: Session, make: TaskFactory
) -> None:
    task = _repeating(task_session, make, _day(3))

    def stored() -> tuple:
        return task.overdue_policy, task.overdue_gear_max

    _update(
        task_session,
        task,
        _day(3),
        overdue_policy="low_gears",
        overdue_gear_max=99,
    )
    assert stored() == ("low_gears", 99)
    _update(task_session, task, _day(3), overdue_gear_max=0)
    assert stored() == ("low_gears", 0)
    _update(task_session, task, _day(3), title="Synthetic renamed")
    assert stored() == ("low_gears", 0)
    _update(task_session, task, _day(3), overdue_policy="must_do")
    assert stored() == ("must_do", None)


@pytest.mark.parametrize(
    "change",
    [
        {"recurrence": Repeat("week", 1)},
        {"recurrence": Repeat("day", 0)},
        {"recurrence": Repeat("day", 1000)},
        {"overdue_policy": "later"},
        {"overdue_policy": None},
        {"overdue_policy": "low_gears"},
        {"overdue_policy": "low_gears", "overdue_gear_max": -1},
        {"overdue_policy": "low_gears", "overdue_gear_max": 100},
        {"overdue_gear_max": 5},
    ],
)
def test_a_bad_rule_or_setting_is_refused(
    task_session: Session, make: TaskFactory, change: dict
) -> None:
    task = _repeating(task_session, make, _day(3))
    before = _stored(task_session)

    call = lambda: _update(task_session, task, _day(3), title="New", **change)  # noqa: E731

    assert _refused(call) == (422, "validation_failed")
    assert _stored(task_session) == before


@pytest.mark.parametrize(
    "change", [{"overdue_policy": "must_do"}, {"overdue_gear_max": 0}]
)
def test_only_a_repeating_task_has_an_overdue_setting(
    task_session: Session, make: TaskFactory, change: dict
) -> None:
    task = make.task()
    before = _stored(task_session)

    call = lambda: _update(task_session, task, FIXED_TODAY, **change)  # noqa: E731

    assert _refused(call) == (409, "task_not_recurring")
    assert _stored(task_session) == before
    _update(
        task_session,
        task,
        FIXED_TODAY,
        recurrence=None,
        overdue_policy=None,
        overdue_gear_max=None,
    )
    assert _stored(task_session) == before


@pytest.mark.parametrize(
    ("has_date", "change"),
    [
        (False, {"recurrence": DAILY}),
        (True, {"recurrence": DAILY, "due_date": None}),
    ],
)
def test_a_task_does_not_start_repeating_without_a_due_date(
    task_session: Session, make: TaskFactory, has_date: bool, change: dict
) -> None:
    task = make.task(make.list(), due_date=FIXED_TODAY if has_date else None)
    before = _stored(task_session)

    call = lambda: _update(task_session, task, FIXED_TODAY, title="New", **change)  # noqa: E731

    assert _refused(call) == (409, "recurring_needs_due_date")
    assert _stored(task_session) == before


@pytest.mark.parametrize(
    ("kind", "code"),
    [
        ("subtask", "subtask_not_recurring"),
        ("parent", "parent_not_recurring"),
        ("done", "task_done"),
        ("checklist", "checklist_task_fixed"),
    ],
)
def test_some_tasks_cannot_repeat(
    task_session: Session, make: TaskFactory, kind: str, code: str
) -> None:
    task = make.task(due_date=FIXED_TODAY)
    if kind == "subtask":
        task = make.subtask(task, due_date=FIXED_TODAY)
    elif kind == "parent":
        make.subtask(task)
    elif kind == "done":
        service.complete_task(task_session, task.id, clock=_clock())
    else:
        task = Task(title="Synthetic", place="checklist")
        task_session.add(task)
        task_session.flush()
    before = _stored(task_session)

    call = lambda: _update(task_session, task, FIXED_TODAY, recurrence=DAILY)  # noqa: E731

    assert _refused(call) == (409, code)
    assert _stored(task_session) == before


def test_a_repeating_task_stays_out_of_lists_and_parents(
    task_session: Session, make: TaskFactory
) -> None:
    task = _repeating(task_session, make, _day(3))
    target, other = make.list(), make.task()
    before = _stored(task_session)

    def move(task_id: int, **to: object) -> Callable[[], object]:
        return lambda: service.move_task(task_session, task_id, **to)

    for call, code in (
        (move(task.id, place="list", list_id=target.id), "recurring_not_listed"),
        (move(task.id, place="subtask", parent_id=other.id), "recurring_not_subtask"),
        (move(task.id, place="inbox"), "task_not_movable"),
        (move(other.id, place="subtask", parent_id=task.id), "recurring_no_subtasks"),
        (
            lambda: service.create_subtask(task_session, task.id, "Synthetic"),
            "recurring_no_subtasks",
        ),
    ):
        assert _refused(call) == (409, code)
    assert _stored(task_session) == before


def test_nothing_here_commits(
    task_session: Session, make: TaskFactory, engine: Engine
) -> None:
    task = _repeating(task_session, make, _day(2), policy="skip_to_next")
    task_session.commit()

    def state() -> tuple:
        with Session(engine) as other:
            return _stored(other)

    before = state()
    for call in (
        lambda: _complete(task_session, task, _day(2), _day(2)),
        lambda: catch_up(task_session, _day(5)),
        lambda: _update(task_session, task, _day(2), recurrence=None),
    ):
        call()
        assert state() == before
        task_session.rollback()
