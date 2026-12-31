"""A lossless model of a system document, and the edit that changes one line range.

The readers in :mod:`miles.ai.documents` and :mod:`miles.ai.files` drop the BOM,
the line endings and the heading lines, so what they return can't be written
back. This module keeps all of it. Everything here is pure: bytes in, values or
bytes out. No file, database or Claude call.

A line ends at CRLF, LF or a lone CR, which those readers treat as line breaks
too. Line numbers start at 1. Headings and code fences are found by
:func:`miles.ai.documents.find_sections`, as for ``split_document``.

No ``repr`` or exception here holds document text.
"""

import hashlib
import re
from codecs import BOM_UTF8
from collections.abc import Sequence
from dataclasses import dataclass, field

from miles.ai.documents import find_sections

_ENDING = re.compile(r"(\r\n|\r|\n)")


class EditError(ValueError):
    """An edit that can't be made exactly as asked. The message is fixed text."""


@dataclass(frozen=True, slots=True)
class Line:
    """One line and the ending it has in the file."""

    text: str = field(repr=False)
    ending: str
    r"""``"\r\n"``, ``"\n"``, ``"\r"``, or ``""`` for a last line without one."""


@dataclass(frozen=True, slots=True)
class RawDocument:
    """A document's bytes, and its lines if it can be edited."""

    data: bytes = field(repr=False)
    sha256: str
    """Hash of ``data``, in hexadecimal."""

    has_bom: bool
    editable: bool
    """``False`` when ``data`` isn't valid UTF-8. ``lines`` is then empty."""

    lines: tuple[Line, ...] = field(default=(), repr=False)
    """The lines after any BOM."""


@dataclass(frozen=True, slots=True)
class Section:
    """One section of a document, as a range of its lines."""

    heading_path: tuple[str, ...] = field(repr=False)
    """Headings from the top level down; never empty. Paths can repeat."""

    title: str = field(repr=False)
    """The section's own heading, or the document's title before the first one."""

    first_line: int
    """The heading line, where there is one."""

    last_line: int
    """The last line before the next heading, blank lines included."""


def read_document(data: bytes) -> RawDocument:
    """Model ``data`` without losing any of it. Bad bytes are never replaced."""
    sha256 = hashlib.sha256(data).hexdigest()
    has_bom = data.startswith(BOM_UTF8)
    try:
        text = data.removeprefix(BOM_UTF8).decode("utf-8")
    except UnicodeDecodeError:
        return RawDocument(data, sha256, has_bom, editable=False)
    # Text and endings alternate, and a text with no ending comes last.
    pieces = _ENDING.split(text)
    lines = [Line(*pair) for pair in zip(pieces[::2], pieces[1::2], strict=False)]
    if pieces[-1]:
        lines.append(Line(pieces[-1], ""))
    return RawDocument(data, sha256, has_bom, editable=True, lines=tuple(lines))


def sections(document: RawDocument, title: str) -> tuple[Section, ...]:
    """The sections of ``document``; none if it isn't editable.

    ``title`` is the document's title, which heads the text before the first
    heading.
    """
    return tuple(
        Section(span.heading_path, span.heading_path[-1], span.start + 1, span.end)
        for span in find_sections([line.text for line in document.lines], title)
    )


def replace_lines(
    data: bytes, start_line: int, line_count: int, new_lines: Sequence[str]
) -> bytes:
    """``data`` with ``line_count`` lines from ``start_line`` replaced.

    A ``line_count`` of 0 inserts before ``start_line``, which may be one past
    the last line. No ``new_lines`` removes the range. ``new_lines`` hold no line
    endings: each takes the ending of the line before the range, else the file's
    first ending, else LF.

    Bytes outside the range don't change, with one exception. A file with no
    final newline keeps none, so adding or removing lines at its end also adds or
    removes the ending of the line before them. A blank last line is the other
    way round: it only exists with an ending, so it keeps one.

    Raises :class:`EditError` if ``data`` isn't editable, the range is outside
    the document, or the result wouldn't read back as the lines asked for.
    """
    document = read_document(data)
    if not document.editable:
        raise EditError("the document isn't valid UTF-8")
    lines = document.lines
    start = start_line - 1
    if start < 0 or line_count < 0 or start + line_count > len(lines):
        raise EditError("the line range is outside the document")
    if any(_ENDING.search(text) for text in new_lines):
        raise EditError("a new line holds a line ending")
    if not line_count and not new_lines:
        return data

    before, after = lines[:start], lines[start + line_count :]
    ending = (before[-1].ending if before else "") or next(
        (line.ending for line in lines if line.ending), "\n"
    )
    result = [*before, *(Line(text, ending) for text in new_lines), *after]
    if not after and result and not (lines and lines[-1].ending):
        # The end of a file with no final newline changed.
        result[:-1] = [Line(line.text, line.ending or ending) for line in result[:-1]]
        last = result[-1]
        result[-1] = Line(last.text, "" if last.text else last.ending or ending)

    joined = "".join(line.text + line.ending for line in result)
    try:
        encoded = joined.encode("utf-8")
    except UnicodeEncodeError:
        encoded = None
    # Raised out here, so the error that holds the text isn't chained to this one.
    if encoded is None:
        raise EditError("a new line can't be written as UTF-8")
    new_data = (BOM_UTF8 if document.has_bom else b"") + encoded

    # A lone CR before a blank LF line would merge the two into one CRLF.
    written = read_document(new_data)
    if written.has_bom != document.has_bom or [line.text for line in written.lines] != [
        line.text for line in result
    ]:
        raise EditError("the lines can't be written as given")
    return new_data


def lines_to_text(lines: Sequence[str]) -> str:
    r"""The text stored and shown for a run of lines (``before_text``, ``after_text``).

    Every line is followed by a line feed, so no lines is ``""``, one blank line
    is ``"\n"`` and two lines are ``"a\nb\n"``. :func:`text_to_lines` reads it
    back.
    """
    return "".join(f"{line}\n" for line in lines)


def text_to_lines(text: str) -> tuple[str, ...]:
    r"""The lines in ``text``, as stored or as the owner edited it.

    The reverse of :func:`lines_to_text`. One final line ending is optional, so
    ``"a"`` and ``"a\n"`` are both one line. ``""`` is no lines and ``"\n"`` is
    one blank line, so a blank last line needs its own ending (``"a\n\n"``). CRLF
    and CR count as line endings.
    """
    if not text:
        return ()
    pieces = _ENDING.split(text)[::2]
    if not pieces[-1]:
        pieces.pop()
    return tuple(pieces)
