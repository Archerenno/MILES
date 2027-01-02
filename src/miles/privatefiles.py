"""Helpers for code that reads or writes files in the private folder.

:func:`check_private_dir` says whether a private folder is safe to use, and
:func:`write_bytes_atomic` replaces a file in one step. Both take explicit
paths: this module never looks up settings or the repo root itself.
"""

import contextlib
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Literal

IGNORED_FOLDER = "private"
"""The folder name ``.gitignore`` keeps out of the repo."""

STORAGE_DIR_NAME = "webview"
"""Folder for WebView2's data, inside the private folder."""

WriteResult = Literal["written", "unchanged", "changed"]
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


def write_bytes_atomic(
    path: Path, data: bytes, *, only_if: Callable[[], bool] | None = None
) -> WriteResult:
    """Write ``data`` to the file ``path``, creating its folder if needed.

    Returns ``"unchanged"``, and writes nothing, if the file already holds the
    same bytes. Otherwise the file is replaced in one step, so a failed write
    leaves the old file intact and no temporary file. ``OSError`` propagates.

    ``only_if`` is asked once the new file is ready, just before the replace. If
    it says no, nothing is replaced and the result is ``"changed"``: for a caller
    that built ``data`` from the old file and must not write over a newer one.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_bytes() == data:
        return "unchanged"
    handle = tempfile.NamedTemporaryFile(
        mode="wb", dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False
    )
    temp = Path(handle.name)
    try:
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if only_if is not None and not only_if():
            temp.unlink()
            return "changed"
        os.replace(temp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            temp.unlink()
        raise
    return "written"
