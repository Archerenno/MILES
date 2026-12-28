"""A long random run of service calls, checked after every step.

A plain model of the containers runs beside the database. After each step every
container must hold the model's ids in the model's order, at 0..n-1. Later tasks
add their own actions to ``ACTIONS``.
"""

import random
from collections.abc import Callable

import pytest
from sqlmodel import Session, select

from conftest import TaskFactory
from miles.db.tasks import Task, TaskList
from miles.tasks import service

STEPS = 400


class Model:
    """``lists`` in order, and the task ids of each container (inbox: ``None``)."""

    def __init__(self, session: Session, make: TaskFactory, seed: int) -> None:
        self.session = session
        self.make = make
        self.random = random.Random(seed)
        self.lists: list[int] = []
        self.tasks: dict[int | None, list[int]] = {None: []}

    def some_task(self) -> tuple[int | None, int] | None:
        every = [(key, task) for key, ids in self.tasks.items() for task in ids]
        return self.random.choice(every) if every else None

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


def create_task(model: Model) -> None:
    model.tasks[None].append(model.make.task().id)


def move_task(model: Model) -> None:
    if (chosen := model.some_task()) is None:
        return
    source, task = chosen
    destination = model.random.choice(list(model.tasks))
    model.tasks[source].remove(task)
    before = model.place_before(model.tasks[destination], task)
    service.move_task(
        model.session,
        task,
        place="inbox" if destination is None else "list",
        list_id=destination,
        before_id=before,
    )


def move_list(model: Model) -> None:
    if not model.lists:
        return
    moved = model.random.choice(model.lists)
    model.lists.remove(moved)
    service.move_list(model.session, moved, model.place_before(model.lists, moved))


def delete_task(model: Model) -> None:
    if (chosen := model.some_task()) is None:
        return
    source, task = chosen
    model.tasks[source].remove(task)
    service.delete_task(model.session, task)


def delete_list(model: Model) -> None:
    empty = [key for key in model.lists if not model.tasks[key]]
    if not empty:
        return
    gone = model.random.choice(empty)
    model.lists.remove(gone)
    del model.tasks[gone]
    service.delete_list(model.session, gone)


# The weights keep a few lists and a growing set of tasks.
ACTIONS: list[tuple[Callable[[Model], None], int]] = [
    (create_list, 2),
    (create_task, 6),
    (move_task, 9),
    (move_list, 3),
    (delete_task, 3),
    (delete_list, 2),
]


def check(model: Model) -> None:
    lists = model.session.exec(select(TaskList)).all()
    assert sorted((row.position, row.id) for row in lists) == list(
        enumerate(model.lists)
    )
    stored: dict[int | None, list[tuple[int, int]]] = {key: [] for key in model.tasks}
    for task in model.session.exec(select(Task)):
        assert task.place == ("inbox" if task.list_id is None else "list")
        stored[task.list_id].append((task.position, task.id))
    for key, ids in model.tasks.items():
        assert sorted(stored[key]) == list(enumerate(ids))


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
