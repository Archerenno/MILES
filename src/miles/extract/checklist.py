"""Importer for the course checklist: one CSV per semester, newest one only.

:func:`import_checklist` reads the CSV with the latest semester code and returns
a :class:`ChecklistDocument`. It writes nothing.
"""

import csv
import io
import re
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import Field

from miles.extract import staging, text
from miles.extract.staging import (
    SourceFailed,
    StagingDocument,
    StagingModel,
    StagingWarning,
)

WARN_NO_SEMESTER_CODE = "no_semester_code"
"""Warning code: a CSV's name holds no semester code, so it was ignored."""

WARN_UNEXPECTED_CELL = "unexpected_cell"
"""Warning code: a cell is neither a tick nor blank. ``detail`` is its position."""

WARN_MARKS_ON_HEADING_ROW = "marks_on_heading_row"
"""Warning code: a course or section row holds ticks. ``detail`` is the row."""

WARN_SUSPECT_DATE_COLUMNS = "suspect_date_columns"
"""Warning code: dated columns before the trusted run. ``detail`` is their count."""

REASON_NO_SEMESTER_FILE = "no file with a semester code"
"""``SourceFailed`` reason: no CSV's name holds a semester code."""

REASON_SEMESTER_TIE = "two files share the latest semester code"
"""``SourceFailed`` reason: the latest semester is ambiguous."""

REASON_BAD_CSV = "checklist file is not valid CSV"
"""``SourceFailed`` reason: the ``csv`` module rejects the chosen file."""

REASON_EMPTY_FILE = "checklist file is empty"
"""``SourceFailed`` reason: the chosen file has no rows."""

SECTION_NAMES = frozenset({"pre lecture", "lecture", "post lecture"})
"""Labels, normalised, that open a section inside a course block."""

# An assumption awaiting the owner's answer: a real break longer than this marks
# every earlier column suspect.
MAX_STEP_DAYS = 21
"""Most days between neighbouring dates in the trusted run."""

_SEMESTER_CODE = re.compile(r"[0-9]{2}S[12]")
_DAY_MONTH = re.compile(r"([0-9]{1,2})/([0-9]{1,2})")
_COURSE_LEVEL = re.compile(r"(?:tutorial|assignment|test)(?: ?[0-9]+)?")
_OPTIONAL = re.compile(r"\boptional\b", re.IGNORECASE)


class ChecklistMark(StagingModel):
    """A ``TRUE`` or ``FALSE`` cell. A blank cell has no mark."""

    col: int
    """Index of the column in the CSV; the label column is 0."""

    done: bool


class ChecklistItem(StagingModel):
    row: int
    """Row number in the CSV; the date row is 1."""

    label: str
    section: str | None
    """The section row's label as written; null for a course-level item."""

    optional: bool
    marks: list[ChecklistMark]


class ChecklistCourse(StagingModel):
    code: str | None
    """Null for the general items above the first course."""

    items: list[ChecklistItem]


class ChecklistColumn(StagingModel):
    col: int
    heading: str
    date: str | None
    suspect: bool
    """True when the heading can't be trusted as a date; ``date`` is then null."""


class ChecklistDocument(StagingDocument):
    source: Literal["course_checklist"] = "course_checklist"
    source_file: str
    semester: str
    year: int
    columns: list[ChecklistColumn] = Field(default_factory=list)
    courses: list[ChecklistCourse] = Field(default_factory=list)


def import_checklist(folder: Path) -> ChecklistDocument:
    """Import the checklist CSV with the latest semester code in ``folder``.

    The other files are not opened. Raises ``SourceFailed`` if there is no
    single latest file or it can't be read as CSV. ``OSError`` propagates.
    """
    path, code, warnings = _choose_file(text.list_export_files(folder, ".csv"))
    year = 2000 + int(code[:2])
    decoded = text.read_export(path)
    if decoded.repaired_bytes:
        warnings.append(
            StagingWarning(
                code=staging.WARN_ENCODING_REPAIRED,
                file=path.name,
                detail=str(decoded.repaired_bytes),
            )
        )
    rows = _read_rows(decoded.text)
    courses, row_warnings = _read_courses(rows, path.name)
    warnings.extend(row_warnings)
    columns = _build_columns(rows[0], courses, year)
    suspect_dates = sum(
        column.suspect and _parse_heading(column.heading, year) is not None
        for column in columns
    )
    if suspect_dates:
        warnings.append(
            StagingWarning(
                code=WARN_SUSPECT_DATE_COLUMNS,
                file=path.name,
                detail=str(suspect_dates),
            )
        )
    return ChecklistDocument(
        source_file=path.name,
        semester=code,
        year=year,
        columns=columns,
        courses=courses,
        warnings=warnings,
    )


def _semester_code(stem: str) -> str | None:
    """Return the first part of ``stem`` that is exactly a code such as ``31S2``."""
    for part in stem.split(" - "):
        if _SEMESTER_CODE.fullmatch(part):
            return part
    return None


def _choose_file(files: Sequence[Path]) -> tuple[Path, str, list[StagingWarning]]:
    """Return the latest file, its code and a warning for each file without one."""
    coded: list[tuple[str, Path]] = []
    warnings: list[StagingWarning] = []
    for path in files:
        code = _semester_code(path.stem)
        if code is None:
            warnings.append(StagingWarning(code=WARN_NO_SEMESTER_CODE, file=path.name))
        else:
            coded.append((code, path))
    if not coded:
        raise SourceFailed(REASON_NO_SEMESTER_FILE)
    # Codes have a fixed width, so text order is year, then semester.
    latest = max(code for code, _ in coded)
    paths = [path for code, path in coded if code == latest]
    if len(paths) > 1:
        raise SourceFailed(REASON_SEMESTER_TIE)
    return paths[0], latest, warnings


def _read_rows(decoded_text: str) -> list[list[str]]:
    """Parse the CSV into stripped cells, every row as wide as the widest."""
    try:
        rows = list(csv.reader(io.StringIO(decoded_text, newline="")))
    except csv.Error:
        raise SourceFailed(REASON_BAD_CSV) from None
    if not rows:
        raise SourceFailed(REASON_EMPTY_FILE)
    width = max(1, *(len(row) for row in rows))
    return [[cell.strip() for cell in row] + [""] * (width - len(row)) for row in rows]


def _normalise(label: str) -> str:
    """Return the form of a label used to recognise section and item names."""
    return re.sub(r"\s+", " ", label.strip().lower().replace("-", " "))


def _parse_cell(cell: str) -> bool | None:
    """Return the tick state of a stripped cell, or ``None`` if it isn't one."""
    return {"TRUE": True, "FALSE": False}.get(cell.upper())


def _read_marks(
    cells: Sequence[str], row: int, file: str
) -> tuple[list[ChecklistMark], list[StagingWarning]]:
    """Read the cells after the label; warn about any that isn't a tick or blank."""
    marks: list[ChecklistMark] = []
    warnings: list[StagingWarning] = []
    for col, cell in enumerate(cells, start=1):
        if not cell:
            continue
        done = _parse_cell(cell)
        if done is None:
            warnings.append(
                StagingWarning(
                    code=WARN_UNEXPECTED_CELL, file=file, detail=f"row {row} col {col}"
                )
            )
        else:
            marks.append(ChecklistMark(col=col, done=done))
    return marks, warnings


def _read_courses(
    rows: Sequence[Sequence[str]], file: str
) -> tuple[list[ChecklistCourse], list[StagingWarning]]:
    """Classify every row after the date row and group the items by course.

    A row with a blank label is a spacer or legend, and the next labelled row
    starts a course. Labels decide what a row is; ticks never do.
    """
    courses: list[ChecklistCourse] = []
    warnings: list[StagingWarning] = []
    section: str | None = None
    section_ended = False
    after_spacer = False

    # In the older layout the date row's label is the first course's code.
    if rows[0][0]:
        courses.append(ChecklistCourse(code=rows[0][0], items=[]))

    for number, (label, *cells) in enumerate(rows[1:], start=2):
        if not label:
            after_spacer = True
            continue
        marks, cell_warnings = _read_marks(cells, number, file)
        warnings.extend(cell_warnings)
        name = _normalise(label)
        is_heading = True
        if after_spacer:
            courses.append(ChecklistCourse(code=label, items=[]))
            section = None
            section_ended = False
            after_spacer = False
        else:
            if not courses:
                courses.append(ChecklistCourse(code=None, items=[]))
            if name in SECTION_NAMES:
                if not section_ended:
                    section = label
            else:
                is_heading = False
                if _COURSE_LEVEL.fullmatch(name):
                    section = None
                    section_ended = True
                courses[-1].items.append(
                    ChecklistItem(
                        row=number,
                        label=label,
                        section=section,
                        optional=_OPTIONAL.search(label) is not None,
                        marks=marks,
                    )
                )
        if is_heading and marks:
            warnings.append(
                StagingWarning(
                    code=WARN_MARKS_ON_HEADING_ROW, file=file, detail=f"row {number}"
                )
            )
    return courses, warnings


def _build_columns(
    date_row: Sequence[str], courses: Sequence[ChecklistCourse], year: int
) -> list[ChecklistColumn]:
    """List each column that has a heading or holds an item's mark."""
    marked = {
        mark.col for course in courses for item in course.items for mark in item.marks
    }
    listed = [
        (col, heading)
        for col, heading in enumerate(date_row)
        if col > 0 and (heading or col in marked)
    ]
    dates = _assign_dates([heading for _, heading in listed], year)
    return [
        ChecklistColumn(
            col=col,
            heading=heading,
            date=None if day is None else staging.format_date(day),
            suspect=day is None,
        )
        for (col, heading), day in zip(listed, dates, strict=True)
    ]


def _parse_heading(heading: str, year: int) -> date | None:
    """Return the date a ``D/M`` heading names in ``year``, or ``None``."""
    match = _DAY_MONTH.fullmatch(heading)
    if match is None:
        return None
    try:
        return date(year, int(match[2]), int(match[1]))
    except ValueError:
        return None  # e.g. 31/2


def _trusted_start(days: Sequence[date]) -> int:
    """Return the index where the trusted run starts, or ``len(days)``.

    The run is the longest one that ends at the last date, holds only weekdays,
    and goes forward by 1 to ``MAX_STEP_DAYS`` days at every step.
    """
    start = len(days)
    for index in range(len(days) - 1, -1, -1):
        if days[index].weekday() >= 5:
            break
        if start < len(days):
            step = (days[start] - days[index]).days
            if not 0 < step <= MAX_STEP_DAYS:
                break
        start = index
    return start


def _assign_dates(headings: Sequence[str], year: int) -> list[date | None]:
    """Return the date of each column, or ``None`` for a suspect one.

    ``headings`` are the listed columns' headings in order. The first headings of
    a sheet can be left over from an earlier one, so a date counts only inside the
    trusted run (see :func:`_trusted_start`). Headings that aren't dates are
    skipped by the run. This is the only place a column's date is decided.
    """
    parsed = [_parse_heading(heading, year) for heading in headings]
    dated = [index for index, day in enumerate(parsed) if day is not None]
    start = _trusted_start([day for day in parsed if day is not None])
    trusted = set(dated[start:])
    return [day if index in trusted else None for index, day in enumerate(parsed)]
