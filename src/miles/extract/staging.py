"""The staging envelope every importer fills, and the writer for staging files.

An importer subclasses :class:`StagingDocument`, narrows ``source`` and adds its
own fields. It returns the document and writes nothing itself;
:func:`write_staging` does the writing.
"""

import contextlib
import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = 1
"""Version of the staging file layout."""

Source = Literal["apple_notes", "apple_reminders", "course_checklist"]
"""Where a staging document's data came from."""

WriteResult = Literal["written", "unchanged"]
"""What :func:`write_staging` did."""

WARN_ENCODING_REPAIRED = "encoding_repaired"
"""Warning code: invalid bytes were repaired. ``detail`` is their count."""

WARN_DATE_UNPARSED = "date_unparsed"
"""Warning code: a date didn't parse. ``detail`` is the field label."""

REASON_FOLDER_MISSING = "input folder not found"
"""``SourceFailed`` reason: the input folder doesn't exist."""

REASON_NO_FILES = "no input files"
"""``SourceFailed`` reason: the input folder holds no matching file."""


class StagingModel(BaseModel):
    """Base for every staging model. Unknown fields are rejected.

    Dates are ``str | None`` fields filled with :func:`format_datetime` or
    :func:`format_date`, never ``datetime`` or ``date`` objects.
    """

    model_config = ConfigDict(extra="forbid")


class SkippedFile(StagingModel):
    """An input file that produced no record."""

    file: str
    """File name only, never a path."""

    reason: str
    """snake_case code, e.g. ``missing_header``."""


class StagingWarning(StagingModel):
    """Something the importer had to repair or leave out."""

    code: str
    """snake_case code, e.g. ``date_unparsed``."""

    file: str
    """File name only, never a path."""

    detail: str = ""
    """Short addition to the code; ``""`` when there is nothing to add."""


class StagingDocument(StagingModel):
    """Envelope shared by every staging file."""

    schema_version: Literal[1] = SCHEMA_VERSION
    source: Source
    skipped: list[SkippedFile] = Field(default_factory=list)
    warnings: list[StagingWarning] = Field(default_factory=list)


class SourceFailed(Exception):
    """A whole source can't be read.

    ``reason`` is a short, fixed ASCII string. It never holds a file name, a
    path or text from an export, because it is printed. Raises ``ValueError``
    if the reason is empty or not ASCII.
    """

    reason: str

    def __init__(self, reason: str) -> None:
        if not reason or not reason.isascii():
            raise ValueError("reason must be non-empty ASCII text")
        super().__init__(reason)
        self.reason = reason


def format_datetime(value: datetime) -> str:
    """Return ``YYYY-MM-DDTHH:MM``. Seconds and any time zone are ignored."""
    return f"{format_date(value)}T{value.hour:02d}:{value.minute:02d}"


def format_date(value: date) -> str:
    """Return ``YYYY-MM-DD``. A ``datetime`` gives its date."""
    return f"{value.year:04d}-{value.month:02d}-{value.day:02d}"


def to_json_bytes(document: StagingDocument) -> bytes:
    """Return the exact bytes of the staging file for ``document``.

    UTF-8 without a BOM, LF, two-space indent, non-ASCII written as itself, one
    final newline. Keys keep declaration order, except that ``skipped`` and
    ``warnings`` come last.
    """
    data = document.model_dump(mode="json")
    for key in ("skipped", "warnings"):
        data[key] = data.pop(key)
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write_staging(document: StagingDocument, path: Path) -> WriteResult:
    """Write ``document`` to the file ``path``, creating its folder if needed.

    Returns ``"unchanged"``, and writes nothing, if the file already holds the
    same bytes. Otherwise the file is replaced in one step, so a failed write
    leaves the old file intact and no temporary file. ``OSError`` propagates.
    """
    new = to_json_bytes(document)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_bytes() == new:
        return "unchanged"
    handle = tempfile.NamedTemporaryFile(
        mode="wb", dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False
    )
    temp = Path(handle.name)
    try:
        with handle:
            handle.write(new)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            temp.unlink()
        raise
    return "written"
