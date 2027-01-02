"""Checklist templates and their series.

A template is a name and a tree of sections and items, saved as a whole. A series
repeats a template from its first date to its last. ``miles.tasks.catchup``
generates each date's occurrence and tasks, which are copies, so a change to a
template reaches only the occurrences generated afterwards.

Every value is checked here, because table models don't validate. Refusals are
``TaskError``, raised before anything changes, with a fixed sentence that quotes
no input. Every function takes the caller's session, flushes and never commits.
Positions are written by ``miles.tasks.ordering`` alone.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlmodel import Session, col, select

from miles.db.checklists import (
    ChecklistItem,
    ChecklistOccurrence,
    ChecklistOccurrenceTask,
    ChecklistSection,
    ChecklistSeries,
    ChecklistTemplate,
)
from miles.tasks import ordering
from miles.tasks.errors import TaskError
from miles.tasks.service import (
    DUE_DATE_MAX,
    DUE_DATE_MIN,
    TITLE_MAX,
    Repeat,
    check_repeat,
    delete_generated_tasks,
    invalid,
    trimmed,
)

NAME_MAX = 80

# Tells a field that wasn't sent from one sent as ``None``.
_UNSET: Any = object()


@dataclass(frozen=True)
class Item:
    """One thing to do. An optional one never counts as behind."""

    title: str
    optional: bool = False


@dataclass(frozen=True)
class Section:
    """A titled group of items, in order."""

    title: str
    items: Sequence[Item] = ()


@dataclass(frozen=True)
class Template:
    """A stored template with its tree, in order."""

    id: int
    name: str
    sections: tuple[Section, ...]


@dataclass(frozen=True)
class Deleted:
    """What went with a deleted series."""

    occurrences: int
    tasks: int


def _get_template(session: Session, template_id: int) -> ChecklistTemplate:
    template = session.get(ChecklistTemplate, template_id)
    if template is None:
        raise TaskError(404, "not_found", "That template no longer exists.")
    return template


def get_series(session: Session, series_id: int) -> ChecklistSeries:
    series = session.get(ChecklistSeries, series_id)
    if series is None:
        raise TaskError(404, "not_found", "That series no longer exists.")
    return series


def _template_name(session: Session, name: str, own_id: int | None = None) -> str:
    """``name`` trimmed, if it is valid and no other template has it in any case."""
    name = trimmed(name, NAME_MAX, "A template name needs 1 to 80 characters.")
    for other in session.exec(select(ChecklistTemplate)):
        if other.id != own_id and other.name.casefold() == name.casefold():
            raise TaskError(
                409, "template_name_taken", "Another template already has that name."
            )
    return name


def _tree(sections: Iterable[Section]) -> tuple[Section, ...]:
    """The whole tree, checked and trimmed."""
    return tuple(
        Section(
            trimmed(
                section.title, NAME_MAX, "A section title needs 1 to 80 characters."
            ),
            tuple(
                Item(
                    trimmed(
                        item.title,
                        TITLE_MAX,
                        "An item title needs 1 to 200 characters.",
                    ),
                    item.optional,
                )
                for item in section.items
            ),
        )
        for section in sections
    )


def _add_tree(session: Session, template_id: int, tree: tuple[Section, ...]) -> None:
    sections = [ChecklistSection(title=section.title) for section in tree]
    ordering.append_all(session, ordering.sections_of(template_id), sections)
    for row, section in zip(sections, tree, strict=True):
        items = [
            ChecklistItem(title=item.title, optional=item.optional)
            for item in section.items
        ]
        ordering.append_all(session, ordering.items_of(row.id), items)


def create_template(
    session: Session, name: str, sections: Iterable[Section] = ()
) -> ChecklistTemplate:
    name = _template_name(session, name)
    tree = _tree(sections)
    template = ChecklistTemplate(name=name)
    session.add(template)
    session.flush()
    _add_tree(session, template.id, tree)
    return template


def get_template(session: Session, template_id: int) -> Template:
    template = _get_template(session, template_id)
    return Template(
        template.id,
        template.name,
        tuple(
            Section(
                section.title,
                tuple(
                    Item(item.title, item.optional)
                    for item in ordering.members(session, ordering.items_of(section.id))
                ),
            )
            for section in ordering.members(session, ordering.sections_of(template_id))
        ),
    )


def list_templates(session: Session) -> list[ChecklistTemplate]:
    """Every template, by name."""
    templates = session.exec(select(ChecklistTemplate)).all()
    return sorted(templates, key=lambda template: template.name.casefold())


def replace_template(
    session: Session, template_id: int, name: str, sections: Iterable[Section]
) -> ChecklistTemplate:
    """Replace a template's name and whole tree."""
    template = _get_template(session, template_id)
    name = _template_name(session, name, template_id)
    tree = _tree(sections)
    template.name = name
    session.add(template)
    # The items go with their sections, by the database's cascade.
    for section in ordering.members(session, ordering.sections_of(template_id)):
        session.delete(section)
    session.flush()
    _add_tree(session, template_id, tree)
    return template


def delete_template(session: Session, template_id: int) -> None:
    """Delete a template that no series uses."""
    template = _get_template(session, template_id)
    query = select(ChecklistSeries.id).where(ChecklistSeries.template_id == template_id)
    if session.exec(query.limit(1)).first() is not None:
        raise TaskError(409, "template_in_use", "Delete the template's series first.")
    session.delete(template)
    session.flush()


def _label(
    session: Session, template_id: int, label: str, own_id: int | None = None
) -> str:
    """``label`` trimmed, if no other series of the template has it in any case."""
    label = trimmed(label, NAME_MAX, "A series label needs 1 to 80 characters.")
    query = select(ChecklistSeries).where(ChecklistSeries.template_id == template_id)
    for other in session.exec(query):
        if other.id != own_id and other.label.casefold() == label.casefold():
            raise TaskError(
                409,
                "series_label_taken",
                "Another series of this template already has that label.",
            )
    return label


def _check_dates(first_date: date, last_date: date) -> None:
    if not all(DUE_DATE_MIN <= day <= DUE_DATE_MAX for day in (first_date, last_date)):
        raise invalid("A series date must be between 2000 and 2100.")
    if last_date < first_date:
        raise invalid("A series can't end before it starts.")


def create_series(
    session: Session,
    template_id: int,
    label: str,
    *,
    first_date: date,
    last_date: date,
    recurrence: Repeat,
) -> ChecklistSeries:
    """A new series. Its occurrences appear at the next catch-up."""
    _get_template(session, template_id)
    label = _label(session, template_id, label)
    _check_dates(first_date, last_date)
    check_repeat(recurrence.unit, recurrence.interval)
    series = ChecklistSeries(
        template_id=template_id,
        label=label,
        first_date=first_date,
        last_date=last_date,
        recur_unit=str(recurrence.unit),
        recur_interval=recurrence.interval,
    )
    session.add(series)
    session.flush()
    return series


def list_series(session: Session) -> list[ChecklistSeries]:
    """Every series, oldest first."""
    query = select(ChecklistSeries).order_by(col(ChecklistSeries.id))
    return list(session.exec(query))


def update_series(
    session: Session,
    series_id: int,
    *,
    label: str = _UNSET,
    last_date: date = _UNSET,
) -> ChecklistSeries:
    """Change the fields that are given. The rule and first date are fixed.

    An earlier last date keeps the occurrences already generated.
    """
    series = get_series(session, series_id)
    changes: dict[str, Any] = {}
    if label is not _UNSET:
        changes["label"] = _label(session, series.template_id, label or "", series_id)
    if last_date is not _UNSET:
        if last_date is None:
            raise invalid("A series needs a last date.")
        _check_dates(series.first_date, last_date)
        changes["last_date"] = last_date
    for field, value in changes.items():
        setattr(series, field, value)
    session.add(series)
    session.flush()
    return series


def delete_series(session: Session, series_id: int) -> Deleted:
    """Delete a series with its occurrences and their tasks."""
    series = get_series(session, series_id)
    occurrences = session.exec(
        select(ChecklistOccurrence.id).where(ChecklistOccurrence.series_id == series_id)
    ).all()
    task_ids = (
        select(ChecklistOccurrenceTask.task_id)
        .join(ChecklistOccurrence)
        .where(ChecklistOccurrence.series_id == series_id)
    )
    tasks = len(session.exec(task_ids).all())
    delete_generated_tasks(session, task_ids)
    # The occurrences go with the series, by the database's cascade.
    session.delete(series)
    session.flush()
    return Deleted(len(occurrences), tasks)
