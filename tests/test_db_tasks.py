"""Tests for the task tables and their revision (synthetic data only).

Every test migrates with ``migrate_to_head``; none uses ``create_all``. The
tests that span all eleven of ML-05's tables are here too; the rest of the
checklist tables' tests are in ``test_db_checklists.py``.
"""

import re
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from conftest import head_revision
from miles.config import Settings
from miles.db.checklists import ChecklistTemplate
from miles.db.migrate import alembic_config, current_revision, migrate_to_head
from miles.db.tasks import (
    BlockedReason,
    DeadlineType,
    OccurrenceOutcome,
    OverduePolicy,
    RecurUnit,
    Tag,
    Task,
    TaskList,
    TaskOccurrence,
    TaskPlace,
    TaskStatus,
    TaskTag,
)

AUTOINCREMENT_TABLES = {
    "task_list",
    "task",
    "tag",
    "task_occurrence",
    "checklist_template",
    "checklist_section",
    "checklist_item",
    "checklist_series",
    "checklist_occurrence",
}
LINK_TABLES = {"task_tag", "checklist_occurrence_task"}
ALL_TABLES = AUTOINCREMENT_TABLES | LINK_TABLES

# Column name -> nullable, as in the plan's "Design notes".
COMMON = {"id": False, "created_at": False, "updated_at": False}
COLUMNS = {
    "task_list": {**COMMON, "name": False, "position": False},
    "task": {
        **COMMON,
        "title": False,
        "notes": False,
        "status": False,
        "completed_at": True,
        "place": False,
        "list_id": True,
        "parent_id": True,
        "position": True,
        "due_date": True,
        "deadline_type": True,
        "rough_minutes": True,
        "blocked_reason": True,
        "blocked_tag_id": True,
        "recur_unit": True,
        "recur_interval": True,
        "recur_anchor": True,
        "overdue_policy": True,
        "overdue_gear_max": True,
    },
    "tag": {**COMMON, "name": False},
    "task_tag": {**COMMON, "task_id": False, "tag_id": False},
    "task_occurrence": {
        **COMMON,
        "task_id": False,
        "due_date": False,
        "outcome": False,
        "closed_on": False,
    },
}

# Constraint name -> columns.
UNIQUE: dict[str, dict[str, list[str]]] = {
    "task_list": {"uq_task_list_name": ["name"]},
    "task": {},
    "tag": {"uq_tag_name": ["name"]},
    "task_tag": {"uq_task_tag_task_id_tag_id": ["task_id", "tag_id"]},
    "task_occurrence": {"uq_task_occurrence_task_id_due_date": ["task_id", "due_date"]},
}
INDEXES: dict[str, dict[str, list[str]]] = {
    "task_list": {},
    "task": {
        "ix_task_place_list_id_position": ["place", "list_id", "position"],
        "ix_task_parent_id_position": ["parent_id", "position"],
        "ix_task_due_date": ["due_date"],
    },
    "tag": {},
    "task_tag": {},
    "task_occurrence": {},
}
# Constraint name -> (column, referred table, ON DELETE rule).
FOREIGN_KEYS: dict[str, dict[str, tuple[str, str, str]]] = {
    "task_list": {},
    "task": {
        "fk_task_list_id_task_list": ("list_id", "task_list", "RESTRICT"),
        "fk_task_parent_id_task": ("parent_id", "task", "CASCADE"),
        "fk_task_blocked_tag_id_tag": ("blocked_tag_id", "tag", "RESTRICT"),
    },
    "tag": {},
    "task_tag": {
        "fk_task_tag_task_id_task": ("task_id", "task", "CASCADE"),
        "fk_task_tag_tag_id_tag": ("tag_id", "tag", "CASCADE"),
    },
    "task_occurrence": {
        "fk_task_occurrence_task_id_task": ("task_id", "task", "CASCADE"),
    },
}
CHECKS: dict[str, set[str]] = {
    "task_list": set(),
    "task": {
        "ck_task_status_valid",
        "ck_task_place_valid",
        "ck_task_deadline_type_valid",
        "ck_task_blocked_reason_valid",
        "ck_task_recur_unit_valid",
        "ck_task_overdue_policy_valid",
        "ck_task_completed_at_matches_status",
        "ck_task_place_list_matches_list_id",
        "ck_task_place_subtask_matches_parent_id",
        "ck_task_parent_not_self",
        "ck_task_place_matches_position",
        "ck_task_deadline_type_matches_due_date",
        "ck_task_blocked_tag_matches_reason",
        "ck_task_place_recurring_matches_recur_unit",
        "ck_task_recur_fields_together",
        "ck_task_place_recurring_matches_overdue_policy",
        "ck_task_overdue_gear_max_matches_policy",
        "ck_task_recurring_has_due_date",
    },
    "tag": set(),
    "task_tag": set(),
    "task_occurrence": {"ck_task_occurrence_outcome_valid"},
}

# Every check that lists a column's allowed values, and the enum it must match.
VALUE_CHECKS: dict[tuple[str, str], type[StrEnum]] = {
    ("task", "ck_task_status_valid"): TaskStatus,
    ("task", "ck_task_place_valid"): TaskPlace,
    ("task", "ck_task_deadline_type_valid"): DeadlineType,
    ("task", "ck_task_blocked_reason_valid"): BlockedReason,
    ("task", "ck_task_recur_unit_valid"): RecurUnit,
    ("task", "ck_task_overdue_policy_valid"): OverduePolicy,
    ("task_occurrence", "ck_task_occurrence_outcome_valid"): OccurrenceOutcome,
    ("checklist_series", "ck_checklist_series_recur_unit_valid"): RecurUnit,
}

DAY = date(2030, 3, 4)
NEXT_DAY = date(2030, 3, 5)
WHEN = datetime(2030, 3, 4, 5, 6, 7, tzinfo=UTC)

# The ids of the rows that the `seeded` fixture adds.
LIST_ID = TAG_ID = TASK_ID = 1


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The app engine on a database migrated to head."""
    migrate_to_head(settings)
    return engine


@pytest.fixture
def seeded(db: Engine) -> Engine:
    """A migrated database with one list, one tag and one inbox task."""
    _add(db, TaskList(name="Synthetic list", position=0), Tag(name="synthetic"))
    _add(db, _task())
    return db


def _add(engine: Engine, *rows: Any) -> list[int]:
    with Session(engine) as session:
        for row in rows:
            session.add(row)
            session.flush()
        session.commit()
        return [row.id for row in rows]


def _task(**fields: object) -> Task:
    values: dict[str, object] = {
        "title": "Synthetic task",
        "place": "inbox",
        "position": 0,
    }
    return Task(**{**values, **fields})


def _recurring(**fields: object) -> Task:
    values: dict[str, object] = {
        "place": "recurring",
        "position": None,
        "due_date": DAY,
        "deadline_type": "soft",
        "recur_unit": "day",
        "recur_interval": 7,
        "recur_anchor": DAY,
        "overdue_policy": "must_do",
    }
    return _task(**{**values, **fields})


def _occurrence(task_id: int = TASK_ID, **fields: object) -> TaskOccurrence:
    values: dict[str, object] = {
        "task_id": task_id,
        "due_date": DAY,
        "outcome": "done",
        "closed_on": DAY,
    }
    return TaskOccurrence(**{**values, **fields})


def _count(engine: Engine, table: str) -> int:
    with engine.connect() as connection:
        return connection.scalar(text(f"SELECT count(*) FROM {table}")) or 0


def _delete(engine: Engine, table: str, row_id: int) -> None:
    with engine.begin() as connection:
        connection.execute(text(f"DELETE FROM {table} WHERE id = :id"), {"id": row_id})


def test_columns_and_nullability(db: Engine) -> None:
    inspector = inspect(db)
    for table, expected in COLUMNS.items():
        columns = {c["name"]: c["nullable"] for c in inspector.get_columns(table)}
        assert columns == expected, table


def test_constraints_and_indexes(db: Engine) -> None:
    inspector = inspect(db)
    for table in COLUMNS:
        uniques = inspector.get_unique_constraints(table)
        assert {c["name"]: c["column_names"] for c in uniques} == UNIQUE[table], table
        indexes = inspector.get_indexes(table)
        assert {i["name"]: i["column_names"] for i in indexes} == INDEXES[table], table
        assert all(not index["unique"] for index in indexes), table
        foreign_keys = {
            key["name"]: (
                *key["constrained_columns"],
                key["referred_table"],
                key["options"].get("ondelete"),
            )
            for key in inspector.get_foreign_keys(table)
        }
        assert foreign_keys == FOREIGN_KEYS[table], table
        checks = [c["name"] for c in inspector.get_check_constraints(table)]
        assert sorted(checks) == sorted(CHECKS[table]), table


def test_only_the_link_tables_lack_autoincrement(db: Engine) -> None:
    with db.connect() as connection:
        rows = connection.execute(
            text("SELECT name, sql FROM sqlite_master WHERE type = 'table'")
        )
        stored = {name: sql for name, sql in rows if name in ALL_TABLES}
    assert set(stored) == ALL_TABLES
    with_it = {name for name, sql in stored.items() if "AUTOINCREMENT" in sql}
    assert with_it == AUTOINCREMENT_TABLES


@pytest.mark.parametrize(
    ("table", "make"),
    [
        ("task_list", lambda name: TaskList(name=name, position=0)),
        ("task", lambda name: _task(title=name)),
        ("tag", lambda name: Tag(name=name)),
        ("checklist_template", lambda name: ChecklistTemplate(name=name)),
    ],
)
def test_ids_are_not_reused(db: Engine, table: str, make: Any) -> None:
    _, highest = _add(db, make("a"), make("b"))
    _delete(db, table, highest)
    (new,) = _add(db, make("c"))
    assert new > highest


def test_enum_lists_match_the_database(db: Engine) -> None:
    inspector = inspect(db)
    found = {
        (table, check["name"]): check["sqltext"]
        for table in ALL_TABLES
        for check in inspector.get_check_constraints(table)
        if str(check["name"]).endswith("_valid")
    }
    assert set(found) == set(VALUE_CHECKS)
    for key, enum in VALUE_CHECKS.items():
        match = re.search(r"IN \((.*?)\)", found[key])
        assert match is not None, key
        assert set(re.findall(r"'([^']*)'", match[1])) == {c.value for c in enum}, key


@pytest.mark.parametrize(
    ("make", "fields"),
    [
        (_task, {}),
        (_task, {"place": TaskPlace.INBOX, "status": TaskStatus.OPEN}),
        (_task, {"status": "done", "completed_at": WHEN}),
        (_task, {"place": "list", "list_id": LIST_ID}),
        (_task, {"place": "subtask", "parent_id": TASK_ID}),
        (_task, {"place": "checklist", "position": None}),
        *((_task, {"due_date": DAY, "deadline_type": kind}) for kind in DeadlineType),
        (_task, {"blocked_reason": "unavailable", "blocked_tag_id": TAG_ID}),
        (_task, {"blocked_reason": "purchase"}),
        (_task, {"blocked_reason": "waiting"}),
        *((_recurring, {"recur_unit": unit}) for unit in RecurUnit),
        (_recurring, {"overdue_policy": "skip_to_next"}),
        (_recurring, {"overdue_policy": "low_gears", "overdue_gear_max": 0}),
        *((_occurrence, {"outcome": outcome}) for outcome in OccurrenceOutcome),
    ],
)
def test_valid_rows_are_accepted(
    seeded: Engine, make: Any, fields: dict[str, object]
) -> None:
    assert _add(seeded, make(**fields))


RECUR = {"recur_unit": "day", "recur_interval": 1, "recur_anchor": DAY}
NO_RECUR = dict.fromkeys(RECUR)
IN_LIST = {"place": "list", "list_id": LIST_ID}
IN_TASK = {"place": "subtask", "parent_id": TASK_ID}


@pytest.mark.parametrize(
    ("check", "make", "fields"),
    [
        # Unknown values, and the member's name instead of its value.
        ("status_valid", _task, {"status": "other"}),
        ("status_valid", _task, {"status": "OPEN"}),
        ("place_valid", _task, {"place": "other", "position": None}),
        ("place_valid", _task, {"place": "INBOX", "position": None}),
        ("deadline_type_valid", _task, {"due_date": DAY, "deadline_type": "other"}),
        ("deadline_type_valid", _task, {"due_date": DAY, "deadline_type": "HARD"}),
        ("blocked_reason_valid", _task, {"blocked_reason": "other"}),
        ("blocked_reason_valid", _task, {"blocked_reason": "WAITING"}),
        ("recur_unit_valid", _recurring, {"recur_unit": "week"}),
        ("recur_unit_valid", _recurring, {"recur_unit": "DAY"}),
        ("overdue_policy_valid", _recurring, {"overdue_policy": "other"}),
        ("overdue_policy_valid", _recurring, {"overdue_policy": "MUST_DO"}),
        # "Set exactly when", in both directions.
        ("completed_at_matches_status", _task, {"status": "done"}),
        ("completed_at_matches_status", _task, {"completed_at": WHEN}),
        ("place_list_matches_list_id", _task, {"place": "list"}),
        ("place_list_matches_list_id", _task, {"list_id": LIST_ID}),
        ("place_list_matches_list_id", _recurring, {"list_id": LIST_ID}),
        ("place_subtask_matches_parent_id", _task, {"place": "subtask"}),
        ("place_subtask_matches_parent_id", _task, {"parent_id": TASK_ID}),
        ("place_matches_position", _task, {"position": None}),
        ("place_matches_position", _task, {**IN_LIST, "position": None}),
        ("place_matches_position", _task, {**IN_TASK, "position": None}),
        ("place_matches_position", _task, {"place": "checklist"}),
        ("place_matches_position", _recurring, {"position": 0}),
        ("deadline_type_matches_due_date", _task, {"due_date": DAY}),
        ("deadline_type_matches_due_date", _task, {"deadline_type": "hard"}),
        ("blocked_tag_matches_reason", _task, {"blocked_reason": "unavailable"}),
        ("blocked_tag_matches_reason", _task, {"blocked_tag_id": TAG_ID}),
        (
            "blocked_tag_matches_reason",
            _task,
            {"blocked_reason": "waiting", "blocked_tag_id": TAG_ID},
        ),
        ("place_recurring_matches_recur_unit", _recurring, NO_RECUR),
        ("place_recurring_matches_recur_unit", _task, RECUR),
        ("recur_fields_together", _recurring, {"recur_interval": None}),
        ("recur_fields_together", _recurring, {"recur_anchor": None}),
        ("recur_fields_together", _task, {"recur_interval": 1}),
        ("recur_fields_together", _task, {"recur_anchor": DAY}),
        (
            "place_recurring_matches_overdue_policy",
            _recurring,
            {"overdue_policy": None},
        ),
        (
            "place_recurring_matches_overdue_policy",
            _task,
            {"overdue_policy": "must_do"},
        ),
        (
            "overdue_gear_max_matches_policy",
            _recurring,
            {"overdue_policy": "low_gears"},
        ),
        ("overdue_gear_max_matches_policy", _recurring, {"overdue_gear_max": 5}),
        ("overdue_gear_max_matches_policy", _task, {"overdue_gear_max": 5}),
        # The other two rules.
        ("parent_not_self", _task, {"id": 7, "place": "subtask", "parent_id": 7}),
        (
            "recurring_has_due_date",
            _recurring,
            {"due_date": None, "deadline_type": None},
        ),
    ],
)
def test_task_checks_refuse_bad_rows(
    seeded: Engine, check: str, make: Any, fields: dict[str, object]
) -> None:
    # Each row breaks one rule only, so the message names the check under test.
    with pytest.raises(IntegrityError, match=rf"ck_task_{check}\b"):
        _add(seeded, make(**fields))


@pytest.mark.parametrize("outcome", ["other", "DONE"])
def test_occurrence_outcome_refuses_other_values(seeded: Engine, outcome: str) -> None:
    with pytest.raises(IntegrityError, match="ck_task_occurrence_outcome_valid"):
        _add(seeded, _occurrence(outcome=outcome))


def test_unique_names(seeded: Engine) -> None:
    with pytest.raises(IntegrityError, match=r"UNIQUE.*task_list\.name"):
        _add(seeded, TaskList(name="Synthetic list", position=1))
    with pytest.raises(IntegrityError, match=r"UNIQUE.*tag\.name"):
        _add(seeded, Tag(name="synthetic"))


def test_unique_tag_per_task(seeded: Engine) -> None:
    (other_task,) = _add(seeded, _task())
    _add(seeded, TaskTag(task_id=TASK_ID, tag_id=TAG_ID))
    _add(seeded, TaskTag(task_id=other_task, tag_id=TAG_ID))
    with pytest.raises(IntegrityError, match=r"UNIQUE.*task_tag\.task_id"):
        _add(seeded, TaskTag(task_id=TASK_ID, tag_id=TAG_ID))


def test_unique_due_date_per_task(seeded: Engine) -> None:
    (other_task,) = _add(seeded, _task())
    _add(seeded, _occurrence(), _occurrence(due_date=NEXT_DAY))
    _add(seeded, _occurrence(other_task))
    with pytest.raises(IntegrityError, match=r"UNIQUE.*task_occurrence\.task_id"):
        _add(seeded, _occurrence(outcome="missed"))


def test_a_list_with_a_task_cannot_be_deleted(seeded: Engine) -> None:
    _add(seeded, _task(**IN_LIST))
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        _delete(seeded, "task_list", LIST_ID)
    assert _count(seeded, "task_list") == 1


def test_a_tag_that_blocks_a_task_cannot_be_deleted(seeded: Engine) -> None:
    _add(seeded, _task(blocked_reason="unavailable", blocked_tag_id=TAG_ID))
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        _delete(seeded, "tag", TAG_ID)
    assert _count(seeded, "tag") == 1


def test_deleting_a_task_removes_what_hangs_off_it(seeded: Engine) -> None:
    (subtask,) = _add(seeded, _task(**IN_TASK))
    (kept,) = _add(seeded, _task())
    for task_id in (TASK_ID, subtask, kept):
        _add(seeded, TaskTag(task_id=task_id, tag_id=TAG_ID), _occurrence(task_id))
    _delete(seeded, "task", TASK_ID)
    with seeded.connect() as connection:
        assert connection.scalars(text("SELECT id FROM task")).all() == [kept]
        for table in ("task_tag", "task_occurrence"):
            ids = connection.scalars(text(f"SELECT task_id FROM {table}")).all()
            assert ids == [kept], table
    assert _count(seeded, "tag") == 1


def test_deleting_a_tag_removes_it_from_tasks(seeded: Engine) -> None:
    _add(seeded, TaskTag(task_id=TASK_ID, tag_id=TAG_ID))
    _delete(seeded, "tag", TAG_ID)
    assert _count(seeded, "task_tag") == 0
    assert _count(seeded, "task") == 1


@pytest.mark.parametrize(
    ("make", "fields"),
    [
        (_task, {"place": "list", "list_id": 99}),
        (_task, {"place": "subtask", "parent_id": 99}),
        (_task, {"blocked_reason": "unavailable", "blocked_tag_id": 99}),
        (TaskTag, {"task_id": 99, "tag_id": TAG_ID}),
        (TaskTag, {"task_id": TASK_ID, "tag_id": 99}),
        (_occurrence, {"task_id": 99}),
    ],
)
def test_missing_parents_are_refused(
    seeded: Engine, make: Any, fields: dict[str, object]
) -> None:
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        _add(seeded, make(**fields))


def test_round_trip(seeded: Engine) -> None:
    values: dict[str, object] = {
        "title": "Synthetic recurring task",
        "notes": "Synthetic notes",
        "status": "done",
        "completed_at": WHEN,
        "place": "recurring",
        "position": None,
        "due_date": DAY,
        "deadline_type": "hard",
        "rough_minutes": 25,
        "blocked_reason": "unavailable",
        "blocked_tag_id": TAG_ID,
        "recur_unit": "month",
        "recur_interval": 2,
        "recur_anchor": NEXT_DAY,
        "overdue_policy": "low_gears",
        "overdue_gear_max": 10,
    }
    (task_id,) = _add(seeded, Task(**values))
    (link_id,) = _add(seeded, TaskTag(task_id=task_id, tag_id=TAG_ID))
    (closed_id,) = _add(seeded, _occurrence(task_id, closed_on=NEXT_DAY))

    with Session(seeded) as session:
        task = session.get_one(Task, task_id)
        assert {name: getattr(task, name) for name in values} == values
        assert task.completed_at is not None
        assert task.completed_at.tzinfo is UTC
        assert (task.list_id, task.parent_id) == (None, None)

        default = session.get_one(Task, TASK_ID)
        assert (default.notes, default.status) == ("", "open")

        task_list = session.get_one(TaskList, LIST_ID)
        assert (task_list.name, task_list.position) == ("Synthetic list", 0)
        assert session.get_one(Tag, TAG_ID).name == "synthetic"
        link = session.get_one(TaskTag, link_id)
        assert (link.task_id, link.tag_id) == (task_id, TAG_ID)
        closed = session.get_one(TaskOccurrence, closed_id)
        assert (closed.task_id, closed.outcome) == (task_id, "done")
        assert (closed.due_date, closed.closed_on) == (DAY, NEXT_DAY)


def _task_indexes(engine: Engine) -> set[str]:
    with engine.connect() as connection:
        names = connection.scalars(
            text("SELECT name FROM sqlite_master WHERE name LIKE 'ix_task_%'")
        )
        return set(names)


def test_revision_downgrades_and_upgrades(settings: Settings, db: Engine) -> None:
    config = alembic_config(settings)
    (revision,) = [
        script
        for script in ScriptDirectory.from_config(config).walk_revisions()
        if "task and checklist tables" in script.doc
    ]
    assert isinstance(revision.down_revision, str)
    assert _task_indexes(db) == set(INDEXES["task"])

    command.downgrade(config, revision.down_revision)
    remaining = set(inspect(db).get_table_names())
    assert not ALL_TABLES & remaining
    assert _task_indexes(db) == set()
    earlier = {"system", "system_primitive", "ledger_entry", "active_system", "ai_call"}
    assert earlier <= remaining

    command.upgrade(config, "head")
    assert set(inspect(db).get_table_names()) >= ALL_TABLES
    assert _task_indexes(db) == set(INDEXES["task"])
    assert current_revision(db) == head_revision(settings)
