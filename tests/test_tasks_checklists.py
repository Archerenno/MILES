"""Tests for checklist templates, series, generation and generated tasks."""

from collections.abc import Callable
from datetime import date

import pytest
from sqlalchemy import Engine, func
from sqlmodel import Session, col, select

from conftest import FIXED_TODAY, TaskFactory
from miles.db.checklists import (
    ChecklistItem,
    ChecklistOccurrence,
    ChecklistOccurrenceTask,
    ChecklistSection,
    ChecklistSeries,
    ChecklistTemplate,
)
from miles.db.tasks import Tag, Task
from miles.tasks import checklists, service
from miles.tasks.catchup import catch_up
from miles.tasks.checklists import Item, Section
from miles.tasks.clock import FixedClock
from miles.tasks.errors import TaskError
from miles.tasks.service import Repeat

WEEKLY = Repeat("day", 7)
DAILY = Repeat("day", 1)

TREE = (
    Section("Before", (Item("Read the notes"), Item("Skim ahead", optional=True))),
    Section("After", (Item("Do the exercises"),)),
)


def _day(number: int) -> date:
    return date(2031, 3, number)


def _refused(call: Callable[[], object]) -> tuple[int, str]:
    with pytest.raises(TaskError) as excinfo:
        call()
    return excinfo.value.status, excinfo.value.code


def _count(session: Session, model: type) -> int:
    return session.exec(select(func.count()).select_from(model)).one()


def _template(session: Session, name: str = "Synthetic lecture") -> int:
    return checklists.create_template(session, name, TREE).id


def _series(
    session: Session,
    template_id: int,
    label: str = "SYNTH101 Monday lecture",
    *,
    first: date = date(2031, 3, 3),
    last: date = date(2031, 3, 31),
    rule: Repeat = WEEKLY,
) -> ChecklistSeries:
    return checklists.create_series(
        session,
        template_id,
        label,
        first_date=first,
        last_date=last,
        recurrence=rule,
    )


def _dates(session: Session, series: ChecklistSeries) -> list[date]:
    query = select(ChecklistOccurrence.occurrence_date).where(
        ChecklistOccurrence.series_id == series.id
    )
    return list(session.exec(query.order_by(ChecklistOccurrence.occurrence_date)))


def _links(session: Session, day: date) -> list[tuple]:
    """The link rows of the occurrence on ``day``, with their task titles."""
    query = (
        select(ChecklistOccurrenceTask, Task)
        .join(Task)
        .join(ChecklistOccurrence)
        .where(ChecklistOccurrence.occurrence_date == day)
        .order_by(col(ChecklistOccurrenceTask.position))
    )
    return [
        (link.position, link.section_title, task.title, link.optional)
        for link, task in session.exec(query)
    ]


def _tasks(session: Session) -> list[Task]:
    return list(session.exec(select(Task).order_by(col(Task.id))))


def _rows(session: Session) -> tuple:
    """Everything generation writes, without ids or timestamps."""
    occurrences = session.exec(
        select(
            ChecklistOccurrence.series_id,
            ChecklistOccurrence.occurrence_date,
            ChecklistOccurrenceTask.position,
            ChecklistOccurrenceTask.section_title,
            Task.title,
            Task.place,
            Task.status,
        )
        .join(
            ChecklistOccurrenceTask,
            col(ChecklistOccurrenceTask.occurrence_id) == col(ChecklistOccurrence.id),
        )
        .join(Task, col(Task.id) == col(ChecklistOccurrenceTask.task_id))
    ).all()
    through = session.exec(
        select(ChecklistSeries.id, ChecklistSeries.generated_through)
    ).all()
    return sorted(map(tuple, occurrences)), sorted(map(tuple, through))


# Templates


def test_a_template_is_stored_in_array_order_and_dense(task_session: Session) -> None:
    made = checklists.create_template(
        task_session,
        "  Synthetic lecture ",
        [Section(" Before ", [Item(" Read ")]), Section("After", [])],
    )

    assert checklists.get_template(task_session, made.id) == checklists.Template(
        made.id,
        "Synthetic lecture",
        (Section("Before", (Item("Read"),)), Section("After", ())),
    )
    sections = task_session.exec(
        select(ChecklistSection.title, ChecklistSection.position).order_by(
            ChecklistSection.id
        )
    ).all()
    assert list(map(tuple, sections)) == [("Before", 0), ("After", 1)]
    assert task_session.exec(select(ChecklistItem.position)).all() == [0]


def test_templates_are_listed_by_name(task_session: Session) -> None:
    for name in ("synthetic b", "Synthetic C", "Synthetic A"):
        checklists.create_template(task_session, name)

    names = [row.name for row in checklists.list_templates(task_session)]

    assert names == ["Synthetic A", "synthetic b", "Synthetic C"]


def test_a_template_is_replaced_as_a_whole(task_session: Session) -> None:
    template_id = _template(task_session)
    other = _template(task_session, "Synthetic lab")
    new = (Section("Only", (Item("Third"), Item("First", True))),)

    checklists.replace_template(task_session, template_id, "SYNTHETIC LECTURE", new)
    task_session.commit()

    read = checklists.get_template(task_session, template_id)
    assert (read.name, read.sections) == ("SYNTHETIC LECTURE", new)
    assert checklists.get_template(task_session, other).sections == TREE
    assert _count(task_session, ChecklistSection) == 3
    assert _count(task_session, ChecklistItem) == 5
    positions = task_session.exec(
        select(ChecklistItem.position).where(
            col(ChecklistItem.title).in_(["Third", "First"])
        )
    ).all()
    assert sorted(positions) == [0, 1]


def test_longest_names_and_titles_are_accepted(task_session: Session) -> None:
    tree = [Section("s" * 80, [Item("i" * 200)])]

    made = checklists.create_template(task_session, "n" * 80, tree)
    series = _series(task_session, made.id, "l" * 80)

    assert series.label == "l" * 80


@pytest.mark.parametrize(
    ("name", "sections"),
    [
        (" ", TREE),
        ("n" * 81, TREE),
        ("New", [Section(" ")]),
        ("New", [Section("s" * 81)]),
        ("New", [Section("Fine", [Item(" ")])]),
        ("New", [Section("Fine"), Section("Fine", [Item("i" * 201)])]),
    ],
)
def test_a_bad_template_is_refused_and_changes_nothing(
    task_session: Session, name: str, sections: list
) -> None:
    template_id = _template(task_session)
    before = checklists.get_template(task_session, template_id)

    for call in (
        lambda: checklists.create_template(task_session, name, sections),
        lambda: checklists.replace_template(task_session, template_id, name, sections),
    ):
        assert _refused(call) == (422, "validation_failed")

    assert checklists.get_template(task_session, template_id) == before
    assert _count(task_session, ChecklistTemplate) == 1


def test_a_template_name_is_unique_ignoring_case(task_session: Session) -> None:
    _template(task_session)
    other = _template(task_session, "Synthetic lab")

    for call in (
        lambda: checklists.create_template(task_session, "SYNTHETIC LECTURE"),
        lambda: checklists.replace_template(
            task_session, other, "synthetic lecture", ()
        ),
    ):
        assert _refused(call) == (409, "template_name_taken")


def test_a_template_in_use_is_not_deleted(task_session: Session) -> None:
    template_id = _template(task_session)
    series = _series(task_session, template_id)

    call = lambda: checklists.delete_template(task_session, template_id)  # noqa: E731
    assert _refused(call) == (409, "template_in_use")
    assert checklists.get_template(task_session, template_id).sections == TREE

    checklists.delete_series(task_session, series.id)
    checklists.delete_template(task_session, template_id)
    task_session.commit()

    for model in (ChecklistTemplate, ChecklistSection, ChecklistItem):
        assert _count(task_session, model) == 0


@pytest.mark.parametrize(
    "call",
    [
        lambda s: checklists.get_template(s, 9),
        lambda s: checklists.replace_template(s, 9, "New", ()),
        lambda s: checklists.delete_template(s, 9),
        lambda s: _series(s, 9),
        lambda s: checklists.get_series(s, 9),
        lambda s: checklists.update_series(s, 9, label="New"),
        lambda s: checklists.delete_series(s, 9),
    ],
)
def test_a_missing_row_is_not_found(task_session: Session, call: Callable) -> None:
    assert _refused(lambda: call(task_session)) == (404, "not_found")


# Series


def test_series_are_created_listed_and_read(task_session: Session) -> None:
    template_id = _template(task_session)
    other = _template(task_session, "Synthetic lab")
    first = _series(task_session, template_id, " SYNTH101 Monday lecture ")
    second = _series(task_session, other, "SYNTH101 Monday lecture")

    assert [row.id for row in checklists.list_series(task_session)] == [
        first.id,
        second.id,
    ]
    read = checklists.get_series(task_session, first.id)
    assert (read.label, read.recur_unit, read.recur_interval) == (
        "SYNTH101 Monday lecture",
        "day",
        7,
    )
    assert (read.first_date, read.last_date, read.generated_through) == (
        _day(3),
        _day(31),
        None,
    )


def test_a_label_is_unique_within_its_template(task_session: Session) -> None:
    template_id = _template(task_session)
    _series(task_session, template_id)
    other = _series(task_session, template_id, "SYNTH101 Thursday lecture")

    for call in (
        lambda: _series(task_session, template_id, "synth101 monday lecture"),
        lambda: checklists.update_series(
            task_session, other.id, label="SYNTH101 MONDAY LECTURE"
        ),
    ):
        assert _refused(call) == (409, "series_label_taken")

    checklists.update_series(task_session, other.id, label="synth101 thursday lecture")
    assert other.label == "synth101 thursday lecture"


@pytest.mark.parametrize(
    "bad",
    [
        {"label": " "},
        {"label": "l" * 81},
        {"first": date(1999, 12, 31)},
        {"last": date(2101, 1, 1)},
        {"first": _day(4), "last": _day(3)},
        {"rule": Repeat("week", 1)},
        {"rule": Repeat("day", 0)},
        {"rule": Repeat("day", 1000)},
    ],
)
def test_a_bad_series_is_refused(task_session: Session, bad: dict) -> None:
    template_id = _template(task_session)

    call = lambda: _series(task_session, template_id, **bad)  # noqa: E731

    assert _refused(call) == (422, "validation_failed")
    assert _count(task_session, ChecklistSeries) == 0


@pytest.mark.parametrize(
    "change",
    [
        {"label": None},
        {"label": " "},
        {"last_date": None},
        {"last_date": _day(2)},
        {"last_date": date(2101, 1, 1)},
    ],
)
def test_a_bad_series_change_is_refused(task_session: Session, change: dict) -> None:
    series = _series(task_session, _template(task_session))

    call = lambda: checklists.update_series(  # noqa: E731
        task_session, series.id, **{"label": "New", **change}
    )

    assert _refused(call) == (422, "validation_failed")
    assert (series.label, series.last_date) == ("SYNTH101 Monday lecture", _day(31))


def test_deleting_a_series_deletes_its_occurrences_and_tasks(
    task_session: Session, make: TaskFactory
) -> None:
    template_id = _template(task_session)
    series = _series(task_session, template_id)
    kept = _series(task_session, template_id, "SYNTH101 Thursday lecture", last=_day(3))
    unrelated = make.task(tags=["kept"])
    catch_up(task_session, _day(10))
    done, blocked, deleted = _tasks(task_session)[1:4]
    service.complete_task(task_session, done.id, clock=FixedClock(_day(10)))
    service.update_task(
        task_session, blocked.id, clock=FixedClock(_day(10)), tags=["gone"]
    )
    service.block_task(task_session, blocked.id, "unavailable", tag="gone")
    service.delete_task(task_session, deleted.id)

    counts = checklists.delete_series(task_session, series.id)
    task_session.commit()

    assert counts == checklists.Deleted(occurrences=2, tasks=5)
    assert _dates(task_session, series) == []
    assert _dates(task_session, kept) == [_day(3)]
    assert len(_tasks(task_session)) == 4
    assert unrelated.id in [task.id for task in _tasks(task_session)]
    assert _count(task_session, ChecklistOccurrenceTask) == 3
    assert task_session.exec(select(Tag.name)).all() == ["kept"]


# Generation


def test_generation_copies_the_template_for_each_date(task_session: Session) -> None:
    series = _series(task_session, _template(task_session))

    catch_up(task_session, _day(10))
    task_session.commit()

    assert _dates(task_session, series) == [_day(3), _day(10)]
    assert series.generated_through == _day(10)
    expected = [
        (0, "Before", "Read the notes", False),
        (1, "Before", "Skim ahead", True),
        (2, "After", "Do the exercises", False),
    ]
    assert _links(task_session, _day(3)) == expected
    assert _links(task_session, _day(10)) == expected
    assert {
        (t.place, t.status, t.due_date, t.position, t.list_id, t.parent_id)
        for t in _tasks(task_session)
    } == {("checklist", "open", None, None, None, None)}


@pytest.mark.parametrize(
    ("today", "last", "expected"),
    [
        (_day(2), _day(31), []),
        (_day(3), _day(31), [3]),
        (_day(9), _day(31), [3]),
        (_day(31), _day(17), [3, 10, 17]),
        (_day(31), _day(16), [3, 10]),
        (date(2032, 1, 1), _day(31), [3, 10, 17, 24, 31]),
    ],
)
def test_generation_stops_at_today_and_the_last_date(
    task_session: Session, today: date, last: date, expected: list[int]
) -> None:
    series = _series(task_session, _template(task_session), last=last)

    catch_up(task_session, today)

    assert _dates(task_session, series) == [_day(number) for number in expected]
    assert series.generated_through == (min(today, last) if expected else None)


def test_generation_is_the_same_however_often_it_runs(
    task_session: Session, engine: Engine
) -> None:
    template_id = _template(task_session)
    _series(task_session, template_id)
    _series(task_session, template_id, "SYNTH101 daily", last=_day(8), rule=DAILY)
    task_session.commit()

    catch_up(task_session, _day(20))
    once = _rows(task_session)
    task_session.rollback()
    for number in range(1, 21):
        catch_up(task_session, _day(number))

    assert _rows(task_session) == once
    assert len(once[0]) == 27


def test_a_second_or_earlier_run_writes_nothing(
    task_session: Session, engine: Engine
) -> None:
    series = _series(task_session, _template(task_session))
    catch_up(task_session, _day(12))
    task_session.commit()
    before = _rows(task_session)
    service.delete_task(task_session, _tasks(task_session)[0].id)
    after_delete = _rows(task_session)

    for today in (_day(12), _day(5), _day(1)):
        catch_up(task_session, today)

    assert _rows(task_session) == after_delete != before
    assert series.generated_through == _day(12)
    catch_up(task_session, _day(17))
    assert _dates(task_session, series) == [_day(3), _day(10), _day(17)]


def test_a_later_last_date_generates_only_the_new_dates(
    task_session: Session,
) -> None:
    series = _series(task_session, _template(task_session), last=_day(10))
    catch_up(task_session, _day(24))

    checklists.update_series(task_session, series.id, last_date=_day(17))
    catch_up(task_session, _day(24))

    assert _dates(task_session, series) == [_day(3), _day(10), _day(17)]
    assert series.generated_through == _day(17)


def test_an_earlier_last_date_keeps_what_was_generated(
    task_session: Session,
) -> None:
    series = _series(task_session, _template(task_session))
    catch_up(task_session, _day(17))

    checklists.update_series(task_session, series.id, last_date=_day(3))
    catch_up(task_session, _day(24))

    assert _dates(task_session, series) == [_day(3), _day(10), _day(17)]
    assert series.generated_through == _day(17)
    checklists.update_series(task_session, series.id, last_date=_day(31))
    catch_up(task_session, _day(24))
    assert _dates(task_session, series) == [_day(n) for n in (3, 10, 17, 24)]


def test_editing_a_template_changes_only_later_occurrences(
    task_session: Session,
) -> None:
    template_id = _template(task_session)
    _series(task_session, template_id)
    catch_up(task_session, _day(3))
    old = _links(task_session, _day(3))

    checklists.replace_template(
        task_session, template_id, "Synthetic", [Section("New", [Item("New item")])]
    )
    catch_up(task_session, _day(10))

    assert _links(task_session, _day(3)) == old
    assert _links(task_session, _day(10)) == [(0, "New", "New item", False)]


def test_a_monthly_series_is_counted_from_its_first_date(
    task_session: Session,
) -> None:
    series = _series(
        task_session,
        _template(task_session),
        first=date(2031, 1, 31),
        last=date(2031, 4, 30),
        rule=Repeat("month", 1),
    )

    catch_up(task_session, date(2031, 2, 28))
    catch_up(task_session, date(2031, 5, 1))

    assert _dates(task_session, series) == [
        date(2031, 1, 31),
        date(2031, 2, 28),
        date(2031, 3, 31),
        date(2031, 4, 30),
    ]


def test_nothing_here_commits(task_session: Session, engine: Engine) -> None:
    template_id = _template(task_session)
    series = _series(task_session, template_id)
    task_session.commit()

    def state() -> tuple:
        with Session(engine) as other:
            return (
                _rows(other),
                checklists.get_template(other, template_id),
                other.get(ChecklistSeries, series.id).label,
                _count(other, ChecklistTemplate),
                _count(other, ChecklistSeries),
            )

    before = state()
    for call in (
        lambda: catch_up(task_session, _day(10)),
        lambda: checklists.create_template(task_session, "New", TREE),
        lambda: checklists.replace_template(task_session, template_id, "New", ()),
        lambda: checklists.update_series(task_session, series.id, label="New"),
        lambda: _series(task_session, template_id, "New"),
        lambda: checklists.delete_series(task_session, series.id),
    ):
        call()
        assert state() == before
        task_session.rollback()


# Generated tasks


def _generated(session: Session) -> Task:
    _series(session, _template(session), last=_day(3))
    catch_up(session, _day(3))
    return _tasks(session)[1]


def test_a_generated_task_can_be_worked_on(task_session: Session) -> None:
    task = _generated(task_session)
    clock = FixedClock(FIXED_TODAY)

    service.update_task(
        task_session, task.id, clock=clock, title="Edited", due_date=FIXED_TODAY
    )
    service.block_task(task_session, task.id, "purchase")
    service.unblock_task(task_session, task.id)
    service.complete_task(task_session, task.id, clock=clock)
    assert (task.title, task.status, task.place) == ("Edited", "done", "checklist")
    service.reopen_task(task_session, task.id)

    assert task.status == "open"


def test_a_generated_task_stays_where_it_is(
    task_session: Session, make: TaskFactory
) -> None:
    task = _generated(task_session)
    other, target = make.task(), make.list()
    clock = FixedClock(FIXED_TODAY)
    task_session.commit()
    before = [row.model_dump() for row in _tasks(task_session)]

    def move(task_id: int, **to: object) -> Callable[[], object]:
        return lambda: service.move_task(task_session, task_id, **to)

    for call in (
        move(task.id, place="inbox"),
        move(task.id, place="list", list_id=target.id),
        move(task.id, place="subtask", parent_id=other.id),
        move(other.id, place="subtask", parent_id=task.id),
        lambda: service.create_subtask(task_session, task.id, "Synthetic"),
        lambda: service.update_task(
            task_session, task.id, clock=clock, recurrence=DAILY
        ),
    ):
        assert _refused(call) == (409, "checklist_task_fixed")

    assert [row.model_dump() for row in _tasks(task_session)] == before


def test_deleting_a_generated_task_closes_the_gap(task_session: Session) -> None:
    task = _generated(task_session)

    assert service.delete_task(task_session, task.id) == 0
    task_session.commit()

    assert _links(task_session, _day(3)) == [
        (0, "Before", "Read the notes", False),
        (1, "After", "Do the exercises", False),
    ]
