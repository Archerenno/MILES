"""Tests for the tasks runtime: one clock and one plain lock."""

import importlib
import threading

import pytest

from miles.tasks.clock import Clock, FixedClock
from miles.tasks.runtime import TasksRuntime


def test_the_default_clock_is_the_system_clock() -> None:
    assert type(TasksRuntime().clock) is Clock


def test_a_given_clock_is_kept(fixed_clock: FixedClock) -> None:
    assert TasksRuntime(fixed_clock).clock is fixed_clock


def test_each_runtime_has_its_own_free_lock() -> None:
    first, second = TasksRuntime(), TasksRuntime()
    assert first.lock is not second.lock
    assert not first.lock.locked()
    assert not second.lock.locked()


def test_another_thread_can_release_the_lock() -> None:
    # A request may take and release it on different worker threads.
    lock = TasksRuntime().lock
    assert lock.acquire(blocking=False)
    thread = threading.Thread(target=lock.release)
    thread.start()
    thread.join()
    assert not lock.locked()


def test_a_held_lock_keeps_another_thread_out() -> None:
    lock = TasksRuntime().lock
    taken = []
    with lock:
        thread = threading.Thread(
            target=lambda: taken.append(lock.acquire(blocking=False))
        )
        thread.start()
        thread.join()
    assert taken == [False]


@pytest.mark.parametrize(
    "name",
    ["miles.tasks", "miles.tasks.clock", "miles.tasks.runtime", "miles.tasks.errors"],
)
def test_importing_builds_nothing(name: str) -> None:
    built = (Clock, TasksRuntime, type(threading.Lock()))
    module = importlib.import_module(name)
    assert [key for key, value in vars(module).items() if isinstance(value, built)] == (
        []
    )
