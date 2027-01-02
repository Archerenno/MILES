"""The parked tasks in the owner's journal: find the section, and add an entry.

``journal.md``, directly in the private folder, is a file the owner also types in.
:func:`park` is the only code that writes it. It adds one entry under "Currently
parked" and changes no other byte. The file is read just before each write and
replaced in one step, and a change made in between means doing it again.

Plain code only: no Claude call, database or settings beyond the private folder.
Nothing is logged, and no error holds a word from the file or the command.
"""

import os
import re
import stat
import threading
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from miles.ai.documents import MAX_DOCUMENT_BYTES, fenced_lines, find_sections
from miles.config import Settings, find_repo_root
from miles.privatefiles import check_private_dir, write_bytes_atomic

JOURNAL = "journal.md"
HEADING = "Currently parked"

CODE_USAGE = "park_usage"
CODE_ALREADY_PARKED = "park_already_parked"
CODE_TOO_LARGE = "park_too_large"
CODE_DAMAGED = "park_damaged"
CODE_UNSAFE = "park_unsafe_location"
CODE_UNREADABLE = "park_unreadable"
CODE_NOT_SAVED = "park_not_saved"
CODE_CHANGING = "park_changing"

REFUSALS = {
    CODE_USAGE: "Nothing was saved. Type /park, then the task, then a one-word reason,"
    " on one line. For example: /park ABC-123 tiring",
    CODE_ALREADY_PARKED: f"That task is already under {HEADING}. Nothing was added.",
    CODE_TOO_LARGE: "Nothing was saved: journal.md is too large.",
    CODE_DAMAGED: "Nothing was saved: journal.md looks damaged. Check that it is plain"
    " UTF-8 text and that no code block is left open.",
    CODE_UNSAFE: "Nothing was saved: journal.md isn't a plain file in a safe private"
    " folder.",
    CODE_UNREADABLE: "Nothing was saved: MILES can't read journal.md.",
    CODE_NOT_SAVED: "Nothing was saved: MILES couldn't write journal.md. Check that"
    " no program is holding it open.",
    CODE_CHANGING: "Nothing was saved: journal.md kept changing. Try again.",
}
"""The sentence for each ``ParkRefused`` code."""

_ATTEMPTS = 5
_LOCK = threading.Lock()
_COMMAND = re.compile(r"/park(?:\s|$)", re.IGNORECASE)
_LINE = re.compile(rb"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+")
_ITEM = re.compile(r"^ ?[-*+][ \t]+(.*)$")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_BREAK = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
_BOM = b"\xef\xbb\xbf"


class ParkRefused(Exception):
    """Nothing was saved. ``code`` is a key of :data:`REFUSALS`."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class Parked:
    """What was saved."""

    task: str
    reason: str
    parked: date
    comes_back: date


def park(settings: Settings, command: str, today: date) -> Parked:
    """Add the task that ``command`` names to the journal.

    ``command`` is the whole message, ``/park <task> <reason>``. Raises
    :class:`ParkRefused`, with nothing written.
    """
    task, reason = parse_command(command)
    parked = Parked(task, reason, today, today + timedelta(days=1))
    with _LOCK:
        path, repo_root = _journal_path(settings)
        for _ in range(_ATTEMPTS):
            before = _read(path, repo_root)
            after = add_entry(before, parked)
            try:
                result = write_bytes_atomic(
                    path,
                    after,
                    only_if=lambda seen=before: _read(path, repo_root) == seen,
                )
            except OSError:
                raise ParkRefused(CODE_NOT_SAVED) from None
            if result != "changed":
                return parked
    raise ParkRefused(CODE_CHANGING)


def parse_command(command: str) -> tuple[str, str]:
    """The task and the reason: the last word is the reason."""
    text = command.strip()
    match = _COMMAND.match(text)
    # One line, with no control character: a NUL would make the file unreadable.
    if (
        match is None
        or len(text.splitlines()) != 1
        or any(c != "\t" and unicodedata.category(c) in ("Cc", "Cs") for c in text)
    ):
        raise ParkRefused(CODE_USAGE)
    words = text[match.end() :].strip().rsplit(maxsplit=1)
    if len(words) != 2:
        raise ParkRefused(CODE_USAGE)
    return words[0], words[1]


def parked_section(lines: Sequence[str]) -> tuple[int, int, int] | None:
    """Where "Currently parked" is in ``lines``, which hold no line endings.

    Gives the index of its heading, the index past its own text, and the index
    past everything under it, subsections included. ``None`` if there is none.
    """
    spans = find_sections(lines, "")
    for number, span in enumerate(spans):
        name = span.heading_path[-1].rstrip(" \t:").casefold()
        if not span.has_heading or name != HEADING.casefold():
            continue
        depth, end = len(span.heading_path), span.end
        for later in spans[number + 1 :]:
            if later.heading_path[:depth] != span.heading_path:
                break
            end = later.end
        return span.start, span.end, end
    return None


def add_entry(data: bytes | None, parked: Parked) -> bytes:
    """``data``, the journal's bytes or ``None`` for no file, with the entry added."""
    entry = [
        f"- **{parked.task}**",
        f"  - Parked: {parked.parked.isoformat()}",
        f"  - Why: {parked.reason}",
        f"  - Comes back: {parked.comes_back.isoformat()}, 15 min at the start of"
        " the first work block",
    ]
    raw: list[bytes] = _LINE.findall(data or b"")
    lines = _decode(raw)
    eol = _newline(raw)
    section = parked_section(lines)
    if section is None:
        new = [f"## {HEADING}", "", *entry]
        if lines and lines[-1].strip():
            new.insert(0, "")
        start = len(raw)
        replaced = 0
    else:
        heading, own_end, end = section
        # A code block holds examples, not entries.
        code = fenced_lines(lines)
        _refuse_if_parked(
            [lines[i] for i in range(heading + 1, end) if i not in code], parked.task
        )
        start, replaced, new = _place(lines, code, heading, own_end, entry)
        eol = _ending(raw[start - 1]) or eol

    head, tail = raw[:start], raw[start + replaced :]
    if replaced:
        eol = _ending(raw[start]) or eol
    if head and not _ending(head[-1]):
        head[-1] += eol
    added = [line.encode() + eol for line in new]
    result = b"".join([*head, *added, *tail])

    # A code block that is never closed would swallow the entry, where no later
    # read would find it. A heading put right after it shows whether one does.
    end = len(head) + len(added)
    probe = [*_decode(_LINE.findall(result))[:end], "# end"]
    last = find_sections(probe, "")[-1]
    if not (last.has_heading and last.start == end):
        raise ParkRefused(CODE_DAMAGED)
    if len(result) > MAX_DOCUMENT_BYTES:
        raise ParkRefused(CODE_TOO_LARGE)
    return result


def _place(
    lines: list[str], code: set[int], heading: int, own_end: int, entry: list[str]
) -> tuple[int, int, list[str]]:
    """Where in the section the entry goes: the index, how many lines it replaces
    and the new lines."""
    body = range(heading + 1, own_end)
    text = [i for i in body if i not in code]
    items = [i for i in text if _ITEM.match(lines[i]) and not _is_none_line(lines, i)]
    if not items:
        for i in text:
            if _is_none_line(lines, i):
                return i, 1, entry

    filled = [i for i in body if lines[i].strip() and not _BREAK.match(lines[i])]
    if filled:
        at = filled[-1] + 1
        in_list = bool(items) and (
            bool(_ITEM.match(lines[at - 1])) or lines[at - 1].startswith((" ", "\t"))
        )
        # A blank line between entries only if the file already has them so.
        spaced = not in_list or any(not lines[i - 1].strip() for i in items[1:])
        new = ["", *entry] if spaced else list(entry)
    else:
        at = heading + 1
        if at < len(lines) and not lines[at].strip():
            at, new = at + 1, list(entry)
        else:
            new = ["", *entry]
    if at < len(lines) and lines[at].strip() and not filled:
        new.append("")
    return at, 0, new


def _is_none_line(lines: Sequence[str], index: int) -> bool:
    """Whether the line is "None yet.", as plain text, a list item or emphasised.

    A list item with detail lines under it is an entry, whatever its name.
    """
    line = lines[index]
    words = line.strip().lstrip("-*+ \t").strip("*_ ").casefold()
    if words.rstrip(".") != "none yet":
        return False
    below = next((later for later in lines[index + 1 :] if later.strip()), "")
    return not (_ITEM.match(line) and _indent(below) > _indent(line))


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


def _refuse_if_parked(lines: Sequence[str], task: str) -> None:
    wanted = task.strip().casefold()
    for line in lines:
        item = _ITEM.match(line)
        if item is None:
            continue
        text = item[1].strip()
        names = [text]
        if bold := _BOLD.match(text):
            names.append(bold[1])
        # The second test finds a task that itself holds "**".
        if wanted in (name.strip().casefold() for name in names) or (
            text.casefold() == f"**{wanted}**"
        ):
            raise ParkRefused(CODE_ALREADY_PARKED)


def _decode(raw: Sequence[bytes]) -> list[str]:
    """The lines as text without endings, to read. Never written back."""
    lines = [line.rstrip(b"\r\n").decode("utf-8", errors="replace") for line in raw]
    if lines:
        lines[0] = lines[0].removeprefix("\ufeff")
    return lines


def _ending(line: bytes) -> bytes:
    return line[len(line.rstrip(b"\r\n")) :]


def _newline(raw: Sequence[bytes]) -> bytes:
    """The file's first line ending, or a line feed."""
    return next((ending for line in raw if (ending := _ending(line))), b"\n")


def _journal_path(settings: Settings) -> tuple[Path, Path]:
    try:
        repo_root = find_repo_root()
        root = settings.private_dir.resolve()
        if check_private_dir(root, repo_root) is not None:
            raise ParkRefused(CODE_UNSAFE)
    except OSError, RuntimeError:
        raise ParkRefused(CODE_UNSAFE) from None
    return root / JOURNAL, repo_root


def _read(path: Path, repo_root: Path) -> bytes | None:
    """The journal's bytes, or ``None`` if there is no file.

    Refuses for the same things that stop the chat reading a file: a link, an
    unsafe folder, anything but a regular file, too large or damaged.
    """
    try:
        resolved = path.resolve()
        if os.path.normcase(resolved) != os.path.normcase(path) or (
            check_private_dir(resolved, repo_root) is not None
        ):
            raise ParkRefused(CODE_UNSAFE)
    except OSError, RuntimeError, ValueError:
        raise ParkRefused(CODE_UNSAFE) from None
    try:
        # Never open a pipe or a device: it could block.
        if not stat.S_ISREG(os.stat(path).st_mode):
            raise ParkRefused(CODE_UNREADABLE)
        with open(path, "rb") as file:
            data = file.read(MAX_DOCUMENT_BYTES + 1)
    except FileNotFoundError:
        return None
    except OSError:
        raise ParkRefused(CODE_UNREADABLE) from None
    if len(data) > MAX_DOCUMENT_BYTES:
        raise ParkRefused(CODE_TOO_LARGE)
    try:
        if b"\0" in data:
            raise ParkRefused(CODE_DAMAGED)
        data.removeprefix(_BOM).decode("utf-8")
    except UnicodeDecodeError:
        raise ParkRefused(CODE_DAMAGED) from None
    return data
