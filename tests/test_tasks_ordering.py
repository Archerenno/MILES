"""Tests for the only code that writes positions (synthetic data only)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine, event, update
from sqlmodel import Session, col, select

from conftest import TaskFactory
from miles.db import base
from miles.db.checklists import ChecklistSection, ChecklistTemplate
from miles.db.tasks import Task, TaskList
from miles.tasks import ordering, service
from miles.tasks.errors import TaskError


def _order(session: Session, container: ordering.Container) -> list[tuple[int, int]]:
    """Each member's id and position, in order."""
    return [(row.id, row.position) for row in ordering.members(session, container)]


def _dense(rows: list) -> list[tuple[int, int]]:
    return [(row.id, position) for position, row in enumerate(rows)]


def _snapshot(session: Session) -> list[tuple]:
    query = select(Task.id, Task.place, Task.list_id, Task.position, Task.updated_at)
    return sorted(tuple(row) for row in session.exec(query))


def _set_position(session: Session, row: Task | TaskList, position: int) -> None:
    """Damage a position by hand, behind the back of ``ordering``."""
    model = type(row)
    session.exec(update(model).where(col(model.id) == row.id).values(position=position))


def test_triage_before_the_second_of_three(
    task_session: Session, make: TaskFactory
) -> None:
    target = make.list()
    a, b, c = (make.task(target) for _ in range(3))
    first, moved, last = (make.task() for _ in range(3))

    service.move_task(
        task_session, moved.id, place="list", list_id=target.id, before_id=b.id
    )
    task_session.commit()

    in_list = ordering.in_list(target.id)
    assert _order(task_session, in_list) == _dense([a, moved, b, c])
    assert _order(task_session, ordering.inbox()) == _dense([first, last])


@pytest.mark.parametrize(
    ("moved", "before", "expected"),
    [
        (0, 2, [1, 0, 2, 3]),
        (3, 0, [3, 0, 1, 2]),
        (1, None, [0, 2, 3, 1]),
        (2, 3, [0, 1, 2, 3]),
        (2, 2, [0, 1, 2, 3]),
    ],
)
def test_move_within_a_list(
    task_session: Session,
    make: TaskFactory,
    moved: int,
    before: int | None,
    expected: list[int],
) -> None:
    target = make.list()
    tasks = [make.task(target) for _ in range(4)]

    service.move_task(
        task_session,
        tasks[moved].id,
        place="list",
        list_id=target.id,
        before_id=None if before is None else tasks[before].id,
    )

    order = _order(task_session, ordering.in_list(target.id))
    assert order == _dense([tasks[i] for i in expected])


def test_move_between_lists_and_back_to_the_inbox(
    task_session: Session, make: TaskFactory
) -> None:
    one, two = make.list(), make.list()
    a, b = make.task(one), make.task(one)
    c = make.task(two)
    d = make.task()

    service.move_task(task_session, a.id, place="list", list_id=two.id, before_id=c.id)
    assert _order(task_session, ordering.in_list(one.id)) == _dense([b])
    assert _order(task_session, ordering.in_list(two.id)) == _dense([a, c])

    service.move_task(task_session, c.id, place="inbox", before_id=d.id)
    task_session.commit()
    assert (c.place, c.list_id) == ("inbox", None)
    assert _order(task_session, ordering.inbox()) == _dense([c, d])
    assert _order(task_session, ordering.in_list(two.id)) == _dense([a])


@pytest.mark.parametrize("stale", ["another list", "the inbox", "nothing", "itself"])
def test_a_stale_before_id_is_refused_and_changes_nothing(
    task_session: Session, make: TaskFactory, stale: str
) -> None:
    source, target, other = make.list(), make.list(), make.list()
    moved = make.task(source)
    make.task(source)
    make.task(target)
    before_id = {
        "another list": make.task(other).id,
        "the inbox": make.task().id,
        "nothing": 9999,
        "itself": moved.id,
    }[stale]
    task_session.commit()
    before = _snapshot(task_session)

    with pytest.raises(TaskError) as excinfo:
        service.move_task(
            task_session,
            moved.id,
            place="list",
            list_id=target.id,
            before_id=before_id,
        )

    assert (excinfo.value.status, excinfo.value.code) == (409, "stale_order")
    task_session.commit()
    assert _snapshot(task_session) == before


@pytest.mark.parametrize("damage", [[0, 5, 9], [1, 1, 1], [2, 0, 0]])
@pytest.mark.parametrize("change", ["append", "move", "delete"])
def test_a_gap_or_duplicate_is_repaired_by_the_next_change(
    task_session: Session, make: TaskFactory, damage: list[int], change: str
) -> None:
    target = make.list()
    tasks = [make.task(target) for _ in range(3)]
    for task, position in zip(tasks, damage, strict=True):
        _set_position(task_session, task, position)
    task_session.commit()
    # The order the damaged rows are read in: by position, then id.
    expected = [
        t
        for _, t in sorted(
            zip(damage, tasks, strict=True), key=lambda p: (p[0], p[1].id)
        )
    ]

    if change == "append":
        expected.append(make.task(target))
    elif change == "move":
        service.move_task(task_session, expected[0].id, place="list", list_id=target.id)
        expected = [*expected[1:], expected[0]]
    else:
        service.delete_task(task_session, expected.pop(1).id)
    task_session.commit()

    order = _order(task_session, ordering.in_list(target.id))
    assert order == _dense(expected)


def test_both_containers_of_a_move_are_repaired(
    task_session: Session, make: TaskFactory
) -> None:
    source, target = make.list(), make.list()
    moved, a = make.task(source), make.task(source)
    b, c = make.task(target), make.task(target)
    for task, position in ((moved, 4), (a, 7), (b, 3), (c, 3)):
        _set_position(task_session, task, position)

    service.move_task(task_session, moved.id, place="list", list_id=target.id)

    assert _order(task_session, ordering.in_list(source.id)) == _dense([a])
    assert _order(task_session, ordering.in_list(target.id)) == _dense([b, c, moved])


def _updated_ids(engine: Engine) -> list[int]:
    """The ids of the task rows that any later ``UPDATE`` writes."""
    ids: list[int] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("UPDATE task "):
            rows = parameters if executemany else [parameters]
            # The id is the last value, in ``WHERE task.id = ?``.
            ids.extend(row[-1] for row in rows)

    event.listen(engine, "before_cursor_execute", record)
    return ids


def test_a_move_writes_only_the_rows_whose_position_changed(
    task_session: Session,
    engine: Engine,
    make: TaskFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = make.list()
    tasks = [make.task(target) for _ in range(5)]
    task_session.commit()
    ids = [task.id for task in tasks]
    later = datetime(2032, 1, 1, tzinfo=UTC)
    monkeypatch.setattr(base, "utc_now", lambda: later)
    written = _updated_ids(engine)

    service.move_task(
        task_session, ids[2], place="list", list_id=target.id, before_id=ids[1]
    )
    task_session.commit()

    assert sorted(written) == sorted([ids[1], ids[2]])
    stamped = [task.id for task in tasks if task.updated_at == later]
    assert stamped == [ids[1], ids[2]]

    written.clear()
    service.move_task(task_session, ids[4], place="list", list_id=target.id)
    task_session.commit()
    assert written == []


def test_the_functions_order_other_tables(task_session: Session) -> None:
    templates = [ChecklistTemplate(name=f"Synthetic template {n}") for n in range(2)]
    task_session.add_all(templates)
    task_session.flush()
    one, two = (
        ordering.Container(ChecklistSection, {"template_id": t.id}) for t in templates
    )
    a, b, c = (ChecklistSection(title=f"Synthetic section {n}") for n in range(3))
    for row in (a, b, c):
        ordering.append(task_session, one, row)

    ordering.move(task_session, one, two, b, None)
    assert _order(task_session, one) == _dense([a, c])
    assert _order(task_session, two) == _dense([b])

    ordering.remove(task_session, one, a)
    assert _order(task_session, one) == _dense([c])


def test_subtasks_of_each_parent_are_their_own_container(
    task_session: Session, make: TaskFactory
) -> None:
    parents = [make.task(), make.task()]
    rows = []
    for parent in (parents[0], parents[0], parents[1]):
        row = Task(title="Synthetic subtask", place="subtask")
        ordering.append(task_session, ordering.under_parent(parent.id), row)
        rows.append(row)
    a, b, c = rows

    service.delete_task(task_session, a.id)

    assert _order(task_session, ordering.under_parent(parents[0].id)) == _dense([b])
    assert _order(task_session, ordering.under_parent(parents[1].id)) == _dense([c])
    assert _order(task_session, ordering.inbox()) == _dense(parents)


@pytest.mark.parametrize("damage", [[0, 5, 9], [1, 1, 1], [2, 0, 0]])
def test_creating_repairs_the_inbox_and_the_lists(
    task_session: Session, make: TaskFactory, damage: list[int]
) -> None:
    for create, container in (
        (make.task, ordering.inbox()),
        (make.list, ordering.all_lists()),
    ):
        rows = [create() for _ in range(3)]
        for row, position in zip(rows, damage, strict=True):
            _set_position(task_session, row, position)
        # The order the damaged rows are read in: by position, then id.
        expected = ordering.members(task_session, container)

        expected.append(create())
        task_session.commit()

        assert _order(task_session, container) == _dense(expected)
