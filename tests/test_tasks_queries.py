"""Tests for the task views: lists, recurring, due, unit tasks and counts."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import Engine, event, text
from sqlmodel import Session

from conftest import FIXED_TODAY, TaskFactory
from miles.db.tasks import Tag, Task, TaskTag
from miles.tasks import queries, service
from miles.tasks.clock import FixedClock
from miles.tasks.errors import TaskError
from miles.tasks.service import Repeat

TODAY = FIXED_TODAY
YESTERDAY = TODAY - timedelta(days=1)
TOMORROW = TODAY + timedelta(days=1)
LAST_WEEK = TODAY - timedelta(days=7)


def _clock() -> FixedClock:
    return FixedClock(TODAY)


def _ids(tasks: list[queries.TaskView] | tuple[queries.TaskView, ...]) -> list[int]:
    return [task.id for task in tasks]


def _complete(session: Session, task: Task) -> None:
    service.complete_task(session, task.id, clock=_clock())


def _repeating(
    session: Session, make: TaskFactory, due: date, **fields: object
) -> Task:
    """A new daily task due on ``due``."""
    return service.update_task(
        session,
        make.task().id,
        clock=FixedClock(due),
        due_date=due,
        recurrence=Repeat("day", 1),
        **fields,
    )


def _checklist_task(session: Session, **fields: object) -> Task:
    """A checklist task with a due date and a tag, written straight to the table."""
    task = Task(
        title="Synthetic checklist item",
        place="checklist",
        due_date=YESTERDAY,
        deadline_type="soft",
        **fields,
    )
    session.add(task)
    session.flush()
    tag = Tag(name="checklist-only")
    session.add(tag)
    session.flush()
    session.add(TaskTag(task_id=task.id, tag_id=tag.id))
    session.flush()
    return task


def test_views_nest_subtasks_in_order_under_top_level_tasks(
    task_session: Session, make: TaskFactory
) -> None:
    work = make.list()
    first = make.task(work)
    parent = make.task(work)
    subs = [make.subtask(parent) for _ in range(3)]
    last = make.task(work)
    service.move_task(
        task_session,
        subs[2].id,
        place="subtask",
        parent_id=parent.id,
        before_id=subs[0].id,
    )
    service.move_task(
        task_session, last.id, place="list", list_id=work.id, before_id=first.id
    )
    in_inbox = make.task()
    inbox_sub = make.subtask(in_inbox)

    listed = queries.list_tasks(task_session, work.id)
    assert _ids(listed) == [last.id, first.id, parent.id]
    assert _ids(listed[2].subtasks) == [subs[2].id, subs[0].id, subs[1].id]
    assert [task.is_unit for task in listed] == [True, True, False]
    assert all(sub.is_unit for sub in listed[2].subtasks)

    inbox = queries.inbox_tasks(task_session)
    assert _ids(inbox) == [in_inbox.id]
    assert _ids(inbox[0].subtasks) == [inbox_sub.id]


def test_the_order_does_not_rest_on_an_index(
    task_session: Session, make: TaskFactory
) -> None:
    for index in ("ix_task_place_list_id_position", "ix_task_parent_id_position"):
        task_session.exec(text(f"DROP INDEX {index}"))
    first = make.task()
    parent = make.task()
    sub_a, sub_b = make.subtask(parent), make.subtask(parent)
    service.move_task(task_session, parent.id, place="inbox", before_id=first.id)
    service.move_task(
        task_session, sub_b.id, place="subtask", parent_id=parent.id, before_id=sub_a.id
    )

    shown = queries.inbox_tasks(task_session)
    assert _ids(shown) == [parent.id, first.id]
    assert _ids(shown[0].subtasks) == [sub_b.id, sub_a.id]


def test_a_view_carries_what_is_stored(
    task_session: Session, make: TaskFactory
) -> None:
    task = make.task(
        title="Synthetic essay",
        notes="Made up",
        due_date=TOMORROW,
        deadline_type="hard",
        rough_minutes=45,
        tags=["library", "laptop"],
    )
    service.block_task(task_session, task.id, "unavailable", tag="library")

    (view,) = queries.inbox_tasks(task_session)
    assert (view.title, view.notes, view.status) == (
        "Synthetic essay",
        "Made up",
        "open",
    )
    assert (view.place, view.position, view.list_id, view.parent_id) == (
        "inbox",
        0,
        None,
        None,
    )
    assert (view.due_date, view.deadline_type, view.rough_minutes) == (
        TOMORROW,
        "hard",
        45,
    )
    assert (view.is_blocked, view.blocked_reason, view.blocked_tag) == (
        True,
        "unavailable",
        "library",
    )
    assert view.tags == ("laptop", "library")


def test_the_status_filter(task_session: Session, make: TaskFactory) -> None:
    work = make.list()
    done = make.task(work)
    still_open = make.task(work)
    _complete(task_session, done)
    inbox_done = make.task()
    _complete(task_session, inbox_done)

    def shown(**filters: object) -> list[int]:
        return _ids(queries.list_tasks(task_session, work.id, **filters))

    assert shown() == [still_open.id]
    assert shown(status="open") == [still_open.id]
    assert shown(status="done") == [done.id]
    assert shown(status="all") == [done.id, still_open.id]
    assert _ids(queries.inbox_tasks(task_session)) == []
    assert _ids(queries.inbox_tasks(task_session, status="done")) == [inbox_done.id]


def test_filters_keep_every_subtask(task_session: Session, make: TaskFactory) -> None:
    parent = make.task()
    done = make.subtask(parent)
    tagged = make.subtask(parent, tags=["laptop"])
    _complete(task_session, done)

    (view,) = queries.inbox_tasks(task_session, tag="laptop", sort="title")
    assert _ids(view.subtasks) == [done.id, tagged.id]


def test_the_tag_filter_matches_a_parent_by_its_subtasks_only(
    task_session: Session, make: TaskFactory
) -> None:
    work = make.list()
    tagged = make.task(work, tags=["laptop"])
    make.task(work)
    parent = make.task(work)
    make.subtask(parent)
    make.subtask(parent, tags=["laptop"])
    # Its own tag is kept and ignored while it has subtasks.
    ignored = make.task(work, tags=["laptop"])
    make.subtask(ignored)

    def shown(tag: str) -> list[int]:
        return _ids(queries.list_tasks(task_session, work.id, tag=tag))

    assert shown("laptop") == [tagged.id, parent.id]
    assert shown("  LAPTOP ") == [tagged.id, parent.id]
    assert shown("nowhere") == []


def test_the_blocked_filter_matches_a_parent_by_its_subtasks_only(
    task_session: Session, make: TaskFactory
) -> None:
    work = make.list()
    blocked = make.task(work)
    service.block_task(task_session, blocked.id, "purchase")
    free = make.task(work)
    mixed = make.task(work)
    waiting = make.subtask(mixed)
    make.subtask(mixed)
    service.block_task(task_session, waiting.id, "waiting")
    # Blocked before it became a parent: kept and ignored.
    ignored = make.task(work)
    service.block_task(task_session, ignored.id, "purchase")
    make.subtask(ignored)

    def shown(value: bool) -> list[int]:
        return _ids(queries.list_tasks(task_session, work.id, blocked=value))

    assert shown(True) == [blocked.id, mixed.id]
    assert shown(False) == [free.id, mixed.id, ignored.id]


def _done_with_a_block(session: Session, make: TaskFactory, place=None) -> Task:
    """A done unit task that still stores a block.

    A blocked parent keeps its block when its subtasks complete it, and stays
    done when it loses the last one.
    """
    task = make.task(place)
    service.block_task(session, task.id, "waiting")
    child = make.subtask(task)
    _complete(session, child)
    service.delete_task(session, child.id)
    return task


@pytest.mark.parametrize("status", ["done", "all"])
def test_a_done_task_is_never_blocked(
    task_session: Session, make: TaskFactory, status: str
) -> None:
    work = make.list()
    done = _done_with_a_block(task_session, make, work)

    def shown(**filters: object) -> list[int]:
        return _ids(queries.list_tasks(task_session, work.id, status=status, **filters))

    (view,) = queries.list_tasks(task_session, work.id, status=status)
    assert (view.status, view.blocked_reason, view.is_blocked) == (
        "done",
        "waiting",
        False,
    )
    assert shown(blocked=True) == []
    assert shown(blocked=False) == [done.id]


def test_a_done_subtasks_leftover_block_does_not_block_its_parent(
    task_session: Session, make: TaskFactory
) -> None:
    work = make.list()
    done = _done_with_a_block(task_session, make, work)
    parent = make.task(work)
    make.subtask(parent)
    service.move_task(task_session, done.id, place="subtask", parent_id=parent.id)

    assert queries.list_tasks(task_session, work.id, blocked=True) == []
    assert _ids(queries.list_tasks(task_session, work.id, blocked=False)) == [parent.id]


def test_a_parents_leftover_block_is_not_reported_as_blocked(
    task_session: Session, make: TaskFactory
) -> None:
    work = make.list()
    listed = make.task(work)
    in_inbox = make.task(due_date=TODAY)
    for task in (listed, in_inbox):
        service.block_task(task_session, task.id, "purchase")
    make.subtask(listed)
    make.subtask(in_inbox, due_date=TODAY)

    (in_list,) = queries.list_tasks(task_session, work.id)
    (item,) = queries.due_view(task_session, TODAY)
    for view in (in_list, item.task):
        assert (view.blocked_reason, view.is_blocked) == ("purchase", False)


def test_reading_one_list_searches_the_place_index(
    task_session: Session, make: TaskFactory, engine: Engine
) -> None:
    work = make.list()
    make.subtask(make.task(work))
    task_session.commit()
    statements: list[tuple[str, tuple]] = []

    def record(conn, cursor, statement, parameters, context, executemany) -> None:
        statements.append((statement, parameters))

    event.listen(engine, "before_cursor_execute", record)
    try:
        queries.list_tasks(task_session, work.id)
        queries.unit_tasks(task_session, work.id)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    plans = [
        " ".join(
            row[-1]
            for row in task_session.connection().exec_driver_sql(
                f"EXPLAIN QUERY PLAN {statement}", parameters
            )
        )
        for statement, parameters in statements
        if "task.list_id = ?" in statement
    ]
    assert plans
    assert all("ix_task_place_list_id_position" in plan for plan in plans)
    assert not any("SCAN task " in f"{plan} " for plan in plans)


def test_the_due_sort_puts_undated_last_and_uses_a_parents_effective_date(
    task_session: Session, make: TaskFactory
) -> None:
    work = make.list()
    undated = make.task(work)
    tomorrow = make.task(work, due_date=TOMORROW)
    # The parent's own early date is ignored: its open subtasks say today.
    parent = make.task(work, due_date=LAST_WEEK)
    closed = make.subtask(parent, due_date=LAST_WEEK)
    make.subtask(parent, due_date=TOMORROW)
    make.subtask(parent, due_date=TODAY)
    _complete(task_session, closed)
    undated_parent = make.task(work, due_date=LAST_WEEK)
    make.subtask(undated_parent)
    yesterday = make.task(work, due_date=YESTERDAY)
    also_tomorrow = make.task(work, due_date=TOMORROW)

    listed = queries.list_tasks(task_session, work.id, sort="due")
    assert _ids(listed) == [
        yesterday.id,
        parent.id,
        tomorrow.id,
        also_tomorrow.id,
        undated.id,
        undated_parent.id,
    ]
    by_id = {task.id: task for task in listed}
    assert by_id[parent.id].effective_due_date == TODAY
    assert by_id[parent.id].due_date == LAST_WEEK
    assert by_id[undated_parent.id].effective_due_date is None


def test_the_created_sort_is_newest_first(
    task_session: Session, make: TaskFactory
) -> None:
    older, newest, tied_first, tied_second = (make.task() for _ in range(4))
    for task, hour in ((older, 8), (newest, 11), (tied_first, 9), (tied_second, 9)):
        task.created_at = datetime(2031, 6, 1, hour, tzinfo=UTC)
        task_session.add(task)
    task_session.flush()

    shown = queries.inbox_tasks(task_session, sort="created")
    assert _ids(shown) == [newest.id, tied_second.id, tied_first.id, older.id]


def test_the_title_sort_ignores_case_and_keeps_manual_order_on_a_tie(
    task_session: Session, make: TaskFactory
) -> None:
    cherry = make.task(title="cherry")
    apple = make.task(title="Apple")
    banana = make.task(title="banana")
    other_apple = make.task(title="apple")
    service.move_task(task_session, other_apple.id, place="inbox", before_id=cherry.id)

    shown = queries.inbox_tasks(task_session, sort="title")
    assert _ids(shown) == [other_apple.id, apple.id, banana.id, cherry.id]
    manual = queries.inbox_tasks(task_session, sort="manual")
    assert _ids(manual) == [other_apple.id, cherry.id, apple.id, banana.id]


def test_status_tag_blocked_and_sort_combine(
    task_session: Session, make: TaskFactory
) -> None:
    work = make.list()
    late = make.task(work, tags=["laptop"], due_date=TOMORROW)
    early = make.task(work, tags=["laptop"], due_date=YESTERDAY)
    unblocked = make.task(work, tags=["laptop"], due_date=LAST_WEEK)
    untagged = make.task(work, due_date=LAST_WEEK)
    done = make.task(work, tags=["laptop"], due_date=LAST_WEEK)
    for task in (late, early, untagged):
        service.block_task(task_session, task.id, "waiting")
    _complete(task_session, done)

    shown = queries.list_tasks(
        task_session, work.id, status="open", tag="laptop", blocked=True, sort="due"
    )
    assert _ids(shown) == [early.id, late.id]
    shown = queries.list_tasks(
        task_session, work.id, status="all", tag="laptop", blocked=False, sort="title"
    )
    assert _ids(shown) == [unblocked.id, done.id]


@pytest.mark.parametrize(
    ("call", "code"),
    [
        (lambda s: queries.inbox_tasks(s, status="closed"), "validation_failed"),
        (lambda s: queries.inbox_tasks(s, sort="priority"), "validation_failed"),
        (lambda s: queries.list_tasks(s, 99), "not_found"),
        (lambda s: queries.unit_tasks(s, 99), "not_found"),
    ],
)
def test_a_bad_request_is_refused(
    task_session: Session, call: Callable[[Session], object], code: str
) -> None:
    with pytest.raises(TaskError) as excinfo:
        call(task_session)
    assert excinfo.value.code == code
    assert excinfo.value.status == (404 if code == "not_found" else 422)


def test_recurring_tasks_come_by_due_date_then_id(
    task_session: Session, make: TaskFactory
) -> None:
    later = _repeating(task_session, make, TOMORROW)
    first = _repeating(task_session, make, YESTERDAY)
    second = _repeating(task_session, make, YESTERDAY)
    make.task(due_date=YESTERDAY)

    shown = queries.recurring_tasks(task_session)
    assert _ids(shown) == [first.id, second.id, later.id]
    assert (shown[0].recur_unit, shown[0].recur_interval) == ("day", 1)
    assert (shown[0].recur_anchor, shown[0].overdue_policy) == (YESTERDAY, "must_do")


def test_the_due_view_takes_only_due_inbox_and_recurring_items(
    task_session: Session, make: TaskFactory
) -> None:
    work = make.list()
    make.task(work, due_date=LAST_WEEK)
    listed_parent = make.task(work)
    make.subtask(listed_parent, due_date=LAST_WEEK)
    _checklist_task(task_session)
    today = make.task(due_date=TODAY)
    make.task(due_date=TOMORROW)
    make.task()
    closed = make.task(due_date=LAST_WEEK)
    _complete(task_session, closed)
    repeating = _repeating(
        task_session, make, YESTERDAY, overdue_policy="low_gears", overdue_gear_max=2
    )
    _repeating(task_session, make, TOMORROW)
    blocked = make.task(due_date=YESTERDAY)
    service.block_task(task_session, blocked.id, "purchase")
    oldest = make.task(due_date=LAST_WEEK)

    items = queries.due_view(task_session, TODAY)
    assert [(item.task.id, item.due_date, item.source) for item in items] == [
        (oldest.id, LAST_WEEK, "inbox"),
        (repeating.id, YESTERDAY, "recurring"),
        (blocked.id, YESTERDAY, "inbox"),
        (today.id, TODAY, "inbox"),
    ]
    assert items[1].task.overdue_policy == "low_gears"
    assert items[1].task.overdue_gear_max == 2
    assert items[2].task.is_blocked


def test_the_due_view_follows_the_given_day(
    task_session: Session, make: TaskFactory
) -> None:
    task = make.task(due_date=TODAY)

    assert queries.due_view(task_session, YESTERDAY) == []
    assert [item.task.id for item in queries.due_view(task_session, TOMORROW)] == [
        task.id
    ]


def test_a_parents_own_date_is_ignored_in_the_due_view(
    task_session: Session, make: TaskFactory
) -> None:
    not_due = make.task(due_date=LAST_WEEK)
    make.subtask(not_due, due_date=TOMORROW)
    make.subtask(not_due)
    closed = make.subtask(not_due, due_date=LAST_WEEK)
    _complete(task_session, closed)
    due = make.task(due_date=TOMORROW)
    make.subtask(due, due_date=TODAY)
    make.subtask(due, due_date=YESTERDAY)

    items = queries.due_view(task_session, TODAY)
    assert [(item.task.id, item.due_date) for item in items] == [(due.id, YESTERDAY)]
    assert queries.overview(task_session, TODAY).due_count == 1


def test_unit_tasks_come_in_waterfall_order_with_what_they_carry(
    task_session: Session, make: TaskFactory
) -> None:
    work = make.list()
    first = make.task(work)
    parent = make.task(work, tags=["ignored"])
    sub_a = make.subtask(parent)
    sub_done = make.subtask(parent)
    sub_b = make.subtask(
        parent,
        due_date=TOMORROW,
        deadline_type="hard",
        rough_minutes=30,
        tags=["laptop"],
    )
    done = make.task(work)
    last = make.task(work)
    _complete(task_session, sub_done)
    _complete(task_session, done)
    service.block_task(task_session, sub_a.id, "waiting")

    units = queries.unit_tasks(task_session, work.id)
    assert _ids(units) == [first.id, sub_a.id, sub_b.id, last.id]
    assert [unit.is_blocked for unit in units] == [False, True, False, False]
    entry = units[2]
    assert (entry.due_date, entry.deadline_type) == (TOMORROW, "hard")
    assert (entry.rough_minutes, entry.tags) == (30, ("laptop",))


def test_a_parent_of_three_counts_as_three_units_and_a_block_keeps_its_place(
    task_session: Session, make: TaskFactory
) -> None:
    """Scope 1.4 items 4 and 6."""
    first, second = make.list(), make.list()
    parent = make.task(first)
    subs = [make.subtask(parent) for _ in range(3)]
    service.move_task(task_session, parent.id, place="list", list_id=second.id)
    service.block_task(task_session, subs[1].id, "purchase")

    units = queries.unit_tasks(task_session, second.id)
    assert _ids(units) == [sub.id for sub in subs]
    assert units[1].blocked_reason == "purchase"
    (view,) = queries.list_tasks(task_session, second.id)
    assert not view.is_unit
    summary = queries.overview(task_session, TODAY).lists[1]
    assert (summary.open_count, summary.open_unit_count) == (1, 3)


def test_the_overview_counts(task_session: Session, make: TaskFactory) -> None:
    work, errands, empty = make.list("Work"), make.list("Errands"), make.list("Empty")
    make.task(work)
    parent = make.task(work)
    make.subtask(parent)
    closed = make.subtask(parent)
    _complete(task_session, closed)
    make.subtask(parent)
    done = make.task(work)
    _complete(task_session, done)
    make.task(errands)
    make.task(due_date=TODAY)
    make.task()
    inbox_done = make.task()
    _complete(task_session, inbox_done)
    _repeating(task_session, make, YESTERDAY)
    _repeating(task_session, make, TOMORROW)
    _checklist_task(task_session)
    service.move_list(task_session, empty.id, work.id)

    assert queries.overview(task_session, TODAY) == queries.Overview(
        inbox_open_count=2,
        due_count=2,
        recurring_count=2,
        lists=(
            queries.ListSummary(empty.id, "Empty", 0, 0, 0),
            queries.ListSummary(work.id, "Work", 1, 2, 3),
            queries.ListSummary(errands.id, "Errands", 2, 1, 1),
        ),
    )


def test_checklist_tasks_are_in_no_view(
    task_session: Session, make: TaskFactory
) -> None:
    work = make.list()
    _checklist_task(task_session)

    assert queries.inbox_tasks(task_session, status="all") == []
    assert queries.list_tasks(task_session, work.id, status="all") == []
    assert queries.recurring_tasks(task_session) == []
    assert queries.due_view(task_session, TODAY) == []
    assert queries.unit_tasks(task_session, work.id) == []
    seen = queries.overview(task_session, TODAY)
    assert (seen.inbox_open_count, seen.due_count, seen.recurring_count) == (0, 0, 0)
    assert seen.lists[0].open_unit_count == 0


def test_tag_names_are_every_tag_in_order(
    task_session: Session, make: TaskFactory
) -> None:
    assert queries.tag_names(task_session) == []
    make.task(tags=["phone", "laptop"])
    make.task(tags=["laptop", "library"])

    assert queries.tag_names(task_session) == ["laptop", "library", "phone"]


def _run_every_query(session: Session, list_id: int) -> None:
    queries.inbox_tasks(session, tag="laptop", blocked=False, sort="due")
    queries.list_tasks(session, list_id, status="all")
    queries.recurring_tasks(session)
    queries.due_view(session, TODAY)
    queries.unit_tasks(session, list_id)
    queries.overview(session, TODAY)
    queries.tag_names(session)


def test_queries_only_read_and_their_number_does_not_grow_with_the_rows(
    task_session: Session, make: TaskFactory, engine: Engine
) -> None:
    work = make.list()
    statements: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany) -> None:
        statements.append(statement)

    def add_some() -> None:
        for place in (work, None):
            parent = make.task(place, tags=["laptop"])
            make.subtask(parent, tags=["phone"], due_date=YESTERDAY)
            make.task(place, due_date=TODAY)
        _repeating(task_session, make, YESTERDAY)

    def count() -> int:
        task_session.commit()
        statements.clear()
        event.listen(engine, "before_cursor_execute", record)
        try:
            _run_every_query(task_session, work.id)
        finally:
            event.remove(engine, "before_cursor_execute", record)
        assert all(
            statement.lstrip().upper().startswith("SELECT") for statement in statements
        )
        assert not task_session.new and not task_session.dirty
        return len(statements)

    add_some()
    few = count()
    for _ in range(5):
        add_some()
        make.list()

    assert count() == few
