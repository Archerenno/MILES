"""Tests for the task service: edits, tags, completion and blocking."""

from collections.abc import Callable
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import Engine
from sqlmodel import Session, select

from conftest import FIXED_TODAY, TaskFactory
from miles.db.tasks import Tag, Task, TaskTag
from miles.tasks import service
from miles.tasks.clock import FixedClock
from miles.tasks.errors import TaskError


def _refused(call: Callable[[], object]) -> tuple[int, str]:
    with pytest.raises(TaskError) as excinfo:
        call()
    return excinfo.value.status, excinfo.value.code


def _tags(session: Session, task: Task) -> list[str]:
    query = select(Tag.name).join(TaskTag).where(TaskTag.task_id == task.id)
    return sorted(session.exec(query))


def _all_tags(session: Session) -> list[str]:
    return sorted(session.exec(select(Tag.name)))


def _block(task: Task, session: Session) -> tuple[str | None, str | None]:
    tag = None
    if task.blocked_tag_id is not None:
        tag = session.get(Tag, task.blocked_tag_id).name
    return task.blocked_reason, tag


def _row(session: Session, task: Task) -> dict:
    """The task as stored, without the time of its last change."""
    session.refresh(task)
    return task.model_dump(exclude={"updated_at"})


def _recurring(session: Session) -> Task:
    """A recurring task made by hand: a later task makes them."""
    task = Task(
        title="Synthetic repeat",
        place="recurring",
        due_date=FIXED_TODAY,
        deadline_type="soft",
        recur_unit="day",
        recur_interval=1,
        recur_anchor=FIXED_TODAY,
        overdue_policy="must_do",
    )
    session.add(task)
    session.flush()
    return task


def test_fields_are_edited_and_the_others_are_kept(
    task_session: Session, make: TaskFactory
) -> None:
    task = make.task(rough_minutes=5, tags=["desk"])

    service.update_task(
        task_session,
        task.id,
        title="  Synthetic renamed  ",
        notes=" as typed ",
        due_date=date(2031, 7, 1),
        deadline_type="hard",
        rough_minutes=30,
    )
    task_session.commit()

    assert (task.title, task.notes, task.rough_minutes) == (
        "Synthetic renamed",
        " as typed ",
        30,
    )
    assert (task.due_date, task.deadline_type) == (date(2031, 7, 1), "hard")

    before = _row(task_session, task)
    service.update_task(task_session, task.id)
    assert _row(task_session, task) == before
    service.update_task(task_session, task.id, title="Synthetic again")
    assert _row(task_session, task) == {**before, "title": "Synthetic again"}
    assert _tags(task_session, task) == ["desk"]


def test_none_clears_a_field(task_session: Session, make: TaskFactory) -> None:
    task = make.task(
        notes="Synthetic", due_date=FIXED_TODAY, rough_minutes=5, tags=["desk"]
    )

    service.update_task(
        task_session, task.id, notes=None, rough_minutes=None, tags=None
    )

    assert (task.notes, task.rough_minutes, task.due_date) == ("", None, FIXED_TODAY)
    assert _all_tags(task_session) == []


@pytest.mark.parametrize(
    ("start", "change", "expected"),
    [
        ({}, {"due_date": date(2000, 1, 1)}, (date(2000, 1, 1), "soft")),
        ({}, {"due_date": date(2100, 12, 31)}, (date(2100, 12, 31), "soft")),
        ({"deadline_type": "hard"}, {"due_date": date(2031, 7, 1)}, "hard"),
        ({"deadline_type": "hard"}, {"deadline_type": None}, "soft"),
        ({}, {"due_date": FIXED_TODAY, "deadline_type": None}, "soft"),
        ({"deadline_type": "hard"}, {"due_date": None}, (None, None)),
        (
            {"deadline_type": "hard"},
            {"due_date": None, "deadline_type": None},
            (None, None),
        ),
    ],
)
def test_the_deadline_type_follows_the_due_date(
    task_session: Session,
    make: TaskFactory,
    start: dict,
    change: dict,
    expected: object,
) -> None:
    if start:
        start = {"due_date": FIXED_TODAY, **start}
    task = make.task(**start)

    service.update_task(task_session, task.id, **change)
    task_session.commit()

    if isinstance(expected, str):
        expected = (change.get("due_date", FIXED_TODAY), expected)
    assert (task.due_date, task.deadline_type) == expected


@pytest.mark.parametrize(
    "change",
    [
        {"title": "   "},
        {"title": None},
        {"title": "x" * 201},
        {"notes": "n" * 10_001},
        {"due_date": date(1999, 12, 31)},
        {"due_date": date(2101, 1, 1)},
        {"due_date": FIXED_TODAY, "deadline_type": "firm"},
        {"deadline_type": "hard"},
        {"rough_minutes": 0},
        {"rough_minutes": 1441},
        {"tags": [" "]},
        {"tags": ["x" * 41]},
    ],
)
def test_a_bad_edit_changes_nothing(
    task_session: Session, make: TaskFactory, change: dict
) -> None:
    task = make.task(tags=["desk"])
    before = _row(task_session, task)
    # A good field beside the bad one must not be applied either.
    good = {"notes": "Synthetic"} if "title" in change else {"title": "Synthetic new"}

    call = lambda: service.update_task(  # noqa: E731
        task_session, task.id, **{**good, "tags": ["phone"], **change}
    )

    assert _refused(call) == (422, "validation_failed")
    assert _row(task_session, task) == before
    assert _all_tags(task_session) == ["desk"]


def test_a_recurring_task_keeps_its_due_date(task_session: Session) -> None:
    task = _recurring(task_session)

    call = lambda: service.update_task(task_session, task.id, due_date=None)  # noqa: E731

    assert _refused(call) == (409, "recurring_needs_due_date")
    service.update_task(task_session, task.id, title="Synthetic renamed")
    assert (task.title, task.due_date) == ("Synthetic renamed", FIXED_TODAY)


def test_tags_are_trimmed_lowered_shared_and_replaced(
    task_session: Session, make: TaskFactory
) -> None:
    first = make.task(tags=["  Library ", "LIBRARY", "x" * 40])
    second = make.task(tags=["library", "Éclair"])

    assert _tags(task_session, first) == ["library", "x" * 40]
    assert _all_tags(task_session) == ["library", "x" * 40, "éclair"]

    service.update_task(task_session, first.id, tags=["ÉCLAIR", "phone"])
    task_session.commit()

    assert _tags(task_session, first) == ["phone", "éclair"]
    assert _tags(task_session, second) == ["library", "éclair"]
    # "x" * 40 had no other task; "library" still has one.
    assert _all_tags(task_session) == ["library", "phone", "éclair"]


@pytest.mark.parametrize("tags", [[""], ["ok", "x" * 41]])
def test_a_new_task_with_a_bad_tag_is_refused(
    task_session: Session, tags: list[str]
) -> None:
    call = lambda: service.create_inbox_task(task_session, "Synthetic", tags=tags)  # noqa: E731

    assert _refused(call) == (422, "validation_failed")
    assert list(task_session.exec(select(Task))) == []
    assert _all_tags(task_session) == []


def test_deleting_a_task_deletes_its_last_tags(
    task_session: Session, make: TaskFactory
) -> None:
    doomed = make.task(tags=["desk", "laptop"])
    make.task(tags=["desk"])
    service.block_task(task_session, doomed.id, "unavailable", tag="laptop")
    sub = Task(title="Synthetic sub", place="subtask", parent_id=doomed.id, position=0)
    task_session.add(sub)
    task_session.flush()
    service.update_task(task_session, sub.id, tags=["phone"])
    service.block_task(task_session, sub.id, "unavailable", tag="phone")
    task_session.commit()

    service.delete_task(task_session, doomed.id)
    task_session.commit()

    assert _all_tags(task_session) == ["desk"]


def test_deleting_a_recurring_task_deletes_its_last_tag(task_session: Session) -> None:
    task = _recurring(task_session)
    service.update_task(task_session, task.id, tags=["desk"])
    service.block_task(task_session, task.id, "unavailable", tag="desk")

    service.delete_task(task_session, task.id)
    task_session.commit()

    assert _all_tags(task_session) == []


def test_deleting_a_list_deletes_its_last_tags(
    task_session: Session, make: TaskFactory
) -> None:
    target = make.list()
    task = make.task(target, tags=["desk", "laptop"])
    make.task(tags=["desk"])
    service.complete_task(task_session, task.id, clock=FixedClock(FIXED_TODAY))

    service.delete_list(task_session, target.id)
    task_session.commit()

    assert _all_tags(task_session) == ["desk"]


@pytest.mark.parametrize("place", ["inbox", "list"])
def test_a_reopened_task_is_at_its_old_position(
    task_session: Session,
    make: TaskFactory,
    fixed_clock: FixedClock,
    place: str,
) -> None:
    target = make.list() if place == "list" else None
    tasks = [make.task(target) for _ in range(4)]
    ids = [task.id for task in tasks]
    now = datetime(2031, 6, 3, 8, 30, tzinfo=UTC)
    fixed_clock.move_to(FIXED_TODAY, now)

    service.complete_task(task_session, ids[1], clock=fixed_clock)
    task_session.commit()
    assert (tasks[1].status, tasks[1].completed_at, tasks[1].position) == (
        "done",
        now,
        1,
    )

    service.reopen_task(task_session, ids[1])
    task_session.commit()

    assert (tasks[1].status, tasks[1].completed_at) == ("open", None)
    assert [(task.id, task.position) for task in tasks] == [
        (task_id, index) for index, task_id in enumerate(ids)
    ]


def test_completing_or_reopening_twice_changes_nothing(
    task_session: Session, make: TaskFactory, fixed_clock: FixedClock
) -> None:
    task = make.task()
    opened = _row(task_session, task)
    service.reopen_task(task_session, task.id)
    assert _row(task_session, task) == opened

    service.complete_task(task_session, task.id, clock=fixed_clock)
    task_session.commit()
    done, changed = _row(task_session, task), task.updated_at
    fixed_clock.move_to(date(2031, 6, 9))
    service.complete_task(task_session, task.id, clock=fixed_clock)
    task_session.commit()

    assert _row(task_session, task) == done
    assert task.updated_at == changed


def test_a_recurring_task_is_not_completed_or_reopened_here(
    task_session: Session, fixed_clock: FixedClock
) -> None:
    task = _recurring(task_session)
    for call in (
        lambda: service.complete_task(task_session, task.id, clock=fixed_clock),
        lambda: service.reopen_task(task_session, task.id),
    ):
        assert _refused(call) == (409, "task_recurring")
    assert (task.status, task.completed_at) == ("open", None)


@pytest.mark.parametrize(
    ("reason", "tag", "stored"),
    [
        ("unavailable", " LapTop ", ("unavailable", "laptop")),
        ("purchase", None, ("purchase", None)),
        ("waiting", None, ("waiting", None)),
    ],
)
def test_blocking_and_unblocking_change_only_the_block(
    task_session: Session,
    make: TaskFactory,
    reason: str,
    tag: str | None,
    stored: tuple,
) -> None:
    target = make.list()
    make.task(target)
    task = make.task(target, due_date=FIXED_TODAY, tags=["laptop"])
    before = _row(task_session, task)

    service.block_task(task_session, task.id, reason, tag=tag)
    task_session.commit()

    assert _block(task, task_session) == stored
    blocked = _row(task_session, task)
    assert {key for key in before if before[key] != blocked[key]} <= {
        "blocked_reason",
        "blocked_tag_id",
    }

    service.unblock_task(task_session, task.id)
    task_session.commit()
    assert _row(task_session, task) == before
    assert _tags(task_session, task) == ["laptop"]


def test_a_new_block_replaces_the_old_one(
    task_session: Session, make: TaskFactory
) -> None:
    task = make.task(tags=["laptop"])
    service.block_task(task_session, task.id, "unavailable", tag="laptop")

    service.block_task(task_session, task.id, "waiting")
    task_session.commit()

    assert _block(task, task_session) == ("waiting", None)


@pytest.mark.parametrize(
    ("reason", "tag", "refusal"),
    [
        ("unavailable", "phone", (409, "tag_not_on_task")),
        ("unavailable", "unheard of", (409, "tag_not_on_task")),
        ("unavailable", None, (422, "validation_failed")),
        ("purchase", "laptop", (422, "validation_failed")),
        ("tired", None, (422, "unknown_blocked_reason")),
        ("", None, (422, "unknown_blocked_reason")),
    ],
)
def test_a_bad_block_is_refused(
    task_session: Session,
    make: TaskFactory,
    reason: str,
    tag: str | None,
    refusal: tuple[int, str],
) -> None:
    task = make.task(tags=["laptop"])
    make.task(tags=["phone"])

    call = lambda: service.block_task(task_session, task.id, reason, tag=tag)  # noqa: E731

    assert _refused(call) == refusal
    assert _block(task, task_session) == (None, None)


def test_a_done_task_cannot_be_blocked(
    task_session: Session, make: TaskFactory, fixed_clock: FixedClock
) -> None:
    task = make.task()
    service.complete_task(task_session, task.id, clock=fixed_clock)

    call = lambda: service.block_task(task_session, task.id, "waiting")  # noqa: E731

    assert _refused(call) == (409, "task_done")
    assert task.blocked_reason is None


def test_completing_a_blocked_task_clears_the_block(
    task_session: Session, make: TaskFactory, fixed_clock: FixedClock
) -> None:
    task = make.task(tags=["laptop"])
    service.block_task(task_session, task.id, "unavailable", tag="laptop")

    service.complete_task(task_session, task.id, clock=fixed_clock)
    task_session.commit()

    assert _block(task, task_session) == (None, None)
    assert _tags(task_session, task) == ["laptop"]


@pytest.mark.parametrize("shared", [False, True])
def test_taking_the_named_tag_off_clears_the_block(
    task_session: Session, make: TaskFactory, shared: bool
) -> None:
    task = make.task(tags=["desk", "laptop"])
    if shared:
        make.task(tags=["laptop"])
    service.block_task(task_session, task.id, "unavailable", tag="laptop")

    service.update_task(task_session, task.id, tags=["LAPTOP"])
    assert _block(task, task_session) == ("unavailable", "laptop")

    service.update_task(task_session, task.id, tags=["desk"])
    task_session.commit()

    assert _block(task, task_session) == (None, None)
    assert _all_tags(task_session) == (["desk", "laptop"] if shared else ["desk"])


def test_taking_off_a_tag_keeps_another_reason(
    task_session: Session, make: TaskFactory
) -> None:
    task = make.task(tags=["laptop"])
    service.block_task(task_session, task.id, "purchase")

    service.update_task(task_session, task.id, tags=[])

    assert task.blocked_reason == "purchase"


@pytest.mark.parametrize(
    "call",
    [
        lambda s, clock: service.update_task(s, 999, title="Synthetic"),
        lambda s, clock: service.complete_task(s, 999, clock=clock),
        lambda s, clock: service.reopen_task(s, 999),
        lambda s, clock: service.block_task(s, 999, "waiting"),
        lambda s, clock: service.unblock_task(s, 999),
    ],
)
def test_an_unknown_task_is_not_found(
    task_session: Session, fixed_clock: FixedClock, call: Callable
) -> None:
    assert _refused(lambda: call(task_session, fixed_clock)) == (404, "not_found")


def test_no_function_commits(
    task_session: Session,
    engine: Engine,
    make: TaskFactory,
    fixed_clock: FixedClock,
) -> None:
    open_task = make.task(tags=["desk"])
    done = make.task()
    service.complete_task(task_session, done.id, clock=fixed_clock)
    blocked = make.task()
    service.block_task(task_session, blocked.id, "waiting")
    task_session.commit()
    ids = open_task.id, done.id, blocked.id

    def state() -> tuple:
        with Session(engine) as other:
            return (
                [task.model_dump() for task in other.exec(select(Task))],
                _all_tags(other),
            )

    before = state()
    for call in (
        lambda: service.update_task(task_session, ids[0], title="New", tags=["new"]),
        lambda: service.complete_task(task_session, ids[0], clock=fixed_clock),
        lambda: service.reopen_task(task_session, ids[1]),
        lambda: service.block_task(task_session, ids[0], "purchase"),
        lambda: service.unblock_task(task_session, ids[2]),
    ):
        call()
        assert state() == before
        task_session.rollback()
