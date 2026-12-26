"""Storage for ML-05's checklists: templates, their series and occurrences.

These are table models only. Nothing here validates: the tasks service
(``miles.tasks``, in later tasks) checks every value before it is written. The
conventions are those of :mod:`miles.db.tasks`.

- Every table except the link table ``checklist_occurrence_task`` uses
  ``AUTOINCREMENT``, so a deleted row's id is never given out again.
- Deleting an occurrence removes its link rows but not the tasks they point at.
  The service must delete those.
"""

from datetime import date

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlmodel import Field

from miles.db.base import MilesModel
from miles.db.tasks import RecurUnit, one_of


class ChecklistTemplate(MilesModel, table=True):
    """A reusable checklist, made of sections."""

    __tablename__ = "checklist_template"
    __table_args__ = {"sqlite_autoincrement": True}

    name: str = Field(unique=True)


class ChecklistSection(MilesModel, table=True):
    """A titled group of items in a template."""

    __tablename__ = "checklist_section"
    __table_args__ = {"sqlite_autoincrement": True}

    template_id: int = Field(foreign_key="checklist_template.id", ondelete="CASCADE")
    title: str
    position: int


class ChecklistItem(MilesModel, table=True):
    """One thing to do in a section."""

    __tablename__ = "checklist_item"
    __table_args__ = {"sqlite_autoincrement": True}

    section_id: int = Field(foreign_key="checklist_section.id", ondelete="CASCADE")
    title: str
    optional: bool = False
    position: int


class ChecklistSeries(MilesModel, table=True):
    """A template repeated between two dates."""

    __tablename__ = "checklist_series"
    __table_args__ = (
        CheckConstraint(one_of("recur_unit", RecurUnit), name="recur_unit_valid"),
        UniqueConstraint(
            "template_id", "label", name="uq_checklist_series_template_id_label"
        ),
        {"sqlite_autoincrement": True},
    )

    template_id: int = Field(foreign_key="checklist_template.id", ondelete="RESTRICT")
    label: str
    first_date: date
    last_date: date
    recur_unit: str
    recur_interval: int
    generated_through: date | None = None


class ChecklistOccurrence(MilesModel, table=True):
    """One date of a series."""

    __tablename__ = "checklist_occurrence"
    __table_args__ = (
        UniqueConstraint(
            "series_id",
            "occurrence_date",
            name="uq_checklist_occurrence_series_id_occurrence_date",
        ),
        {"sqlite_autoincrement": True},
    )

    series_id: int = Field(foreign_key="checklist_series.id", ondelete="CASCADE")
    occurrence_date: date
    cancelled: bool = False


class ChecklistOccurrenceTask(MilesModel, table=True):
    """Links a task to the occurrence it was made for."""

    __tablename__ = "checklist_occurrence_task"

    occurrence_id: int = Field(
        foreign_key="checklist_occurrence.id", ondelete="CASCADE", index=True
    )
    task_id: int = Field(foreign_key="task.id", ondelete="CASCADE", unique=True)
    section_title: str
    optional: bool
    position: int
