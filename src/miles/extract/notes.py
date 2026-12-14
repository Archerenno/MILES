"""The Apple Notes importer: one exported text file per note.

:func:`import_notes` turns a folder of exported notes into the ``apple_notes``
staging document. ``body`` holds a note's text unchanged and is the source of
truth; ``lines`` is a parsed view of the same text.
"""

import re
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from miles.extract import staging, text
from miles.extract.staging import (
    SkippedFile,
    StagingDocument,
    StagingModel,
    StagingWarning,
)

SKIP_MISSING_HEADER = "missing_header"
"""``SkippedFile`` reason: the first line isn't ``# <title>``."""

_TITLE_PREFIX = "# "

# "<Word>:" or "<Word>: <value>".
_HEADER_LINE = re.compile(r"([A-Za-z]+):(?: (.*))?")

# At most one leading tab, or any leading spaces, then a marker and a tab or space.
_LIST_LINE = re.compile(r"(?:\t| *)(⁃|•|–|-|✓|◦|[0-9]+\.)[\t ](.*)")


class TextLine(StagingModel):
    """A line that is none of the other kinds."""

    kind: Literal["text"] = "text"
    text: str


class BulletLine(StagingModel):
    """A bulleted list item."""

    kind: Literal["bullet"] = "bullet"
    marker: Literal["⁃", "•", "–", "-"]
    text: str


class CheckLine(StagingModel):
    """A checklist item: ``✓`` is ticked, ``◦`` isn't."""

    kind: Literal["check"] = "check"
    marker: Literal["✓", "◦"]
    text: str
    checked: bool


class NumberedLine(StagingModel):
    """A numbered list item."""

    kind: Literal["numbered"] = "numbered"
    marker: str
    """The number with its full stop, e.g. ``1.``."""

    text: str


class BlankLine(StagingModel):
    """An empty or whitespace-only line."""

    kind: Literal["blank"] = "blank"
    text: Literal[""] = ""


NoteLine = Annotated[
    TextLine | BulletLine | CheckLine | NumberedLine | BlankLine,
    Field(discriminator="kind"),
]
"""One entry of :attr:`NoteRecord.lines`."""


class NoteRecord(StagingModel):
    """One note."""

    id: str
    """The source file's name."""

    title: str
    folder: str | None
    created: str | None
    modified: str | None
    extra_headers: dict[str, str]
    """Header lines with any other label, in file order."""

    body: str
    """The note's text, unchanged."""

    lines: list[NoteLine]
    """One entry per body line; empty for an empty body."""

    encoding_repaired: bool


class NotesDocument(StagingDocument):
    """The ``apple_notes`` staging document."""

    source: Literal["apple_notes"] = "apple_notes"
    records: list[NoteRecord] = Field(default_factory=list)


def parse_line(line: str) -> NoteLine:
    """Classify one body line. ``text`` loses the marker and outer whitespace."""
    stripped = line.strip()
    if not stripped:
        return BlankLine()
    match = _LIST_LINE.fullmatch(line)
    if match is None:
        return TextLine(text=stripped)
    marker, item = match[1], match[2].strip()
    if marker in ("✓", "◦"):
        return CheckLine(marker=marker, text=item, checked=marker == "✓")
    if marker.endswith("."):
        return NumberedLine(marker=marker, text=item)
    return BulletLine(marker=marker, text=item)


def import_notes(folder: Path) -> NotesDocument:
    """Read every ``.txt`` file directly in ``folder`` into one document.

    Records, skipped files and warnings are in file order. Raises
    ``SourceFailed`` if the folder is missing or holds no ``.txt`` file.
    ``OSError`` from reading a file propagates.
    """
    document = NotesDocument()
    for path in text.list_export_files(folder, ".txt"):
        decoded = text.read_export(path)
        if decoded.repaired_bytes:
            document.warnings.append(
                StagingWarning(
                    code=staging.WARN_ENCODING_REPAIRED,
                    file=path.name,
                    detail=str(decoded.repaired_bytes),
                )
            )
        record, warnings = _parse_note(path.name, decoded)
        document.warnings.extend(warnings)
        if record is None:
            document.skipped.append(
                SkippedFile(file=path.name, reason=SKIP_MISSING_HEADER)
            )
        else:
            document.records.append(record)
    return document


def _parse_note(
    name: str, decoded: text.DecodedText
) -> tuple[NoteRecord | None, list[StagingWarning]]:
    """Return the note's record, or ``None`` without a title, and date warnings."""
    lines = text.split_lines(decoded.text)
    if not lines[0].startswith(_TITLE_PREFIX):
        return None, []

    headers: dict[str, str] = {}
    body_start = 1
    for line in lines[1:]:
        match = _HEADER_LINE.fullmatch(line)
        # A repeated label starts the body, so neither value is lost.
        if match is None or match[1] in headers:
            break
        headers[match[1]] = (match[2] or "").strip()
        body_start += 1
    if lines[body_start : body_start + 1] == [""]:
        body_start += 1
    body = "\n".join(lines[body_start:]).removesuffix("\n")

    dates: dict[str, str | None] = {"Created": None, "Modified": None}
    warnings: list[StagingWarning] = []
    for label, value in headers.items():
        if label not in dates or not value:
            continue
        parsed = text.parse_export_date(value)
        if parsed is None:
            warnings.append(
                StagingWarning(code=staging.WARN_DATE_UNPARSED, file=name, detail=label)
            )
        else:
            dates[label] = staging.format_datetime(parsed)

    record = NoteRecord(
        id=name,
        title=lines[0].removeprefix(_TITLE_PREFIX),
        folder=headers.get("Folder"),
        created=dates["Created"],
        modified=dates["Modified"],
        extra_headers={
            label: value
            for label, value in headers.items()
            if label != "Folder" and label not in dates
        },
        body=body,
        lines=[parse_line(line) for line in text.split_lines(body)] if body else [],
        encoding_repaired=decoded.repaired_bytes > 0,
    )
    return record, warnings
