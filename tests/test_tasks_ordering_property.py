"""A long random run of service calls, checked after every step.

A plain model of the containers runs beside the database. After each step every
container must hold the model's ids in the model's order, at 0..n-1, and every
task must have the model's status, tags and block, with no tag left unused. No
subtask may have subtasks. Later tasks add their own actions to ``ACTIONS``.
"""

import random
from collections.abc import Callable

import pytest
from sqlmodel import Session, select

from conftest import FIXED_TODAY, TaskFactory
from miles.db.tasks import Tag, Task, TaskList, TaskTag
from miles.tasks import service
from miles.tasks.clock import FixedClock
from miles.tasks.errors import TaskError

STEPS = 400
# Few names, so tags are often shared, dropped and made again.
TAGS = ["desk", "laptop", "library", "phone"]


class Model:
    """``lists`` in order, and the task ids of each container.

    ``tasks`` holds the top-level ones (inbox: ``None``) and ``subtasks`` those of
    each parent that has any.
    """

    def __init__(self, session: Session, make: TaskFactory, seed: int) -> None:
        self.session = session
        self.make = make
        self.random = random.Random(seed)
        self.lists: list[int] = []
        self.tasks: dict[int | None, list[int]] = {None: []}
        self.subtasks: dict[int, list[int]] = {}
        self.done: set[int] = set()
        # The recurring tasks, which are in no container.
        self.repeating: set[int] = set()
        self.tags: dict[int, set[str]] = {}
        # The reason and the named tag of each blocked task.
        self.blocked: dict[int, tuple[str, str | None]] = {}

    def every_task(self) -> list[int]:
        containers = [*self.tasks.values(), *self.subtasks.values()]
        return [task for ids in containers for task in ids]

    def some_task(self) -> int | None:
        every = self.every_task()
        return self.random.choice(every) if every else None

    def top_level(self) -> list[int]:
        return [task for ids in self.tasks.values() for task in ids]

    def parent_of(self, task: int) -> int | None:
        return next((key for key, ids in self.subtasks.items() if task in ids), None)

    def take_out(self, task: int) -> int | None:
        """Remove ``task`` from its container; return the parent it was under."""
        parent = self.parent_of(task)
        if parent is None:
            next(ids for ids in self.tasks.values() if task in ids).remove(task)
        else:
            self.subtasks[parent].remove(task)
        return parent

    def settle(self, parent: int | None) -> None:
        """Give a parent the status its subtasks make it."""
        if parent is None:
            return
        if not self.subtasks.get(parent):
            self.subtasks.pop(parent, None)
        elif set(self.subtasks[parent]) <= self.done:
            self.done.add(parent)
        else:
            self.done.discard(parent)

    def place_before(self, ids: list[int], item: int) -> int | None:
        """Insert ``item`` into ``ids`` at a random place; return its follower."""
        index = self.random.randint(0, len(ids))
        before = ids[index] if index < len(ids) else None
        ids.insert(index, item)
        return before


def create_list(model: Model) -> None:
    created = model.make.list().id
    model.lists.append(created)
    model.tasks[created] = []


def some_tags(model: Model) -> set[str]:
    return set(model.random.sample(TAGS, model.random.randint(0, 2)))


def create_task(model: Model) -> None:
    tags = some_tags(model)
    created = model.make.task(tags=sorted(tags)).id
    model.tasks[None].append(created)
    model.tags[created] = tags


def create_subtask(model: Model) -> None:
    if not (parents := model.top_level()):
        return
    parent = model.random.choice(parents)
    tags = some_tags(model)
    created = service.create_subtask(
        model.session, parent, "Synthetic subtask", tags=sorted(tags)
    ).id
    model.subtasks.setdefault(parent, []).append(created)
    model.tags[created] = tags
    model.settle(parent)


def change_tags(model: Model) -> None:
    if (task := model.some_task()) is None:
        return
    tags = some_tags(model)
    model.tags[task] = tags
    if task in model.blocked and model.blocked[task][1] not in {None, *tags}:
        del model.blocked[task]
    service.update_task(
        model.session, task, clock=FixedClock(FIXED_TODAY), tags=sorted(tags)
    )


def complete_task(model: Model) -> None:
    if (task := model.some_task()) is None or task in model.subtasks:
        return
    model.done.add(task)
    model.blocked.pop(task, None)
    model.settle(model.parent_of(task))
    service.complete_task(model.session, task, clock=FixedClock(FIXED_TODAY))


def reopen_task(model: Model) -> None:
    if not (finished := sorted(model.done - set(model.subtasks))):
        return
    task = model.random.choice(finished)
    model.done.remove(task)
    model.settle(model.parent_of(task))
    service.reopen_task(model.session, task)


def block_task(model: Model) -> None:
    task = model.some_task()
    if task is None or task in model.done or task in model.subtasks:
        return
    tag = model.random.choice([None, *sorted(model.tags[task])])
    reason = "unavailable" if tag else model.random.choice(["purchase", "waiting"])
    model.blocked[task] = (reason, tag)
    service.block_task(model.session, task, reason, tag=tag)


def unblock_task(model: Model) -> None:
    if not model.blocked:
        return
    task = model.random.choice(sorted(model.blocked))
    del model.blocked[task]
    service.unblock_task(model.session, task)


def move_task(model: Model) -> None:
    """To the inbox, a list or a parent, which may be the one it is under."""
    if (task := model.some_task()) is None:
        return
    parents = [] if task in model.subtasks else model.top_level()
    parents = [parent for parent in parents if parent != task]
    old = model.take_out(task)
    if parents and model.random.random() < 0.5:
        parent = model.random.choice(parents)
        ids = model.subtasks.setdefault(parent, [])
        fields = {"place": "subtask", "parent_id": parent}
    else:
        parent = None
        key = model.random.choice(list(model.tasks))
        ids = model.tasks[key]
        fields = {"place": "inbox" if key is None else "list", "list_id": key}
    before = model.place_before(ids, task)
    service.move_task(model.session, task, before_id=before, **fields)
    model.settle(old)
    model.settle(parent)


def move_under_any_task(model: Model) -> None:
    """Ask for any task under any task; a move that would nest is refused."""
    if (task := model.some_task()) is None:
        return
    parent = model.some_task()
    allowed = (
        parent != task
        and task not in model.subtasks
        and model.parent_of(parent) is None
    )
    if allowed:
        return
    with pytest.raises(TaskError):
        service.move_task(model.session, task, place="subtask", parent_id=parent)


def move_list(model: Model) -> None:
    if not model.lists:
        return
    moved = model.random.choice(model.lists)
    model.lists.remove(moved)
    service.move_list(model.session, moved, model.place_before(model.lists, moved))


def delete_task(model: Model) -> None:
    if (task := model.some_task()) is None:
        return
    parent = model.take_out(task)
    subtasks = model.subtasks.pop(task, [])
    for gone in [task, *subtasks]:
        forget(model, gone)
    model.settle(parent)
    assert service.delete_task(model.session, task) == len(subtasks)


def forget(model: Model, task: int) -> None:
    model.done.discard(task)
    model.blocked.pop(task, None)
    del model.tags[task]


def delete_list(model: Model) -> None:
    # A done parent's subtasks are all done, so the top level says enough.
    finished = [key for key in model.lists if set(model.tasks[key]) <= model.done]
    if not finished:
        return
    gone = model.random.choice(finished)
    model.lists.remove(gone)
    for task in model.tasks.pop(gone):
        for row in [task, *model.subtasks.pop(task, [])]:
            forget(model, row)
    service.delete_list(model.session, gone)


def start_repeating(model: Model) -> None:
    candidates = sorted(set(model.top_level()) - set(model.subtasks) - model.done)
    if not candidates:
        return
    task = model.random.choice(candidates)
    model.take_out(task)
    model.repeating.add(task)
    service.update_task(
        model.session,
        task,
        clock=FixedClock(FIXED_TODAY),
        due_date=FIXED_TODAY,
        recurrence=service.Repeat("day", 1),
    )


def stop_repeating(model: Model) -> None:
    if not model.repeating:
        return
    task = model.random.choice(sorted(model.repeating))
    model.repeating.remove(task)
    model.tasks[None].append(task)
    service.update_task(
        model.session, task, clock=FixedClock(FIXED_TODAY), recurrence=None
    )


# The weights keep a few lists and a growing set of tasks.
ACTIONS: list[tuple[Callable[[Model], None], int]] = [
    (create_list, 2),
    (create_task, 6),
    (create_subtask, 5),
    (move_under_any_task, 2),
    (move_task, 9),
    (move_list, 3),
    (delete_task, 3),
    (delete_list, 2),
    (change_tags, 5),
    (complete_task, 5),
    (reopen_task, 3),
    (block_task, 4),
    (unblock_task, 1),
    (start_repeating, 4),
    (stop_repeating, 3),
]


def check(model: Model) -> None:
    lists = model.session.exec(select(TaskList)).all()
    assert sorted((row.position, row.id) for row in lists) == list(
        enumerate(model.lists)
    )
    stored: dict[int | None, list[tuple[int, int]]] = {key: [] for key in model.tasks}
    nested: dict[int, list[tuple[int, int]]] = {key: [] for key in model.subtasks}
    rows = {task.id: task for task in model.session.exec(select(Task))}
    assert model.repeating == {
        task.id for task in rows.values() if task.place == "recurring"
    }
    for task in rows.values():
        if task.place == "recurring":
            assert (task.list_id, task.parent_id, task.position) == (None,) * 3
        elif task.parent_id is None:
            assert task.place == ("inbox" if task.list_id is None else "list")
            stored[task.list_id].append((task.position, task.id))
        else:
            assert (task.place, task.list_id) == ("subtask", None)
            assert task.parent_id != task.id
            assert rows[task.parent_id].parent_id is None
            nested[task.parent_id].append((task.position, task.id))
    for key, ids in model.tasks.items():
        assert sorted(stored[key]) == list(enumerate(ids))
    for parent, ids in model.subtasks.items():
        assert sorted(nested[parent]) == list(enumerate(ids))
    names = {tag.id: tag.name for tag in model.session.exec(select(Tag))}
    tags: dict[int, set[str]] = {task: set() for task in model.tags}
    for link in model.session.exec(select(TaskTag)):
        tags[link.task_id].add(names[link.tag_id])
    assert tags == model.tags
    assert sorted(names.values()) == sorted(set().union(*tags.values()))
    for task in model.session.exec(select(Task)):
        done = task.id in model.done
        assert (task.status, task.completed_at is not None) == (
            "done" if done else "open",
            done,
        )
        reason, tag = model.blocked.get(task.id, (None, None))
        assert (task.blocked_reason, names.get(task.blocked_tag_id)) == (reason, tag)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_every_container_stays_dense_and_in_order(
    task_session: Session, make: TaskFactory, seed: int
) -> None:
    model = Model(task_session, make, seed)
    actions, weights = zip(*ACTIONS, strict=True)
    for _ in range(STEPS):
        model.random.choices(actions, weights)[0](model)
        task_session.commit()
        check(model)
