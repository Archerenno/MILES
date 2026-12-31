"""Read the owner's other systems, lists and notes for the chat.

:func:`load_owner_files` reads these places under the private folder, fresh on
every call, and nothing else: the documents directly in ``systems/`` (but not the
active system document) and in ``systems/designed/``, the text files directly in
``notes/`` and ``reminders/``, ``onenote/lists.md``, ``goals.txt`` and
``orbit/tickets.md``.

A link anywhere inside the private folder is skipped, so no name can lead to a
file outside those places. Every resolved path also passes
``check_private_dir``. A file that is over 1 MiB, damaged or can't be read is
skipped, and its name alone can be collected, to show the owner. Nothing is
logged and nothing raises for a problem with a file or folder, so no name or path
can reach an error.
"""

import os
import re
import stat
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from miles.ai.documents import MAX_DOCUMENT_BYTES
from miles.config import Settings, find_repo_root
from miles.privatefiles import check_private_dir

DESIGNED_FOLDER = "systems/designed"
"""Where approved designs are saved (ML-42), under the private folder."""

_ACTIVE_SYSTEM = "active-system.md"
_WORK_WORD = "arro"
_COPY_DATE_LINES = 10

_NOTE_HEADER = re.compile(r"([A-Za-z]+):(?: (.*))?")
_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.*)$")
_NUMBERED_STEM = re.compile(r"(.*)-([0-9]+)")

_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_ISO_DATE = re.compile(
    r"\b([0-9]{4})-([0-9]{2})-([0-9]{2})(?:[ T]([0-9]{2}):([0-9]{2}))?"
)
_WORDED_DATE = re.compile(r"\b([0-9]{1,2})\s+([A-Za-z]{3})[A-Za-z]*\s+([0-9]{4})\b")


class Source(StrEnum):
    """Where a file came from, in the order that wins a tie."""

    SYSTEM = "system"
    GOALS = "goals"
    TICKETS = "tickets"
    NOTE = "note"
    LISTS = "lists"
    REMINDERS = "reminders"


@dataclass(frozen=True, slots=True)
class OwnerFile:
    """One document to search. Holds no file name or path."""

    source: Source
    title: str
    lines: tuple[str, ...]
    copied: datetime | None = None
    """When the tickets were copied, in local time."""

    work: bool = False
    """Whether this is the ARRO work system document, which a design never sends."""


def load_owner_files(
    settings: Settings, skipped: list[str] | None = None
) -> list[OwnerFile]:
    """Every readable document in the listed places, always in the same order.

    The name of each file that is over 1 MiB, damaged or can't be read is added
    to ``skipped``: the file name only, with no folder.
    """
    try:
        repo_root = find_repo_root()
        root = settings.private_dir.resolve()
        if check_private_dir(root, repo_root) is not None:
            return []
    except OSError, RuntimeError:
        return []
    reader = _Reader(root, repo_root)

    files: list[OwnerFile] = []
    for name in reader.names("systems", (".md", ".txt")):
        if name.casefold() == _ACTIVE_SYSTEM:
            continue
        if text := reader.read("systems", name):
            stem_words = _stem_title(name).casefold().split()
            files.append(_system_file(name, text, work=_WORK_WORD in stem_words))
    for name in reader.names(DESIGNED_FOLDER, (".md",)):
        if text := reader.read(DESIGNED_FOLDER, name):
            files.append(_system_file(name, text))
    if text := reader.read("goals.txt"):
        files.append(OwnerFile(Source.GOALS, "Goals", _lines(text)))
    if text := reader.read("orbit", "tickets.md"):
        lines = _lines(text)
        files.append(
            OwnerFile(Source.TICKETS, "Work tickets", lines, copied=_copy_date(lines))
        )
    for name in reader.names("notes", (".txt",)):
        if text := reader.read("notes", name):
            files.append(_note(name, text))
    if text := reader.read("onenote", "lists.md"):
        files.append(OwnerFile(Source.LISTS, "OneNote lists", _lines(text)))
    files += _reminder_lists(reader)
    if skipped is not None:
        skipped += reader.skipped
    return files


class _Reader:
    """Reads files below one resolved private folder, and only real ones."""

    def __init__(self, root: Path, repo_root: Path) -> None:
        self._root = root
        self._repo_root = repo_root
        self.skipped: list[str] = []

    def _skip(self, path: Path) -> None:
        # A name that isn't valid text could be neither stored nor sent.
        self.skipped.append(path.name.encode(errors="replace").decode())

    def _real(self, path: Path) -> bool:
        """Whether ``path`` is what it says: no link leads elsewhere."""
        try:
            resolved = path.resolve()
            return os.path.normcase(resolved) == os.path.normcase(path) and (
                check_private_dir(resolved, self._repo_root) is None
            )
        except OSError, RuntimeError, ValueError:
            return False

    def names(self, folder: str, suffixes: tuple[str, ...]) -> list[str]:
        path = self._root / folder
        if not self._real(path):
            return []
        try:
            with os.scandir(path) as entries:
                return sorted(
                    entry.name
                    for entry in entries
                    if not entry.name.startswith(".")
                    and entry.name.lower().endswith(suffixes)
                )
        except OSError:
            return []

    def read(self, *parts: str) -> str | None:
        """The file's text, or ``None`` if it isn't read."""
        path = self._root.joinpath(*parts)
        if not self._real(path):
            return None
        try:
            # Never open a pipe or a device: it could block the message.
            if not stat.S_ISREG(os.stat(path).st_mode):
                return None
            with open(path, "rb") as file:
                data = file.read(MAX_DOCUMENT_BYTES + 1)
        except FileNotFoundError, NotADirectoryError:
            return None  # Not there, which is normal.
        except OSError, ValueError:
            self._skip(path)
            return None
        # A text file never holds a NUL byte, so one that does is damaged.
        if len(data) > MAX_DOCUMENT_BYTES or b"\0" in data:
            self._skip(path)
            return None
        text = data.removeprefix(b"\xef\xbb\xbf").decode("utf-8", errors="replace")
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        return text if text.strip() else None


def _lines(text: str) -> tuple[str, ...]:
    # Line feeds only, so U+2028 and the like stay inside their line.
    return tuple(text.rstrip("\n").split("\n"))


def _stem_title(name: str) -> str:
    return Path(name).stem.replace("-", " ").replace("_", " ").strip() or "Untitled"


def _system_file(name: str, text: str, *, work: bool = False) -> OwnerFile:
    lines = _lines(text)
    title = next(
        (match[1].strip(" \t#") for line in lines if (match := _HEADING.match(line))),
        "",
    )
    return OwnerFile(Source.SYSTEM, title or _stem_title(name), lines, work=work)


def _note(name: str, text: str) -> OwnerFile:
    lines = _lines(text)
    title, headers, start = _stem_title(name), {}, 0
    if lines[0].startswith("# "):
        title, start = lines[0][2:].strip() or title, 1
        for line in lines[1:]:
            match = _NOTE_HEADER.fullmatch(line)
            if match is None or match[1] in headers:
                break
            headers[match[1]] = match[2] or ""
            start += 1
        if lines[start : start + 1] == ("",):
            start += 1
    return OwnerFile(Source.NOTE, title, lines[start:])


def _find_date(text: str) -> datetime | None:
    """The first date in ``text``, at the start of its day if it has no time."""
    try:
        if match := _ISO_DATE.search(text):
            return datetime(*(int(value) for value in match.groups() if value))
        if match := _WORDED_DATE.search(text):
            month = _MONTHS.index(match[2].lower()) + 1
            return datetime(int(match[3]), month, int(match[1]))
    except ValueError:
        return None
    return None


def _copy_date(lines: tuple[str, ...]) -> datetime | None:
    head = lines[:_COPY_DATE_LINES]
    # A line that says it was copied wins over any other date.
    ordered = sorted(head, key=lambda line: "copied" not in line.lower())
    return next((found for line in ordered if (found := _find_date(line))), None)


def _export_order(name: str) -> tuple[str, int, str]:
    """``Export-2`` before ``Export-10``, as the importers order them."""
    stem = Path(name).stem
    match = _NUMBERED_STEM.fullmatch(stem)
    base, number = (match[1], int(match[2])) if match else (stem, 1)
    return base, number, name


def _reminder_lists(reader: _Reader) -> Iterator[OwnerFile]:
    """One document per Reminders list, so that a list is searched as a list.

    A file with another layout is a document of its own.
    """
    lists: defaultdict[str, list[str]] = defaultdict(list)
    other: list[OwnerFile] = []
    for name in sorted(reader.names("reminders", (".txt",)), key=_export_order):
        text = reader.read("reminders", name)
        if not text:
            continue
        lines = _lines(text)
        reminder = _reminder(lines)
        if reminder is None:
            other.append(OwnerFile(Source.REMINDERS, _stem_title(name), lines))
            continue
        list_name, entry = reminder
        lists[list_name] += entry
    for list_name, entries in lists.items():
        yield OwnerFile(
            Source.REMINDERS,
            f"{list_name} reminders" if list_name else "Reminders",
            tuple(entries),
        )
    yield from other


def _reminder(lines: tuple[str, ...]) -> tuple[str, list[str]] | None:
    """The list's name and the reminder as list lines, or ``None``.

    The layout is the one ``miles.extract.reminders`` reads; the AI package
    doesn't import the importers.
    """
    if lines[0] != "=== REMINDER" or len(lines) < 6:
        return None
    labels = ("List:", "Title:", "Due:")
    if not all(map(str.startswith, lines[1:4], labels, strict=True)):
        return None
    list_name, title, due = (line.partition(":")[2].strip() for line in lines[1:4])
    notes_at = next(
        (
            index
            for index in range(6, len(lines))
            if lines[index].startswith("Notes:")
            and lines[index - 1].startswith("Parent:")
        ),
        None,
    )
    if notes_at is None:
        return None
    entry = [f"- {title} (due {due})" if due else f"- {title}"]
    notes = [lines[notes_at][len("Notes:") :].strip(), *lines[notes_at + 1 :]]
    entry += [f"    {line}" for line in notes if line.strip()]
    return list_name, entry
