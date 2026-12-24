"""Guards: what ``miles.timer`` may import.

From MILES, only ``miles.config``, ``miles.privatefiles``, ``miles.db``,
``miles.activity`` and ``miles.timer`` itself. Never ``fastapi``, ``starlette``
or ``webview``.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SRC, imported_names

TIMER_PACKAGE = SRC / "miles" / "timer"
ALLOWED_MILES = (
    "miles.config",
    "miles.privatefiles",
    "miles.db",
    "miles.activity",
    "miles.timer",
)
FORBIDDEN_OUTSIDE = ("fastapi", "starlette", "webview")


def _is_allowed(name: str) -> bool:
    top = name.split(".")[0]
    if top != "miles":
        return top not in FORBIDDEN_OUTSIDE
    return any(
        name == allowed or name.startswith(f"{allowed}.") for allowed in ALLOWED_MILES
    )


def _offenders(package: Path, root: Path) -> list[str]:
    return [
        f"{path.relative_to(root).as_posix()}: {name}"
        for path in sorted(package.rglob("*.py"))
        for name in imported_names(path, root)
        if not _is_allowed(name)
    ]


def test_timer_imports_only_the_lower_layers_and_itself_from_miles() -> None:
    assert sorted(TIMER_PACKAGE.rglob("*.py"))
    assert _offenders(TIMER_PACKAGE, SRC) == []


@pytest.mark.parametrize(
    "source",
    [
        "import fastapi",
        "from fastapi import APIRouter",
        "import starlette.requests",
        "import webview",
        "import miles.api",
        "from miles.ai import pricing",
        "from miles.calendar import localtime",
        "from miles.api import deps",
        "from miles import api",
        "from miles import cli",
        "import miles.server",
        "from miles.extract.__main__ import check_private_dir",
        "from miles.desktop import run",
        "from .. import api",
        "from ..api import deps",
        "def f():\n    import fastapi",
        "import miles",
        "from miles import __version__",
    ],
)
def test_guard_reports_a_forbidden_import(tmp_path: Path, source: str) -> None:
    package = tmp_path / "miles" / "timer"
    package.mkdir(parents=True)
    (package / "_tmp.py").write_text(source + "\n", encoding="utf-8")
    offenders = _offenders(package, tmp_path)
    assert len(offenders) == 1
    assert offenders[0].startswith("miles/timer/_tmp.py: ")


def test_guard_allows_the_lower_layers_activity_and_itself(tmp_path: Path) -> None:
    package = tmp_path / "miles" / "timer"
    package.mkdir(parents=True)
    (package / "_tmp.py").write_text(
        "from miles.config import Settings\n"
        "from miles.privatefiles import check_private_dir\n"
        "from miles.db import MilesModel\n"
        "from miles.activity.entries import add_entry\n"
        "from miles.timer import rules\n"
        "from . import rules\n"
        "from decimal import Decimal\n",
        encoding="utf-8",
    )
    assert _offenders(package, tmp_path) == []


def test_importing_the_timer_loads_no_http_window_or_higher_layer() -> None:
    code = (
        "import sys, miles.timer, miles.timer.errors\n"
        "import miles.timer.rules, miles.timer.runs, miles.timer.days_off\n"
        "import miles.timer.items\n"
        "banned = ('fastapi', 'starlette', 'miles.ai', 'miles.calendar',\n"
        "          'miles.api', 'miles.cli', 'miles.server', 'miles.desktop',\n"
        "          'webview')\n"
        "loaded = [m for m in sys.modules\n"
        "          if any(m == b or m.startswith(b + '.') for b in banned)]\n"
        "assert not loaded, loaded\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
