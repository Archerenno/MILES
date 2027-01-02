"""Guards: what ``miles.voice`` may import, and when its Windows adapter loads.

From MILES, only ``miles.config``, ``miles.privatefiles`` and ``miles.voice``
itself. The adapter module alone may also import ``miles.win32``. Never
``fastapi``, ``starlette`` or ``webview``.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SRC, imported_names

VOICE_PACKAGE = SRC / "miles" / "voice"
ADAPTER = "miles/voice/windows.py"
ALLOWED_MILES = ("miles.config", "miles.privatefiles", "miles.voice")
FORBIDDEN_OUTSIDE = ("fastapi", "starlette", "webview")


def _is_allowed(name: str, module: str) -> bool:
    top = name.split(".")[0]
    if top != "miles":
        return top not in FORBIDDEN_OUTSIDE
    allowed = ALLOWED_MILES + (("miles.win32",) if module == ADAPTER else ())
    return any(name == one or name.startswith(f"{one}.") for one in allowed)


def _offenders(package: Path, root: Path) -> list[str]:
    return [
        f"{module}: {name}"
        for path in sorted(package.rglob("*.py"))
        for module in [path.relative_to(root).as_posix()]
        for name in imported_names(path, root)
        if not _is_allowed(name, module)
    ]


def _write(root: Path, filename: str, source: str) -> Path:
    package = root / "miles" / "voice"
    package.mkdir(parents=True)
    (package / filename).write_text(source + "\n", encoding="utf-8")
    return package


def test_voice_imports_only_what_it_may() -> None:
    assert (SRC / ADAPTER).is_file()
    assert _offenders(VOICE_PACKAGE, SRC) == []


@pytest.mark.parametrize(
    "source",
    [
        "import fastapi",
        "from fastapi import APIRouter",
        "import starlette.requests",
        "import webview",
        "import miles.api",
        "from miles.ai import ask",
        "from miles.calendar import service",
        "from miles.db import MilesModel",
        "from miles.desktop import run",
        "from miles import win32",
        "import miles.win32",
        "from .. import win32",
        "def f():\n    from miles import win32",
        "import miles",
    ],
)
def test_guard_reports_a_forbidden_import(tmp_path: Path, source: str) -> None:
    offenders = _offenders(_write(tmp_path, "_tmp.py", source), tmp_path)
    assert len(offenders) == 1
    assert offenders[0].startswith("miles/voice/_tmp.py: ")


def test_guard_lets_only_the_adapter_import_win32(tmp_path: Path) -> None:
    package = _write(tmp_path, "windows.py", "from miles import win32")
    assert _offenders(package, tmp_path) == []


def test_win32_imports_nothing_from_miles() -> None:
    assert [
        name
        for path in sorted((SRC / "miles" / "win32").rglob("*.py"))
        for name in imported_names(path)
        if name.split(".")[0] == "miles" and not name.startswith("miles.win32.")
    ] == []


def _run(code: str) -> None:
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("platform", "voice", "loaded"),
    [
        ("win32", True, True),
        ("win32", False, False),
        ("linux", True, False),
        ("darwin", True, False),
    ],
)
def test_the_adapter_and_win32_load_only_on_windows_with_voice_on(
    platform: str, voice: bool, loaded: bool
) -> None:
    # A process of its own, so that nothing else has imported them. The platform
    # is changed after the imports, which read it.
    _run(
        "import sys\n"
        "from miles.config import Settings\n"
        "from miles.voice.factory import build_ports\n"
        "assert 'miles.voice.windows' not in sys.modules\n"
        "assert 'miles.win32' not in sys.modules\n"
        f"sys.platform = {platform!r}\n"
        f"build_ports(Settings(voice={voice}))\n"
        f"assert ('miles.voice.windows' in sys.modules) is {loaded}\n"
        "assert 'fastapi' not in sys.modules\n"
        + ("" if loaded else "assert 'miles.win32' not in sys.modules\n")
    )
