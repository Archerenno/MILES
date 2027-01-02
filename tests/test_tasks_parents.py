"""Tests for the task service: parents, subtasks and what is a unit task."""

from collections.abc import Callable
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import Engine
from sqlmodel import Session, select

from conftest import FIXED_TODAY, TaskFactory
from miles.db.tasks import Tag, Task
from miles.tasks import service
from miles.tasks.clock import FixedClock
from miles.tasks.errors import TaskError


def _refused(call: Callable[[], object]) -> tuple[int, str]:
    with pytest.raises(TaskError) as excinfo:
        call()
    return excinfo.value.status, excinfo.value.code


def _subtasks(session: Session, parent: Task) -> list[tuple[int, int]]:
    query = select(Task.position, Task.id).where(Task.parent_id == parent.id)
    return sorted(tuple(row) for row in session.exec(query))


def _rows(session: Session) -> list[dict]:
    return [task.model_dump() for task in session.exec(select(Task).order_by(Task.id))]


def _status(session: Session, task: Task) -> tuple[str, datetime | None]:
    session.refresh(task)
    return task.status, task.completed_at


def _at(hour: int) -> FixedClock:
    return FixedClock(FIXED_TODAY, datetime(2031, 6, 3, hour, tzinfo=UTC))


def test_a_parent_keeps_its_subtasks_in_order_through_a_move(
    task_session: Session, make: TaskFactory
) -> None:
    first, second = make.list(), make.list()
    parent = make.task(first)
    subs = [make.subtask(parent) for _ in range(3)]
    make.task(second)
    ordered = [(index, sub.id) for index, sub in enumerate(subs)]

    service.move_task(task_session, parent.id, place="list", list_id=second.id)
    task_session.commit()

    assert (parent.list_id, parent.position) == (second.id, 1)
    assert _subtasks(task_session, parent) == ordered
    assert [(sub.place, sub.list_id) for sub in subs] == [("subtask", None)] * 3
    assert not service.is_unit(task_session, parent.id)
    assert all(service.is_unit(task_session, sub.id) for sub in subs)


def test_a_parent_is_done_exactly_when_all_its_subtasks_are(
    task_session: Session, make: TaskFactory
) -> None:
    parent = make.task()
    first, second = make.subtask(parent), make.subtask(parent)

    service.complete_task(task_session, first.id, clock=_at(8))
    assert _status(task_session, parent) == ("open", None)

    service.complete_task(task_session, second.id, clock=_at(9))
    task_session.commit()
    assert _status(task_session, parent) == ("done", _at(9).now())

    service.reopen_task(task_session, first.id)
    task_session.commit()
    assert _status(task_session, parent) == ("open", None)


@pytest.mark.parametrize("done", [False, True])
def test_a_parent_is_not_completed_reopened_or_blocked_directly(
    task_session: Session, make: TaskFactory, done: bool
) -> None:
    parent = make.task()
    sub = make.subtask(parent)
    if done:
        service.complete_task(task_session, sub.id, clock=_at(8))
    before = _rows(task_session)

    for call, code in (
        (
            lambda: service.complete_task(task_session, parent.id, clock=_at(9)),
            "parent_not_completable",
        ),
        (
            lambda: service.reopen_task(task_session, parent.id),
            "parent_not_completable",
        ),
        (
            lambda: service.block_task(task_session, parent.id, "waiting"),
            "parent_not_blockable",
        ),
    ):
        assert _refused(call) == (409, code)
    assert _rows(task_session) == before


def test_a_new_subtask_reopens_a_done_parent(
    task_session: Session, make: TaskFactory
) -> None:
    parent = make.task()
    service.complete_task(task_session, make.subtask(parent).id, clock=_at(8))

    make.subtask(parent)
    task_session.commit()

    assert _status(task_session, parent) == ("open", None)


@pytest.mark.parametrize("leave", ["delete", "move"])
def test_a_parent_is_done_when_its_last_open_subtask_leaves(
    task_session: Session, make: TaskFactory, leave: str
) -> None:
    parent = make.task()
    finished, unfinished = make.subtask(parent), make.subtask(parent)
    service.complete_task(task_session, finished.id, clock=_at(8))

    if leave == "delete":
        service.delete_task(task_session, unfinished.id)
    else:
        service.move_task(task_session, unfinished.id, place="inbox")
    task_session.commit()

    assert _status(task_session, parent) == ("done", _at(8).now())
    assert _subtasks(task_session, parent) == [(0, finished.id)]


def test_moving_between_parents_settles_both(
    task_session: Session, make: TaskFactory
) -> None:
    source, target = make.task(), make.task()
    done, moved = make.subtask(source), make.subtask(source)
    other = make.subtask(target)
    service.complete_task(task_session, done.id, clock=_at(8))
    service.complete_task(task_session, other.id, clock=_at(9))
    assert _status(task_session, target)[0] == "done"

    service.move_task(
        task_session, moved.id, place="subtask", parent_id=target.id, before_id=other.id
    )
    task_session.commit()

    assert _status(task_session, source)[0] == "done"
    assert _status(task_session, target) == ("open", None)
    assert _subtasks(task_session, source) == [(0, done.id)]
    assert _subtasks(task_session, target) == [(0, moved.id), (1, other.id)]


def test_a_top_level_task_is_moved_under_a_task_and_out_to_a_list(
    task_session: Session, make: TaskFactory
) -> None:
    target = make.list()
    parent, child, last = make.task(), make.task(), make.task()
    service.complete_task(task_session, child.id, clock=_at(8))

    service.move_task(task_session, child.id, place="subtask", parent_id=parent.id)
    task_session.commit()

    assert (child.place, child.parent_id, child.position) == ("subtask", parent.id, 0)
    assert (parent.position, last.position) == (0, 1)
    assert _status(task_session, parent) == ("done", _at(8).now())

    service.move_task(task_session, child.id, place="list", list_id=target.id)
    task_session.commit()

    assert (child.place, child.list_id, child.parent_id) == ("list", target.id, None)
    # A task left with no subtasks keeps the status it had.
    assert _status(task_session, parent)[0] == "done"
    assert service.is_unit(task_session, parent.id)


def test_subtasks_are_reordered_within_their_parent(
    task_session: Session, make: TaskFactory
) -> None:
    parent = make.task()
    a, b, c = (make.subtask(parent) for _ in range(3))

    def move(before_id: int | None) -> None:
        service.move_task(
            task_session,
            c.id,
            place="subtask",
            parent_id=parent.id,
            before_id=before_id,
        )

    move(a.id)
    assert _subtasks(task_session, parent) == [(0, c.id), (1, a.id), (2, b.id)]
    move(None)
    assert _subtasks(task_session, parent) == [(0, a.id), (1, b.id), (2, c.id)]

    assert _refused(lambda: move(parent.id)) == (409, "stale_order")


@pytest.mark.parametrize("leave", ["delete", "move"])
def test_a_task_that_loses_its_last_subtask_keeps_its_values(
    task_session: Session, make: TaskFactory, leave: str
) -> None:
    parent = make.task(
        due_date=date(2031, 7, 1),
        deadline_type="hard",
        rough_minutes=45,
        tags=["desk"],
    )
    service.block_task(task_session, parent.id, "unavailable", tag="desk")
    task_session.commit()

    def stored() -> tuple:
        task_session.refresh(parent)
        tag = task_session.get(Tag, parent.blocked_tag_id)
        return (
            parent.due_date,
            parent.deadline_type,
            parent.rough_minutes,
            parent.blocked_reason,
            tag.name,
        )

    before = stored()
    sub = make.subtask(parent)
    # The parent becomes done and open again, which clears nothing.
    service.complete_task(task_session, sub.id, clock=_at(8))
    assert stored() == before
    service.reopen_task(task_session, sub.id)
    assert stored() == before

    if leave == "delete":
        service.delete_task(task_session, sub.id)
    else:
        service.move_task(task_session, sub.id, place="inbox")
    task_session.commit()

    assert stored() == before
    assert service.is_unit(task_session, parent.id)
    service.complete_task(task_session, parent.id, clock=_at(9))
    assert _status(task_session, parent) == ("done", _at(9).now())


def test_a_subtask_has_its_own_fields(task_session: Session, make: TaskFactory) -> None:
    sub = make.subtask(
        make.task(),
        title="  Synthetic own  ",
        notes="kept",
        due_date=FIXED_TODAY,
        rough_minutes=10,
        tags=["Desk"],
    )
    service.block_task(task_session, sub.id, "unavailable", tag="desk")
    task_session.commit()

    assert (sub.title, sub.notes, sub.due_date, sub.deadline_type) == (
        "Synthetic own",
        "kept",
        FIXED_TODAY,
        "soft",
    )
    assert (sub.rough_minutes, sub.blocked_reason) == (10, "unavailable")


def test_a_bad_subtask_changes_nothing(
    task_session: Session, make: TaskFactory
) -> None:
    parent = make.task()
    service.complete_task(task_session, parent.id, clock=_at(8))
    before = _rows(task_session)

    call = lambda: service.create_subtask(task_session, parent.id, "  ")  # noqa: E731

    assert _refused(call) == (422, "validation_failed")
    assert _rows(task_session) == before


@pytest.mark.parametrize("parent_is", ["subtask", "recurring", "checklist"])
def test_only_a_top_level_task_gets_subtasks(
    task_session: Session, make: TaskFactory, parent_is: str
) -> None:
    if parent_is == "subtask":
        parent = make.subtask(make.task())
    else:
        fields: dict = {}
        if parent_is == "recurring":
            fields = {
                "due_date": FIXED_TODAY,
                "deadline_type": "soft",
                "recur_unit": "day",
                "recur_interval": 1,
                "recur_anchor": FIXED_TODAY,
                "overdue_policy": "must_do",
            }
        parent = Task(title="Synthetic", place=parent_is, **fields)
        task_session.add(parent)
        task_session.flush()
    other = make.task()
    before = _rows(task_session)
    code = {
        "subtask": "parent_is_subtask",
        "recurring": "recurring_no_subtasks",
        "checklist": "checklist_task_fixed",
    }[parent_is]

    for call in (
        lambda: service.create_subtask(task_session, parent.id, "Synthetic"),
        lambda: service.move_task(
            task_session, other.id, place="subtask", parent_id=parent.id
        ),
    ):
        assert _refused(call) == (409, code)
    assert _rows(task_session) == before


@pytest.mark.parametrize("has_subtasks", [False, True])
def test_a_task_is_never_its_own_parent(
    task_session: Session, make: TaskFactory, has_subtasks: bool
) -> None:
    task = make.task()
    if has_subtasks:
        make.subtask(task)
    before = _rows(task_session)

    call = lambda: service.move_task(  # noqa: E731
        task_session, task.id, place="subtask", parent_id=task.id
    )

    assert _refused(call) == (409, "task_own_parent")
    assert _rows(task_session) == before


@pytest.mark.parametrize("onto", ["other", "own subtask"])
def test_a_parent_never_becomes_a_subtask(
    task_session: Session, make: TaskFactory, onto: str
) -> None:
    parent = make.task()
    sub = make.subtask(parent)
    target = make.task() if onto == "other" else sub
    before = _rows(task_session)

    call = lambda: service.move_task(  # noqa: E731
        task_session, parent.id, place="subtask", parent_id=target.id
    )

    code = "task_has_subtasks" if onto == "other" else "parent_is_subtask"
    assert _refused(call) == (409, code)
    assert _rows(task_session) == before


def test_deleting_a_parent_reports_its_subtasks(
    task_session: Session, make: TaskFactory
) -> None:
    parent = make.task()
    make.subtask(parent, tags=["desk"])
    make.subtask(parent)
    kept = make.task()

    assert service.delete_task(task_session, parent.id) == 2
    task_session.commit()

    assert list(task_session.exec(select(Task.id))) == [kept.id]
    assert list(task_session.exec(select(Tag))) == []
    assert service.delete_task(task_session, kept.id) == 0


@pytest.mark.parametrize(
    "call",
    [
        lambda s, task: service.is_unit(s, 999),
        lambda s, task: service.create_subtask(s, 999, "Synthetic"),
        lambda s, task: service.move_task(s, task, place="subtask", parent_id=999),
    ],
)
def test_an_unknown_parent_is_not_found(
    task_session: Session, make: TaskFactory, call: Callable
) -> None:
    task = make.task()

    assert _refused(lambda: call(task_session, task.id)) == (404, "not_found")


def test_nothing_here_commits(
    task_session: Session, engine: Engine, make: TaskFactory
) -> None:
    parent = make.task()
    service.complete_task(task_session, parent.id, clock=_at(8))
    loose = make.task()
    task_session.commit()
    ids = parent.id, loose.id

    def state() -> list[dict]:
        with Session(engine) as other:
            return _rows(other)

    before = state()
    for call in (
        lambda: service.create_subtask(task_session, ids[0], "Synthetic"),
        lambda: service.move_task(
            task_session, ids[1], place="subtask", parent_id=ids[0]
        ),
    ):
        call()
        assert state() == before
        task_session.rollback()
