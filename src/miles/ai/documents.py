"""The owner's system document: load it and split it into parts.

:func:`load_system_document` reads exactly one file, ``systems/active-system.md``
under the private folder, fresh on every call. It opens no other file, lists no
folder, logs nothing and never raises for a problem with the file or the folder:
the result carries a :class:`DocumentState` instead.

No state, part or ``repr`` holds a file path, a folder name or an exception
message, so a result is safe to show in the UI or send to Claude.

:func:`split_document` splits text at Markdown (ATX) headings. Lines are split on
line feeds only, never with ``str.splitlines``, so characters such as U+2028
stay inside their line.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import NamedTuple

from miles.config import Settings, find_repo_root
from miles.privatefiles import check_private_dir

DOCUMENT_NAME = "Active system"
"""Heading of the text before the first heading."""

MAX_DOCUMENT_BYTES = 1024 * 1024
"""Largest document accepted, in bytes. A file of exactly this size loads."""

_FOLDER = "systems"
_FILE = "active-system.md"
_BOM = b"\xef\xbb\xbf"

_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*)$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_ITEM_FENCE = re.compile(r"^ {0,3}(?:[-*+]|[0-9]{1,9}[.)])[ \t]{1,4}(`{3,}|~{3,})(.*)$")


class DocumentState(StrEnum):
    """Whether the document could be loaded, and if not, why."""

    LOADED = "loaded"
    MISSING = "missing"
    EMPTY = "empty"
    UNREADABLE = "unreadable"
    TOO_LARGE = "too_large"
    UNSAFE_LOCATION = "unsafe_location"


@dataclass(frozen=True, slots=True)
class DocumentPart:
    """One part of the document: a heading path and the text under it."""

    heading_path: tuple[str, ...]
    """Headings from the top level down; never empty."""

    text: str
    """Text under the heading, up to the next heading of any level; may be ``""``."""

    @property
    def heading(self) -> str:
        """The heading path joined for display, e.g. ``"Work > Gears"``."""
        return " > ".join(self.heading_path)


class SectionSpan(NamedTuple):
    """One section as indexes into the lines that :func:`find_sections` was given."""

    heading_path: tuple[str, ...]
    start: int
    """Index of the heading line, or of the first line when there is none."""

    end: int
    """Index just past the last line."""

    has_heading: bool


@dataclass(frozen=True, slots=True)
class SystemDocument:
    """The loaded document. ``parts`` is empty unless ``state`` is ``LOADED``."""

    state: DocumentState
    parts: tuple[DocumentPart, ...] = ()


def load_system_document(settings: Settings) -> SystemDocument:
    """Read and split the active system document under ``settings.private_dir``."""
    path = settings.private_dir / _FOLDER / _FILE
    try:
        repo_root = find_repo_root()
        unsafe = check_private_dir(
            settings.private_dir.resolve(), repo_root
        ) or check_private_dir(path.resolve(), repo_root)
    except OSError, RuntimeError:
        # A check that can't be made must not count as safe.
        return SystemDocument(DocumentState.UNSAFE_LOCATION)
    if unsafe is not None:  # The reason names a folder, so it is dropped.
        return SystemDocument(DocumentState.UNSAFE_LOCATION)

    try:
        with open(path, "rb") as file:
            data = file.read(MAX_DOCUMENT_BYTES + 1)
    except FileNotFoundError, NotADirectoryError:
        return SystemDocument(DocumentState.MISSING)
    except OSError:
        return SystemDocument(DocumentState.UNREADABLE)
    if len(data) > MAX_DOCUMENT_BYTES:
        return SystemDocument(DocumentState.TOO_LARGE)

    data = data.removeprefix(_BOM)
    text = data.decode("utf-8", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        return SystemDocument(DocumentState.EMPTY)
    return SystemDocument(DocumentState.LOADED, split_document(text))


def split_document(text: str) -> tuple[DocumentPart, ...]:
    """Split ``text`` at ATX headings into parts, in document order.

    Text before the first heading becomes a part headed :data:`DOCUMENT_NAME`,
    unless it is only whitespace. Headings inside fenced code blocks don't split,
    including a block whose fence opens on a list item's first line.
    """
    lines = text.split("\n")
    parts: list[DocumentPart] = []
    for span in find_sections(lines, DOCUMENT_NAME):
        body = lines[span.start + span.has_heading : span.end]
        # Drop blank (whitespace-only) lines at the start and end only.
        start, end = 0, len(body)
        while start < end and not body[start].strip():
            start += 1
        while end > start and not body[end - 1].strip():
            end -= 1
        parts.append(DocumentPart(span.heading_path, "\n".join(body[start:end])))
    return tuple(parts)


def find_sections(lines: Sequence[str], title: str) -> list[SectionSpan]:
    """Where each section of ``lines`` starts and ends, in document order.

    ``lines`` hold no line endings. This is the one place that decides what a
    heading and a code fence are. A section runs from its heading up to the next
    heading of any level. Text before the first heading is a section headed
    ``title``, unless it is only whitespace.
    """
    headings: list[tuple[int, tuple[str, ...]]] = []
    stack: list[tuple[int, str]] = []
    code = fenced_lines(lines)
    for index, line in enumerate(lines):
        if index in code:
            continue
        heading = _HEADING.match(line)
        name = _strip_closing_run(heading[2]).strip(" \t") if heading else ""
        if not name:
            continue
        level = len(heading[1])
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, name))
        headings.append((index, tuple(part for _, part in stack)))

    ends = [index for index, _ in headings] + [len(lines)]
    spans = [
        SectionSpan(path, index, end, True)
        for (index, path), end in zip(headings, ends[1:], strict=True)
    ]
    if any(line.strip() for line in lines[: ends[0]]):
        spans.insert(0, SectionSpan((title,), 0, ends[0], False))
    return spans


def fenced_lines(lines: Sequence[str]) -> set[int]:
    """The indexes of the lines in fenced code blocks, the fences included."""
    found: set[int] = set()
    fence: str | None = None
    max_indent = 3
    for index, line in enumerate(lines):
        if fence is not None:
            found.add(index)
            if _closes(line, fence, max_indent):
                fence = None
            continue
        item = _ITEM_FENCE.match(line)
        opened = item or _FENCE.match(line)
        if opened and not (opened[1][0] == "`" and "`" in opened[2]):
            found.add(index)
            fence = opened[1]
            max_indent = 3 + (_width(line[: item.start(1)]) if item else 0)
    return found


def _strip_closing_run(content: str) -> str:
    """``content`` without the ``#`` run that closes a heading, if it has one.

    The run counts only after a space or tab, or when it is all there is. Plain
    string calls keep this linear; a regular expression here was quadratic on a
    long run of spaces.
    """
    stripped = content.rstrip(" \t")
    body = stripped.rstrip("#")
    if body != stripped and (not body or body[-1] in " \t"):
        return body
    return content


def _width(prefix: str) -> int:
    """Columns ``prefix`` takes up, with tab stops every four columns."""
    return len(prefix.expandtabs(4))


def _closes(line: str, fence: str, max_indent: int) -> bool:
    """Whether ``line``, indented up to ``max_indent``, closes ``fence``."""
    rest = line.lstrip(" \t")
    if _width(line[: len(line) - len(rest)]) > max_indent:
        return False
    run = len(rest) - len(rest.lstrip(fence[0]))
    return run >= len(fence) and not rest[run:].strip(" \t")
