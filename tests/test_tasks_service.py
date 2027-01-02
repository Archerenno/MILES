"""Tests for the task service: lists, inbox tasks, moves and deletes."""

from collections.abc import Callable
from datetime import date

import pytest
from sqlalchemy import Engine, func
from sqlmodel import Session, select

from conftest import FIXED_TODAY, TaskFactory
from miles.db.tasks import Task, TaskList, TaskOccurrence
from miles.tasks import service
from miles.tasks.errors import TaskError


def _refused(call: Callable[[], object]) -> tuple[int, str]:
    with pytest.raises(TaskError) as excinfo:
        call()
    return excinfo.value.status, excinfo.value.code


def _count(session: Session, model: type) -> int:
    return session.exec(select(func.count()).select_from(model)).one()


def _names(session: Session) -> list[tuple[int, str]]:
    query = select(TaskList.position, TaskList.name).order_by(TaskList.position)
    return [tuple(row) for row in session.exec(query)]


def _finish(session: Session, make: TaskFactory, task: Task) -> None:
    """Mark a task done by hand: completing is a later task."""
    task.status = "done"
    task.completed_at = task.created_at
    session.add(task)
    session.flush()


def test_lists_are_created_at_the_end_with_trimmed_names(
    task_session: Session,
) -> None:
    service.create_list(task_session, "  Synthetic errands  ")
    service.create_list(task_session, "x" * 80)

    assert _names(task_session) == [(0, "Synthetic errands"), (1, "x" * 80)]


def test_a_list_is_renamed_and_may_change_only_its_case(
    task_session: Session, make: TaskFactory
) -> None:
    target = make.list("Synthetic errands")

    service.rename_list(task_session, target.id, " SYNTHETIC ERRANDS ")
    task_session.commit()

    assert _names(task_session) == [(0, "SYNTHETIC ERRANDS")]


@pytest.mark.parametrize("name", ["", "   ", "x" * 81])
def test_a_bad_list_name_is_refused(
    task_session: Session, make: TaskFactory, name: str
) -> None:
    target = make.list("Synthetic errands")
    for call in (
        lambda: service.create_list(task_session, name),
        lambda: service.rename_list(task_session, target.id, name),
    ):
        assert _refused(call) == (422, "validation_failed")
    assert _names(task_session) == [(0, "Synthetic errands")]


@pytest.mark.parametrize("name", ["Synthetic Éclair", " synthetic éCLAIR "])
def test_a_list_name_differing_only_in_case_is_refused(
    task_session: Session, make: TaskFactory, name: str
) -> None:
    make.list("Synthetic Éclair")
    other = make.list("Synthetic other")
    for call in (
        lambda: service.create_list(task_session, name),
        lambda: service.rename_list(task_session, other.id, name),
    ):
        assert _refused(call) == (409, "list_name_taken")
    assert len(_names(task_session)) == 2


def test_lists_are_moved(task_session: Session, make: TaskFactory) -> None:
    make.list("a")
    b = make.list("b")
    c = make.list("c")

    service.move_list(task_session, c.id, b.id)
    assert _names(task_session) == [(0, "a"), (1, "c"), (2, "b")]

    service.move_list(task_session, c.id, None)
    assert _names(task_session) == [(0, "a"), (1, "b"), (2, "c")]

    assert _refused(lambda: service.move_list(task_session, c.id, 999)) == (
        409,
        "stale_order",
    )


def test_a_list_with_an_open_task_cannot_be_deleted(
    task_session: Session, make: TaskFactory
) -> None:
    target = make.list()
    _finish(task_session, make, make.task(target))
    make.task(target)

    call = lambda: service.delete_list(task_session, target.id)  # noqa: E731

    assert _refused(call) == (409, "list_not_empty")
    task_session.commit()
    assert _count(task_session, Task) == 2
    assert _count(task_session, TaskList) == 1


def test_an_open_subtask_also_keeps_its_list(
    task_session: Session, make: TaskFactory
) -> None:
    target = make.list()
    parent = make.task(target)
    _finish(task_session, make, parent)
    task_session.add(
        Task(title="Synthetic sub", place="subtask", parent_id=parent.id, position=0)
    )

    call = lambda: service.delete_list(task_session, target.id)  # noqa: E731

    assert _refused(call) == (409, "list_not_empty")


def test_deleting_a_list_removes_its_done_tasks_and_counts_them(
    task_session: Session, make: TaskFactory
) -> None:
    make.list("a")
    target = make.list("b")
    make.list("c")
    parent = make.task(target)
    _finish(task_session, make, parent)
    _finish(task_session, make, make.task(target))
    sub = Task(title="Synthetic sub", place="subtask", parent_id=parent.id, position=0)
    task_session.add(sub)
    _finish(task_session, make, sub)
    kept = make.task()

    assert service.delete_list(task_session, target.id) == 3
    task_session.commit()

    assert list(task_session.exec(select(Task.id))) == [kept.id]
    assert _names(task_session) == [(0, "a"), (1, "c")]


def test_an_empty_list_is_deleted(task_session: Session, make: TaskFactory) -> None:
    target = make.list()

    assert service.delete_list(task_session, target.id) == 0
    assert _count(task_session, TaskList) == 0


def test_a_new_task_goes_to_the_end_of_the_inbox(task_session: Session) -> None:
    first = service.create_inbox_task(task_session, "  Synthetic first  ")
    second = service.create_inbox_task(
        task_session,
        "x" * 200,
        notes=" kept as typed " + "n" * 9_985,
        due_date=date(2100, 12, 31),
        deadline_type="hard",
        rough_minutes=1440,
    )

    assert (first.title, first.place, first.position) == ("Synthetic first", "inbox", 0)
    assert (first.status, first.notes, first.due_date, first.deadline_type) == (
        "open",
        "",
        None,
        None,
    )
    assert first.id is not None
    assert (second.position, second.deadline_type, second.rough_minutes) == (
        1,
        "hard",
        1440,
    )
    assert len(second.notes) == 10_000
    assert second.notes.startswith(" kept")


@pytest.mark.parametrize("due", [date(2000, 1, 1), FIXED_TODAY])
def test_a_due_date_without_a_type_is_soft(task_session: Session, due: date) -> None:
    task = service.create_inbox_task(
        task_session, "Synthetic", due_date=due, rough_minutes=1
    )

    assert (task.due_date, task.deadline_type, task.rough_minutes) == (due, "soft", 1)


@pytest.mark.parametrize(
    "fields",
    [
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"notes": "n" * 10_001},
        {"due_date": date(1999, 12, 31)},
        {"due_date": date(2101, 1, 1)},
        {"due_date": FIXED_TODAY, "deadline_type": "firm"},
        {"deadline_type": "hard"},
        {"rough_minutes": 0},
        {"rough_minutes": 1441},
    ],
)
def test_a_bad_task_is_refused(task_session: Session, fields: dict) -> None:
    fields = {"title": "Synthetic", **fields}

    call = lambda: service.create_inbox_task(task_session, **fields)  # noqa: E731

    assert _refused(call) == (422, "validation_failed")
    assert _count(task_session, Task) == 0


@pytest.mark.parametrize(
    ("place", "with_list"),
    [
        ("inbox", True),
        ("list", False),
        ("subtask", False),
        ("subtask", True),
        ("recurring", False),
    ],
)
def test_a_bad_destination_is_refused(
    task_session: Session, make: TaskFactory, place: str, with_list: bool
) -> None:
    target = make.list()
    task = make.task()

    call = lambda: service.move_task(  # noqa: E731
        task_session, task.id, place=place, list_id=target.id if with_list else None
    )

    assert _refused(call) == (422, "validation_failed")
    assert task.place == "inbox"


@pytest.mark.parametrize("place", ["recurring", "checklist"])
def test_a_task_without_a_position_is_not_moved(
    task_session: Session, make: TaskFactory, place: str
) -> None:
    other = _task_in(task_session, make, place)

    call = lambda: service.move_task(task_session, other.id, place="inbox")  # noqa: E731

    code = "checklist_task_fixed" if place == "checklist" else "task_not_movable"
    assert _refused(call) == (409, code)
    assert other.place == place


def _task_in(session: Session, make: TaskFactory, place: str) -> Task:
    """A task made by hand in a place that a later task fills."""
    fields: dict = {
        "subtask": lambda: {"parent_id": make.task().id, "position": 0},
        "recurring": lambda: {
            "due_date": FIXED_TODAY,
            "deadline_type": "soft",
            "recur_unit": "day",
            "recur_interval": 1,
            "recur_anchor": FIXED_TODAY,
            "overdue_policy": "must_do",
        },
        "checklist": dict,
    }[place]()
    task = Task(title="Synthetic", place=place, **fields)
    session.add(task)
    session.flush()
    return task


@pytest.mark.parametrize("place", ["subtask", "recurring", "checklist"])
def test_a_task_in_any_place_is_deleted(
    task_session: Session, make: TaskFactory, place: str
) -> None:
    task = _task_in(task_session, make, place)
    before = _count(task_session, Task)

    service.delete_task(task_session, task.id)
    task_session.commit()

    assert _count(task_session, Task) == before - 1


def test_deleting_a_task_takes_its_subtasks_and_occurrences(
    task_session: Session, make: TaskFactory
) -> None:
    parent = make.task()
    task_session.add(
        Task(title="Synthetic sub", place="subtask", parent_id=parent.id, position=0)
    )
    repeating = _task_in(task_session, make, "recurring")
    task_session.add(
        TaskOccurrence(
            task_id=repeating.id,
            due_date=FIXED_TODAY,
            outcome="done",
            closed_on=FIXED_TODAY,
        )
    )
    task_session.flush()

    service.delete_task(task_session, parent.id)
    service.delete_task(task_session, repeating.id)
    task_session.commit()

    assert _count(task_session, Task) == 0
    assert _count(task_session, TaskOccurrence) == 0


@pytest.mark.parametrize(
    "call",
    [
        lambda s, task, target: service.rename_list(s, 999, "Synthetic"),
        lambda s, task, target: service.move_list(s, 999, None),
        lambda s, task, target: service.delete_list(s, 999),
        lambda s, task, target: service.move_task(s, 999, place="inbox"),
        lambda s, task, target: service.move_task(s, task, place="list", list_id=999),
        lambda s, task, target: service.delete_task(s, 999),
    ],
)
def test_an_unknown_id_is_not_found(
    task_session: Session, make: TaskFactory, call: Callable
) -> None:
    target = make.list()
    task = make.task()

    assert _refused(lambda: call(task_session, task.id, target.id)) == (
        404,
        "not_found",
    )


def test_no_function_commits(
    task_session: Session, engine: Engine, make: TaskFactory
) -> None:
    doomed_list = make.list()
    doomed_task = make.task()
    kept = make.list("Synthetic kept")
    task = make.task()
    task_session.commit()

    def state() -> tuple:
        with Session(engine) as other:
            return (
                _names(other),
                sorted(
                    tuple(row)
                    for row in other.exec(select(Task.id, Task.place, Task.position))
                ),
            )

    before = state()
    for call in (
        lambda: service.create_list(task_session, "Synthetic new"),
        lambda: service.rename_list(task_session, kept.id, "Synthetic renamed"),
        lambda: service.move_list(task_session, kept.id, doomed_list.id),
        lambda: service.delete_list(task_session, doomed_list.id),
        lambda: service.create_inbox_task(task_session, "Synthetic new"),
        lambda: service.move_task(task_session, task.id, place="list", list_id=kept.id),
        lambda: service.delete_task(task_session, doomed_task.id),
    ):
        call()
        assert state() == before
        task_session.rollback()
