"""The work folder, ``<private_dir>/backup-work/``, where plain data is kept.

A backup run uses its own subfolder, ``run/``. Other folders there may belong to
another process that is running at the same time, so they are left alone.
"""

import contextlib
import os
import shutil
from pathlib import Path

from miles.backup.archive import WORK_DIR_NAME
from miles.privatefiles import check_private_dir

RUN_DIR_NAME = "run"


def long_path(path: Path) -> Path:
    """``path``, which is absolute, in the form Windows allows to be long.

    Long path support may be off, and staging adds to the length of every
    private file's path. Elsewhere ``path`` is returned as it is.
    """
    return Path(_extended(str(path))) if os.name == "nt" else path


def _extended(path: str) -> str:
    if path.startswith("\\\\?\\"):
        return path
    if path.startswith("\\\\"):  # A network share.
        return "\\\\?\\UNC\\" + path[2:]
    return "\\\\?\\" + path


def _is_link(path: Path) -> bool:
    return path.is_symlink() or os.path.isjunction(path)


def is_work_folder_safe(work: Path) -> bool:
    """Whether ``work`` is missing or a real folder, not a link or a file.

    An error while looking counts as unsafe.
    """
    try:
        os.lstat(work)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return os.path.isdir(work) and not _is_link(work)


def clear_work_folder(private_dir: Path, repo_root: Path) -> bool:
    """Remove what a backup run leaves in the work folder, even a killed one.

    That is the run's subfolder, and any file or link directly in the work
    folder. No link is followed. Nothing is touched if the private folder or the
    work folder is unsafe. Returns whether everything that should go is gone.
    """
    try:
        root = private_dir.resolve()
        if check_private_dir(root, repo_root) is not None:
            return False
        work = long_path(root / WORK_DIR_NAME)
        if not is_work_folder_safe(work):
            return False
        with os.scandir(work) as scan:
            entries = list(scan)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    cleared = True
    for entry in entries:
        try:
            path = Path(entry.path)
            if _is_link(path):
                # Removes the link itself. A junction counts as a folder.
                os.rmdir(path) if os.path.isjunction(path) else path.unlink()
            elif not entry.is_dir(follow_symlinks=False):
                path.unlink()
            elif os.path.normcase(entry.name) == RUN_DIR_NAME:
                shutil.rmtree(path)
        except OSError:
            cleared = False
    return cleared


def make_run_folder(private_dir: Path) -> Path:
    """Make and return the run's subfolder. ``private_dir`` is already checked.

    The work folder has been cleared, so the subfolder must not exist yet.
    ``OSError`` propagates.
    """
    work = private_dir / WORK_DIR_NAME
    with contextlib.suppress(FileExistsError):
        work.mkdir()
    run = work / RUN_DIR_NAME
    run.mkdir()
    return run
