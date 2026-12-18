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
from dataclasses import dataclass
from enum import StrEnum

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
    parts: list[DocumentPart] = []
    stack: list[tuple[int, str]] = []
    path: tuple[str, ...] = (DOCUMENT_NAME,)
    body: list[str] = []
    fence: str | None = None
    max_indent = 3

    def flush(is_preamble: bool) -> None:
        # Drop blank (whitespace-only) lines at the start and end only.
        start, end = 0, len(body)
        while start < end and not body[start].strip():
            start += 1
        while end > start and not body[end - 1].strip():
            end -= 1
        if is_preamble and start == end:
            return
        parts.append(DocumentPart(path, "\n".join(body[start:end])))

    preamble = True
    for line in text.split("\n"):
        if fence is not None:
            if _closes(line, fence, max_indent):
                fence = None
            body.append(line)
            continue
        item = _ITEM_FENCE.match(line)
        opened = item or _FENCE.match(line)
        if opened and not (opened[1][0] == "`" and "`" in opened[2]):
            fence = opened[1]
            max_indent = 3 + (_width(line[: item.start(1)]) if item else 0)
            body.append(line)
            continue
        heading = _HEADING.match(line)
        title = _strip_closing_run(heading[2]).strip(" \t") if heading else ""
        if not title:
            body.append(line)
            continue
        flush(preamble)
        preamble = False
        level = len(heading[1])
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        path = tuple(name for _, name in stack)
        body = []
    flush(preamble)
    return tuple(parts)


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
