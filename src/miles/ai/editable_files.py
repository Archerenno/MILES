"""Find the system documents that may be changed, and load them without loss.

The documents are the ``.md`` and ``.txt`` files directly in ``systems/`` and in
``systems/designed/``, under the private folder, read fresh on every call. This
reader is stricter than the chat's, because its result leads to a write: a link,
a junction, a file that isn't regular, one over 1 MiB and one that isn't valid
UTF-8 are left out. So is one with a NUL byte, which no text file holds.

It only reads. Nothing is logged and nothing raises for a problem with a file or
folder, and no ``repr`` holds a key, title, path or document text.
"""

import os
import stat
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from miles.ai.documents import DOCUMENT_NAME, MAX_DOCUMENT_BYTES
from miles.ai.editable import RawDocument, read_document
from miles.ai.files import system_title
from miles.config import Settings, find_repo_root
from miles.privatefiles import check_private_dir

_SYSTEMS = "systems"
_FOLDERS = ("", "designed/")
"""The two folders, as the start of a key."""
_ACTIVE_SYSTEM = "active-system.md"
_SUFFIXES = (".md", ".txt")


@dataclass(frozen=True, slots=True)
class EditableDocument:
    """One document that may be changed."""

    key: str = field(repr=False)
    """The path relative to ``systems/``, with forward slashes. Private."""

    title: str = field(repr=False)
    path: Path = field(repr=False)
    """The resolved file, which passed every check."""

    document: RawDocument
    """Always editable."""


def load_editable_documents(settings: Settings) -> list[EditableDocument]:
    """Every editable document: the active one, then each folder by name."""
    found = (_load(*candidate) for candidate in _candidates(settings))
    return [document for document in found if document is not None]


def load_editable_document(settings: Settings, key: str) -> EditableDocument | None:
    """The document with ``key``, or ``None`` if there is no editable one.

    ``key`` is only compared with the keys of listed files. No path is built from
    it, so a key that points anywhere else finds nothing.
    """
    for candidate in _candidates(settings):
        if candidate[0] == key:
            return _load(*candidate)
    return None


def _candidates(settings: Settings) -> Iterator[tuple[str, Path, Path]]:
    """The key, path and repo root of every name that could be a document."""
    try:
        repo_root = find_repo_root()
        root = settings.private_dir.resolve()
        if check_private_dir(root, repo_root) is not None:
            return  # The reason names a folder, so it is dropped.
    except OSError, RuntimeError:
        return  # A check that can't be made must not count as safe.

    systems = root / _SYSTEMS
    if not _is_real(systems, repo_root):
        return
    for prefix in _FOLDERS:
        folder = systems / prefix
        if not _is_real(folder, repo_root):
            continue
        try:
            with os.scandir(folder) as entries:
                names = sorted(entry.name for entry in entries)
        except OSError:
            continue
        # The active document goes first. Its name is matched as the file system
        # matches it, so ``Active-System.md`` is it only where case is ignored.
        if not prefix:
            names.sort(key=lambda name: os.path.normcase(name) != _ACTIVE_SYSTEM)
        for name in names:
            if name.startswith(".") or not name.lower().endswith(_SUFFIXES):
                continue
            try:
                name.encode()
            except UnicodeEncodeError:
                continue  # Its key could be neither stored nor shown.
            key = prefix + name
            if not prefix and name.casefold() == _ACTIVE_SYSTEM:
                if os.path.normcase(name) != _ACTIVE_SYSTEM:
                    continue  # The chat reads it neither way.
                key = _ACTIVE_SYSTEM
            yield key, folder / name, repo_root


def _is_real(path: Path, repo_root: Path) -> bool:
    """Whether ``path`` is safe and is what it says: no link leads elsewhere."""
    try:
        if os.path.isjunction(path):  # On Windows, checked in its own right.
            return False
        resolved = path.resolve()
        return os.path.normcase(resolved) == os.path.normcase(path) and (
            check_private_dir(resolved, repo_root) is None
        )
    except OSError, RuntimeError:
        return False


def _load(key: str, path: Path, repo_root: Path) -> EditableDocument | None:
    if not _is_real(path, repo_root):
        return None
    try:
        # Never open a pipe or a device: it could block.
        if not stat.S_ISREG(os.stat(path).st_mode):
            return None
        with open(path, "rb") as file:
            data = file.read(MAX_DOCUMENT_BYTES + 1)
    except OSError:
        return None
    if len(data) > MAX_DOCUMENT_BYTES or b"\0" in data:
        return None
    document = read_document(data)
    if not document.editable:
        return None
    if key == _ACTIVE_SYSTEM:
        title = DOCUMENT_NAME
    else:
        title = system_title(path.name, [line.text for line in document.lines])
    return EditableDocument(key, title, path, document)
