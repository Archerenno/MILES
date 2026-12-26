"""The Windows shortcuts: one in the Start menu, one that starts MILES at sign-in.

Both are files in the current user's own folders, so no administrator rights are
needed. Nothing here runs unless the owner asks for it.
"""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

MODULE_ARGUMENTS = "-m miles.windowed"
MINIMISED_ARGUMENT = "--minimised"

# Constant text. Every value arrives in an environment variable, so no path can
# be read as part of the script.
_CREATE_SCRIPT = """
$ErrorActionPreference = 'Stop'
$link = (New-Object -ComObject WScript.Shell).CreateShortcut($env:SHORTCUT_PATH)
$link.TargetPath = $env:SHORTCUT_TARGET
$link.Arguments = $env:SHORTCUT_ARGUMENTS
$link.WorkingDirectory = $env:SHORTCUT_FOLDER
$link.IconLocation = $env:SHORTCUT_ICON
$link.Save()
"""


class ShortcutError(RuntimeError):
    """A shortcut could not be made or removed. The message is for the owner."""


@dataclass(frozen=True)
class Shortcut:
    path: Path
    arguments: str


def shortcuts(appdata: Path) -> tuple[Shortcut, Shortcut]:
    """The Start menu shortcut and the automatic start, under ``appdata``."""
    programs = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    return (
        Shortcut(programs / "MILES.lnk", MODULE_ARGUMENTS),
        Shortcut(
            programs / "Startup" / "MILES (start with Windows).lnk",
            f"{MODULE_ARGUMENTS} {MINIMISED_ARGUMENT}",
        ),
    )


def add(appdata: Path, python: Path, folder: Path, icon: Path) -> list[Path]:
    """Create or replace both shortcuts, and give their paths.

    ``python`` is this environment's interpreter; the shortcuts run the
    ``pythonw.exe`` beside it, which opens no terminal. ``folder`` is where they
    start. ``icon`` is the ``.ico`` file they show.
    """
    target = python.with_name("pythonw.exe")
    if not target.is_file():
        raise ShortcutError(f'{target} is missing. Run "npm run setup" first.')
    made = []
    for shortcut in shortcuts(appdata):
        _create(shortcut, target, folder, icon)
        made.append(shortcut.path)
    return made


def _create(shortcut: Shortcut, target: Path, folder: Path, icon: Path) -> None:
    powershell = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")).joinpath(
        "System32", "WindowsPowerShell", "v1.0", "powershell.exe"
    )
    values = {
        "SHORTCUT_PATH": str(shortcut.path),
        "SHORTCUT_TARGET": str(target),
        "SHORTCUT_ARGUMENTS": shortcut.arguments,
        "SHORTCUT_FOLDER": str(folder),
        # "file,index": the first icon in the file, which holds every size.
        "SHORTCUT_ICON": f"{icon},0",
    }
    command = [str(powershell), "-NoProfile", "-NonInteractive", "-Command"]
    # PowerShell 7 puts its own modules first in PSModulePath, and Windows
    # PowerShell then can't load New-Object. Without it, it builds its own.
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    try:
        shortcut.path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [*command, _CREATE_SCRIPT],
            env={**env, **values},
            check=True,
            capture_output=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ShortcutError(
            f"could not create {shortcut.path} ({type(error).__name__})."
        ) from error


def remove(appdata: Path) -> list[Path]:
    """Delete both shortcuts, and give the paths of those that were there.

    Each is tried even if the other can't be deleted.
    """
    removed, failed = [], []
    for shortcut in shortcuts(appdata):
        try:
            shortcut.path.unlink()
        except FileNotFoundError:
            continue
        except OSError as error:
            failed.append(f"{shortcut.path} ({type(error).__name__})")
        else:
            removed.append(shortcut.path)
    if failed:
        raise ShortcutError(f"could not delete {', '.join(failed)}.")
    return removed
