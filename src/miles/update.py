"""The offer to update MILES, made when it is started from a shortcut.

The UI build records the commit it was made from. If ``main`` on GitHub has since
changed something the running app uses, the owner is asked whether to update.
Nothing here may stop MILES from opening: any doubt means no question.
"""

import os
import subprocess
from pathlib import Path

from miles import win32

BUILD_COMMIT = Path("frontend", "dist", "build-commit.txt")
"""Written by the UI build (``frontend/vite.config.ts``), from the repo root."""

SCRIPT = Path(__file__).with_name("update.ps1")

FETCH_TIMEOUT = 5.0
"""How long a slow connection may hold up a start, in seconds."""

_LATEST = "refs/remotes/origin/main"
_APP_PATHS = (
    "src",
    "frontend",
    "package.json",
    "pyproject.toml",
    "uv.lock",
    ".python-version",
    ".node-version",
    ":(exclude)frontend/src/**/*.test.*",
)
"""What the running app is made of. A change to anything else isn't worth asking."""


def offer(root: Path, minimised: bool) -> bool:
    """Ask about a newer version, if there is one. True if the update has started.

    The caller must then exit, because the update waits for this process to end.
    """
    if not is_available(root):
        return False
    question = (
        "A newer version of MILES is available. Update now?\n\n"
        "Yes: update in a terminal window, then open MILES.\n"
        "No: open the version you have."
    )
    # An automatic start must not catch a key meant for another window.
    if not win32.ask(question, in_front=not minimised):
        return False
    _start(root, minimised)
    return True


def is_available(root: Path) -> bool:
    """Whether ``main`` on GitHub has app changes that this build doesn't.

    False if that can't be told, or if this checkout can't simply be pulled: it is
    on another branch, or has commits of its own.
    """
    try:
        if _git(root, "symbolic-ref", "--short", "HEAD").stdout.strip() != "main":
            return False
        fetch = _git(root, "fetch", "--quiet", "origin", "main", timeout=FETCH_TIMEOUT)
        if fetch.returncode != 0:
            return False
        if _git(root, "merge-base", "--is-ancestor", "HEAD", _LATEST).returncode != 0:
            return False
        # The build can be older than the code, after a pull without a rebuild.
        return _differs(root, "HEAD") or _differs(root, _built_from(root))
    except OSError, ValueError, subprocess.SubprocessError:
        return False


def _built_from(root: Path) -> str | None:
    try:
        return (root / BUILD_COMMIT).read_text(encoding="ascii").strip() or None
    except FileNotFoundError:
        return None


def _differs(root: Path, commit: str | None) -> bool:
    if commit is None:
        return True  # No build, or one from before builds were recorded.
    diff = _git(root, "diff", "--quiet", commit, _LATEST, "--", *_APP_PATHS)
    return diff.returncode == 1  # Anything higher is an error.


def _git(
    root: Path, *arguments: str, timeout: float = 5.0
) -> subprocess.CompletedProcess[str]:
    # A fetch gets no pipes: its helper process could hold one open after the
    # timeout, and the wait for it would then have no limit.
    output = subprocess.DEVNULL if arguments[0] == "fetch" else subprocess.PIPE
    return subprocess.run(
        ["git", *arguments],
        cwd=root,
        # Never a sign-in prompt.
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
        stdin=subprocess.DEVNULL,
        stdout=output,
        stderr=subprocess.DEVNULL,
        encoding="utf-8",
        timeout=timeout,
        # pythonw has no console, so git would open one.
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _start(root: Path, minimised: bool) -> None:
    powershell = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")).joinpath(
        "System32", "WindowsPowerShell", "v1.0", "powershell.exe"
    )
    command = [str(powershell), "-NoProfile", "-ExecutionPolicy", "Bypass"]
    command += ["-File", str(SCRIPT), str(root), str(os.getpid())]
    if minimised:
        command.append("-Minimised")
    # As in miles.shortcuts: PowerShell 7's module path breaks Windows PowerShell.
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    subprocess.Popen(
        command,
        cwd=root,
        env=env,
        creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
    )
