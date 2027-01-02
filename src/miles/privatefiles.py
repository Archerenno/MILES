"""Helpers for code that reads or writes files in the private folder.

:func:`check_private_dir` says whether a private folder is safe to use,
:func:`write_bytes_atomic` replaces a file in one step and
:func:`create_bytes_atomic` makes a new one. All take explicit
paths: this module never looks up settings or the repo root itself.
"""

import contextlib
import os
import tempfile
from pathlib import Path
from typing import Literal

IGNORED_FOLDER = "private"
"""The folder name ``.gitignore`` keeps out of the repo."""

STORAGE_DIR_NAME = "webview"
"""Folder for WebView2's data, inside the private folder."""

WriteResult = Literal["written", "unchanged"]
"""What :func:`write_bytes_atomic` did."""


def check_private_dir(private_dir: Path, repo_root: Path) -> str | None:
    """Return why ``private_dir`` is unsafe, or ``None`` if it is fine.

    Inside this public repo, only a folder that ``.gitignore`` covers may hold
    personal files. ``private_dir`` must already be resolved; it need not exist.

    The repo root is recognised on disk, not by its text, because Windows has
    several spellings of one path, such as network and extended-length paths.
    Raises ``OSError`` if that comparison fails, which must not count as safe.
    """
    repo_root.stat()  # A missing root would look like a missing ancestor below.
    for ancestor in (private_dir, *private_dir.parents):
        try:
            if os.path.samefile(ancestor, repo_root):
                break
        except FileNotFoundError, NotADirectoryError:
            # Missing, or under a file (POSIX raises ENOTDIR there).
            continue
    else:
        return None
    if IGNORED_FOLDER in private_dir.relative_to(ancestor).parts:
        return None
    return (
        f"private folder {private_dir} is inside the repository but not under a "
        f'folder named "{IGNORED_FOLDER}"; nothing was read or written'
    )


def write_bytes_atomic(path: Path, data: bytes) -> WriteResult:
    """Write ``data`` to the file ``path``, creating its folder if needed.

    Returns ``"unchanged"``, and writes nothing, if the file already holds the
    same bytes. Otherwise the file is replaced in one step, so a failed write
    leaves the old file intact and no temporary file. ``OSError`` propagates.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_bytes() == data:
        return "unchanged"
    temp = _write_temp(path, data)
    try:
        os.replace(temp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            temp.unlink()
        raise
    return "written"


def create_bytes_atomic(path: Path, data: bytes) -> None:
    """Write ``data`` to a new file ``path``, whose folder must exist.

    Raises ``FileExistsError``, changing nothing, if the name is taken. The file
    appears whole or not at all, and no temporary file is left.
    """
    temp = _write_temp(path, data)
    try:
        # Unlike a rename on POSIX, a new link never replaces a file.
        os.link(temp, path)
    finally:
        with contextlib.suppress(OSError):
            temp.unlink()


def _write_temp(path: Path, data: bytes) -> Path:
    """A new, complete file beside ``path`` that holds ``data``."""
    handle = tempfile.NamedTemporaryFile(
        mode="wb", dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False
    )
    temp = Path(handle.name)
    try:
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        with contextlib.suppress(OSError):
            temp.unlink()
        raise
    return temp
