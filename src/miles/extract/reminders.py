"""Import an Apple Reminders export: one text file per open reminder.

A file holds seven labels in a fixed order, read by position and never by
searching, because tags and notes may hold lines that look like labels::

    === REMINDER
    List: ...
    Title: ...
    Due: ...
    Created: ...
    Tags: ...      (one tag a line)
    Parent: ...
    Notes: ...     (everything up to the end of the file)
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import Field

from miles.extract import staging, text
from miles.extract.staging import (
    SkippedFile,
    StagingDocument,
    StagingModel,
    StagingWarning,
)

RECURRING_LIST_NAME = "recurring"
"""The list whose reminders repeat. The export doesn't say how."""

SKIP_BAD_LAYOUT = "bad_layout"
"""Skip reason: the file's labels aren't the expected ones in order."""

WARN_PARENT_AMBIGUOUS = "parent_ambiguous"
"""Warning code: several reminders fit the parent title. ``detail`` is how many."""

WARN_PARENT_NOT_FOUND = "parent_not_found"
"""Warning code: no reminder fits the parent title. ``detail`` is empty."""

_FIRST_LINE = "=== REMINDER"
_LABELS = ("List:", "Title:", "Due:", "Created:", "Tags:")

# ReminderRecord has a field named "list", which would shadow the built-in.
_Tags = list[str]


class ReminderRecord(StagingModel):
    """One reminder."""

    id: str
    """The export's file name."""

    position: int
    """1-based place among all records, in file order."""

    list: str | None
    list_position: int
    """1-based place among the records of the same list."""

    title: str | None
    due_date: str | None
    due_time: str | None
    """``HH:MM``, or null if the due time is midnight, which means "no time"."""

    created: str | None
    tags: _Tags
    parent_title: str | None
    """The parent's title as exported, kept even if no parent was found."""

    parent_id: str | None
    notes: str
    completed: bool
    """Always false: only open reminders are exported."""

    repeat: None
    """Always null: the export loses the repeat setting."""

    repeat_unknown: bool
    """Whether the reminder repeats in a way the export lost."""

    encoding_repaired: bool


class RemindersDocument(StagingDocument):
    """Staging document for the Reminders export."""

    source: Literal["apple_reminders"] = "apple_reminders"
    records: list[ReminderRecord] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class _RawReminder:
    """The values of one file, without their labels and otherwise as written."""

    list: str
    title: str
    due: str
    created: str
    tags: _Tags
    parent: str
    notes: str


def import_reminders(folder: Path) -> RemindersDocument:
    """Read every ``.txt`` file directly in ``folder`` into one document.

    A file that doesn't fit the layout is listed in ``skipped``, and the others
    are still read. Writes nothing. Raises ``SourceFailed`` if the folder is
    missing or holds no ``.txt`` file; ``OSError`` propagates.
    """
    document = RemindersDocument()
    list_sizes: Counter[str | None] = Counter()
    for path in text.list_export_files(folder, ".txt"):
        decoded = text.read_export(path)
        raw = _parse(text.split_lines(decoded.text.removesuffix("\n")))
        if raw is None:
            document.skipped.append(SkippedFile(file=path.name, reason=SKIP_BAD_LAYOUT))
            continue

        if decoded.repaired_bytes:
            document.warnings.append(
                StagingWarning(
                    code=staging.WARN_ENCODING_REPAIRED,
                    file=path.name,
                    detail=str(decoded.repaired_bytes),
                )
            )
        due = _parse_date(raw.due, "Due", path.name, document.warnings)
        created = _parse_date(raw.created, "Created", path.name, document.warnings)
        list_name = _none_if_blank(raw.list)
        list_sizes[list_name] += 1
        document.records.append(
            ReminderRecord(
                id=path.name,
                position=len(document.records) + 1,
                list=list_name,
                list_position=list_sizes[list_name],
                title=_none_if_blank(raw.title),
                due_date=staging.format_date(due) if due else None,
                due_time=_format_due_time(due) if due else None,
                created=staging.format_datetime(created) if created else None,
                tags=[tag.strip() for tag in raw.tags if tag.strip()],
                parent_title=_none_if_blank(raw.parent),
                parent_id=None,
                notes=_none_if_blank(raw.notes) or "",
                completed=False,
                repeat=None,
                repeat_unknown=raw.list.strip().casefold() == RECURRING_LIST_NAME,
                encoding_repaired=decoded.repaired_bytes > 0,
            )
        )
    _link_parents(document)
    return document


def _parse(lines: list[str]) -> _RawReminder | None:
    """Split one file into its values, or return ``None`` for a bad layout."""
    tags_at = len(_LABELS)
    if len(lines) <= tags_at or lines[0] != _FIRST_LINE:
        return None
    head = lines[1 : tags_at + 1]
    if not all(
        line.startswith(label) for line, label in zip(head, _LABELS, strict=True)
    ):
        return None
    parent_at = next(
        (i for i in range(tags_at + 1, len(lines)) if lines[i].startswith("Parent:")),
        None,
    )
    if parent_at is None:
        return None
    notes_at = parent_at + 1
    if notes_at >= len(lines) or not lines[notes_at].startswith("Notes:"):
        return None
    list_name, title, due, created, first_tag = map(_value, head)
    return _RawReminder(
        list=list_name,
        title=title,
        due=due,
        created=created,
        tags=[first_tag, *lines[tags_at + 1 : parent_at]],
        parent=_value(lines[parent_at]),
        notes="\n".join([_value(lines[notes_at]), *lines[notes_at + 1 :]]),
    )


def _value(line: str) -> str:
    """Drop a line's label, and one space after it if there is one."""
    return line.partition(":")[2].removeprefix(" ")


def _none_if_blank(value: str) -> str | None:
    return value if value.strip() else None


def _parse_date(
    value: str, label: str, file: str, warnings: list[StagingWarning]
) -> datetime | None:
    """Parse a date, adding a warning if it isn't blank and doesn't parse."""
    if not value.strip():
        return None
    parsed = text.parse_export_date(value)
    if parsed is None:
        warnings.append(
            StagingWarning(code=staging.WARN_DATE_UNPARSED, file=file, detail=label)
        )
    return parsed


def _format_due_time(due: datetime) -> str | None:
    """Return ``HH:MM``, or ``None`` for midnight: exported if no time was set."""
    if due.hour == 0 and due.minute == 0:
        return None
    return f"{due.hour:02d}:{due.minute:02d}"


def _link_parents(document: RemindersDocument) -> None:
    """Fill ``parent_id`` from the parent titles, adding warnings."""
    by_title: defaultdict[tuple[str | None, str | None], list[ReminderRecord]]
    by_title = defaultdict(list)
    for record in document.records:
        by_title[record.list, record.title].append(record)

    for record in document.records:
        if record.parent_title is None:
            continue
        candidates = [
            other
            for other in by_title.get((record.list, record.parent_title), [])
            if other is not record
        ]
        if not candidates:
            document.warnings.append(
                StagingWarning(code=WARN_PARENT_NOT_FOUND, file=record.id)
            )
            continue
        # Candidates are in file order: the nearest earlier one is the last of
        # the earlier ones, and the nearest later one is the first of all.
        earlier = [c for c in candidates if c.position < record.position]
        record.parent_id = (earlier[-1] if earlier else candidates[0]).id
        if len(candidates) > 1:
            document.warnings.append(
                StagingWarning(
                    code=WARN_PARENT_AMBIGUOUS,
                    file=record.id,
                    detail=str(len(candidates)),
                )
            )
