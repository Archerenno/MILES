"""Claude's drafted edit of a system document: parse the reply and check it.

The reply is free text in this format::

    SECTION: <number of one sent section>
    FIND:
    <whole lines of that section>
    REPLACE:
    <the lines that replace them; may be empty>
    CONFLICT: <section number> | <a line of that section>      (zero or more)

or the single line ``NONE``. :func:`parse_drafted_edit` accepts nothing else and
never guesses: a line is compared exactly, apart from its ending. Everything here
is pure. Whether the reply was complete (not truncated or refused) is for the
caller to check.

A document line can read as one of the keywords above, and then a reply can't be
split with certainty, so a section that holds one can't be edited.

No ``repr`` here holds reply or document text.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from miles.ai.editable import (
    EditError,
    RawDocument,
    Section,
    lines_to_text,
    replace_lines,
    text_to_lines,
)

_NONE = "NONE"
_FIND = "FIND:"
_REPLACE = "REPLACE:"
_SECTION = "SECTION:"
_CONFLICT = "CONFLICT:"
# Nine digits is far more sections than exist, and keeps int() from raising.
_SECTION_LINE = re.compile(r"SECTION: *([0-9]{1,9})\s*")
_CONFLICT_LINE = re.compile(r"CONFLICT: *([0-9]{1,9}) *\| ?(.*\S.*)")


class DraftFailure(StrEnum):
    """Why a reply gave no draft. The values are the chat's failure codes."""

    NO_SECTION = "change_no_section"
    """Claude answered ``NONE``, or no section fit the limit and no call was made."""

    UNUSABLE = "change_unusable"

    NO_DOCUMENTS = "change_no_documents"
    """There is no system document to change, so nothing was sent."""


@dataclass(frozen=True, slots=True)
class SentSection:
    """A section that was sent to Claude, and the document it is part of."""

    document_key: str = field(repr=False)
    document_title: str = field(repr=False)
    document: RawDocument
    section: Section
    """One of the sections of ``document``."""


@dataclass(frozen=True, slots=True)
class Conflict:
    """A rule Claude says the change contradicts."""

    document_title: str = field(repr=False)
    heading_path: tuple[str, ...] = field(repr=False)
    line: str = field(repr=False)
    """As Claude quoted it."""

    found: bool
    """Whether that section has exactly this line."""


@dataclass(frozen=True, slots=True)
class DraftedEdit:
    """A checked change that ``replace_lines`` can apply to the drafted bytes."""

    document_key: str = field(repr=False)
    base_sha256: str
    document_title: str = field(repr=False)
    heading_path: tuple[str, ...] = field(repr=False)
    start_line: int
    """Line of the raw file; for an addition, the line it goes before."""

    before_line_count: int
    before_text: str = field(repr=False)
    after_text: str = field(repr=False)
    conflicts: tuple[Conflict, ...] = field(default=(), repr=False)


@dataclass(frozen=True, slots=True)
class _Reply:
    number: int
    find: Sequence[str] = field(repr=False)
    replace: Sequence[str] = field(repr=False)
    conflicts: Sequence[tuple[int, str]] = field(repr=False)


def parse_drafted_edit(
    reply: str, sent: Mapping[int, SentSection]
) -> DraftedEdit | DraftFailure:
    """The edit that ``reply`` asks for, checked against the sections ``sent``,
    which are keyed by the number each was given.
    """
    if reply.strip() == _NONE:
        return DraftFailure.NO_SECTION
    parsed = _parse(text_to_lines(reply))
    if parsed is None or parsed.number not in sent:
        return DraftFailure.UNUSABLE
    target = sent[parsed.number]
    lines = _section_lines(target)
    if any(map(_is_keyword, lines)):
        return DraftFailure.UNUSABLE

    find, replace = list(parsed.find), list(parsed.replace)
    size = len(find)
    matches = [
        index
        for index in range(len(lines) - size + 1)
        if lines[index : index + size] == find
    ]
    if len(matches) != 1:
        return DraftFailure.UNUSABLE

    shortest = min(size, len(replace))
    head = 0
    while head < shortest and find[head] == replace[head]:
        head += 1
    tail = 0
    while tail < shortest - head and find[-1 - tail] == replace[-1 - tail]:
        tail += 1
    before = find[head : size - tail]
    after = replace[head : len(replace) - tail]
    if not before and not after:
        return DraftFailure.UNUSABLE

    start_line = target.section.first_line + matches[0] + head
    try:
        replace_lines(target.document.data, start_line, len(before), after)
    except EditError:
        return DraftFailure.UNUSABLE

    return DraftedEdit(
        document_key=target.document_key,
        base_sha256=target.document.sha256,
        document_title=target.document_title,
        heading_path=target.section.heading_path,
        start_line=start_line,
        before_line_count=len(before),
        before_text=lines_to_text(before),
        after_text=lines_to_text(after),
        conflicts=tuple(
            Conflict(
                document_title=sent[number].document_title,
                heading_path=sent[number].section.heading_path,
                line=line,
                found=line in _section_lines(sent[number]),
            )
            for number, line in parsed.conflicts
            if number in sent
        ),
    )


def _parse(lines: Sequence[str]) -> _Reply | None:
    """``lines`` as the parts of an edit, or ``None`` if the shape is wrong."""
    if len(lines) < 3:
        return None
    section = _SECTION_LINE.fullmatch(lines[0])
    if section is None or lines[1].rstrip() != _FIND:
        return None
    body = lines[2:]
    middle = next((i for i, line in enumerate(body) if line.rstrip() == _REPLACE), None)
    if middle is None:
        return None
    find, rest = body[:middle], body[middle + 1 :]
    end = next(
        (i for i, line in enumerate(rest) if line.startswith(_CONFLICT)), len(rest)
    )
    replace = rest[:end]
    if not find or any(map(_is_keyword, (*find, *replace))):
        return None
    conflicts = []
    for line in rest[end:]:
        if not line.strip():
            continue
        conflict = _CONFLICT_LINE.fullmatch(line)
        if conflict is None:
            return None
        conflicts.append((int(conflict[1]), conflict[2]))
    return _Reply(int(section[1]), find, replace, conflicts)


def _is_keyword(line: str) -> bool:
    """Whether ``line``, indented or not, reads as part of the reply format."""
    text = line.strip()
    return text in (_FIND, _REPLACE) or text.startswith((_SECTION, _CONFLICT))


def _section_lines(sent: SentSection) -> list[str]:
    section = sent.section
    return [
        line.text
        for line in sent.document.lines[section.first_line - 1 : section.last_line]
    ]
