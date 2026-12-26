"""Tests for the checklist tables (synthetic data only).

The tests that span all of ML-05's tables are in ``test_db_tasks.py``.
"""

from datetime import date
from typing import Any

import pytest
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from miles.config import Settings
from miles.db.checklists import (
    ChecklistItem,
    ChecklistOccurrence,
    ChecklistOccurrenceTask,
    ChecklistSection,
    ChecklistSeries,
    ChecklistTemplate,
)
from miles.db.migrate import migrate_to_head
from miles.db.tasks import RecurUnit, Task

# Column name -> nullable, as in the plan's "Design notes".
COMMON = {"id": False, "created_at": False, "updated_at": False}
COLUMNS = {
    "checklist_template": {**COMMON, "name": False},
    "checklist_section": {
        **COMMON,
        "template_id": False,
        "title": False,
        "position": False,
    },
    "checklist_item": {
        **COMMON,
        "section_id": False,
        "title": False,
        "optional": False,
        "position": False,
    },
    "checklist_series": {
        **COMMON,
        "template_id": False,
        "label": False,
        "first_date": False,
        "last_date": False,
        "recur_unit": False,
        "recur_interval": False,
        "generated_through": True,
    },
    "checklist_occurrence": {
        **COMMON,
        "series_id": False,
        "occurrence_date": False,
        "cancelled": False,
    },
    "checklist_occurrence_task": {
        **COMMON,
        "occurrence_id": False,
        "task_id": False,
        "section_title": False,
        "optional": False,
        "position": False,
    },
}

# Constraint name -> columns.
UNIQUE: dict[str, dict[str, list[str]]] = {
    "checklist_template": {"uq_checklist_template_name": ["name"]},
    "checklist_section": {},
    "checklist_item": {},
    "checklist_series": {
        "uq_checklist_series_template_id_label": ["template_id", "label"]
    },
    "checklist_occurrence": {
        "uq_checklist_occurrence_series_id_occurrence_date": [
            "series_id",
            "occurrence_date",
        ]
    },
    "checklist_occurrence_task": {"uq_checklist_occurrence_task_task_id": ["task_id"]},
}
# Constraint name -> (column, referred table, ON DELETE rule).
FOREIGN_KEYS: dict[str, dict[str, tuple[str, str, str]]] = {
    "checklist_template": {},
    "checklist_section": {
        "fk_checklist_section_template_id_checklist_template": (
            "template_id",
            "checklist_template",
            "CASCADE",
        )
    },
    "checklist_item": {
        "fk_checklist_item_section_id_checklist_section": (
            "section_id",
            "checklist_section",
            "CASCADE",
        )
    },
    "checklist_series": {
        "fk_checklist_series_template_id_checklist_template": (
            "template_id",
            "checklist_template",
            "RESTRICT",
        )
    },
    "checklist_occurrence": {
        "fk_checklist_occurrence_series_id_checklist_series": (
            "series_id",
            "checklist_series",
            "CASCADE",
        )
    },
    "checklist_occurrence_task": {
        "fk_checklist_occurrence_task_occurrence_id_checklist_occurrence": (
            "occurrence_id",
            "checklist_occurrence",
            "CASCADE",
        ),
        "fk_checklist_occurrence_task_task_id_task": ("task_id", "task", "CASCADE"),
    },
}
CHECKS = {"checklist_series": ["ck_checklist_series_recur_unit_valid"]}

DAY = date(2030, 3, 4)
NEXT_DAY = date(2030, 3, 5)
LAST_DAY = date(2030, 6, 3)


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The app engine on a database migrated to head."""
    migrate_to_head(settings)
    return engine


@pytest.fixture
def seeded(db: Engine) -> Engine:
    """A migrated database with one task and one row per checklist table (id 1)."""
    _add(
        db,
        ChecklistTemplate(name="Synthetic template"),
        ChecklistSection(template_id=1, title="Synthetic section", position=0),
        ChecklistItem(section_id=1, title="Synthetic item", position=0),
        _series(),
        ChecklistOccurrence(series_id=1, occurrence_date=DAY),
        _task(),
        _link(),
    )
    return db


def _add(engine: Engine, *rows: Any) -> list[int]:
    with Session(engine) as session:
        for row in rows:
            session.add(row)
            session.flush()
        session.commit()
        return [row.id for row in rows]


def _task() -> Task:
    return Task(title="Synthetic task", place="checklist")


def _series(**fields: object) -> ChecklistSeries:
    values: dict[str, object] = {
        "template_id": 1,
        "label": "Synthetic label",
        "first_date": DAY,
        "last_date": LAST_DAY,
        "recur_unit": "day",
        "recur_interval": 7,
    }
    return ChecklistSeries(**{**values, **fields})


def _link(task_id: int = 1, occurrence_id: int = 1) -> ChecklistOccurrenceTask:
    return ChecklistOccurrenceTask(
        occurrence_id=occurrence_id,
        task_id=task_id,
        section_title="Synthetic section",
        optional=True,
        position=0,
    )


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


INDEXES: dict[str, dict[str, list[str]]] = {
    "checklist_occurrence_task": {
        "ix_checklist_occurrence_task_occurrence_id": ["occurrence_id"]
    },
}


def test_constraints_and_indexes(db: Engine) -> None:
    inspector = inspect(db)
    for table in COLUMNS:
        uniques = inspector.get_unique_constraints(table)
        assert {c["name"]: c["column_names"] for c in uniques} == UNIQUE[table], table
        indexes = inspector.get_indexes(table)
        assert {i["name"]: i["column_names"] for i in indexes} == INDEXES.get(
            table, {}
        ), table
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
        assert checks == CHECKS.get(table, []), table


@pytest.mark.parametrize("unit", list(RecurUnit))
def test_series_accepts_each_recur_unit(seeded: Engine, unit: RecurUnit) -> None:
    assert _add(seeded, _series(label="Other", recur_unit=unit))


@pytest.mark.parametrize("unit", ["week", "DAY"])
def test_series_refuses_other_recur_units(seeded: Engine, unit: str) -> None:
    with pytest.raises(IntegrityError, match="ck_checklist_series_recur_unit_valid"):
        _add(seeded, _series(label="Other", recur_unit=unit))


def test_unique_template_name(seeded: Engine) -> None:
    with pytest.raises(IntegrityError, match=r"UNIQUE.*checklist_template\.name"):
        _add(seeded, ChecklistTemplate(name="Synthetic template"))


def test_unique_label_per_template(seeded: Engine) -> None:
    (other,) = _add(seeded, ChecklistTemplate(name="Other template"))
    _add(seeded, _series(template_id=other))
    with pytest.raises(IntegrityError, match=r"UNIQUE.*checklist_series\.template_id"):
        _add(seeded, _series())


def test_unique_date_per_series(seeded: Engine) -> None:
    (other,) = _add(seeded, _series(label="Other"))
    _add(seeded, ChecklistOccurrence(series_id=other, occurrence_date=DAY))
    with pytest.raises(
        IntegrityError, match=r"UNIQUE.*checklist_occurrence\.series_id"
    ):
        _add(seeded, ChecklistOccurrence(series_id=1, occurrence_date=DAY))


def test_a_task_belongs_to_one_occurrence(seeded: Engine) -> None:
    (other,) = _add(seeded, ChecklistOccurrence(series_id=1, occurrence_date=NEXT_DAY))
    with pytest.raises(
        IntegrityError, match=r"UNIQUE.*checklist_occurrence_task\.task_id"
    ):
        _add(seeded, _link(occurrence_id=other))


def test_a_template_with_a_series_cannot_be_deleted(seeded: Engine) -> None:
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        _delete(seeded, "checklist_template", 1)
    for table in ("checklist_template", "checklist_section", "checklist_item"):
        assert _count(seeded, table) == 1, table


def test_deleting_a_template_removes_its_sections_and_items(seeded: Engine) -> None:
    _delete(seeded, "checklist_series", 1)
    _delete(seeded, "checklist_template", 1)
    assert _count(seeded, "checklist_section") == 0
    assert _count(seeded, "checklist_item") == 0


def test_deleting_a_series_removes_its_occurrences_but_not_tasks(
    seeded: Engine,
) -> None:
    _delete(seeded, "checklist_series", 1)
    assert _count(seeded, "checklist_occurrence") == 0
    assert _count(seeded, "checklist_occurrence_task") == 0
    # The service deletes the tasks; the database only removes the links.
    assert _count(seeded, "task") == 1


def test_deleting_a_task_removes_its_link(seeded: Engine) -> None:
    _delete(seeded, "task", 1)
    assert _count(seeded, "checklist_occurrence_task") == 0
    assert _count(seeded, "checklist_occurrence") == 1


@pytest.mark.parametrize(
    ("make", "fields"),
    [
        (ChecklistSection, {"template_id": 99, "title": "Synthetic", "position": 0}),
        (ChecklistItem, {"section_id": 99, "title": "Synthetic", "position": 0}),
        (_series, {"template_id": 99}),
        (ChecklistOccurrence, {"series_id": 99, "occurrence_date": DAY}),
        (_link, {"task_id": 99}),
    ],
)
def test_missing_parents_are_refused(
    seeded: Engine, make: Any, fields: dict[str, object]
) -> None:
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        _add(seeded, make(**fields))


def test_a_link_to_a_missing_occurrence_is_refused(seeded: Engine) -> None:
    (task_id,) = _add(seeded, _task())
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        _add(seeded, _link(task_id, occurrence_id=99))


def test_round_trip(seeded: Engine) -> None:
    (item_id, series_id) = _add(
        seeded,
        ChecklistItem(section_id=1, title="Optional item", optional=True, position=1),
        _series(label="Generated", generated_through=NEXT_DAY),
    )
    (occurrence_id,) = _add(
        seeded,
        ChecklistOccurrence(
            series_id=series_id, occurrence_date=NEXT_DAY, cancelled=True
        ),
    )

    with Session(seeded) as session:
        assert session.get_one(ChecklistTemplate, 1).name == "Synthetic template"
        section = session.get_one(ChecklistSection, 1)
        assert (section.template_id, section.position) == (1, 0)
        assert section.title == "Synthetic section"

        assert session.get_one(ChecklistItem, 1).optional is False
        item = session.get_one(ChecklistItem, item_id)
        assert (item.section_id, item.title, item.position) == (1, "Optional item", 1)
        assert item.optional is True

        assert session.get_one(ChecklistSeries, 1).generated_through is None
        series = session.get_one(ChecklistSeries, series_id)
        assert (series.template_id, series.label) == (1, "Generated")
        assert (series.first_date, series.last_date) == (DAY, LAST_DAY)
        assert (series.recur_unit, series.recur_interval) == ("day", 7)
        assert series.generated_through == NEXT_DAY

        assert session.get_one(ChecklistOccurrence, 1).cancelled is False
        occurrence = session.get_one(ChecklistOccurrence, occurrence_id)
        assert occurrence.series_id == series_id
        assert occurrence.occurrence_date == NEXT_DAY
        assert occurrence.cancelled is True

        link = session.get_one(ChecklistOccurrenceTask, 1)
        assert (link.occurrence_id, link.task_id, link.position) == (1, 1, 0)
        assert link.section_title == "Synthetic section"
        assert link.optional is True
