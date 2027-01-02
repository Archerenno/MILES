"""Guard: what ``miles.tasks`` may import.

From MILES, only ``miles.config``, ``miles.db``, ``miles.activity`` and
``miles.tasks`` itself. Never ``fastapi``, ``starlette`` or ``webview``. Copied
from ``tests/test_ai_imports.py``.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SRC, imported_names

TASKS_PACKAGE = SRC / "miles" / "tasks"
ALLOWED_MILES = ("miles.config", "miles.db", "miles.activity", "miles.tasks")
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


def test_tasks_imports_only_the_lower_layers_and_itself_from_miles() -> None:
    assert sorted(TASKS_PACKAGE.rglob("*.py"))
    assert _offenders(TASKS_PACKAGE, SRC) == []


@pytest.mark.parametrize(
    "source",
    [
        "import fastapi",
        "from fastapi import APIRouter",
        "import starlette.requests",
        "import webview",
        "import miles.api",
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
        "import miles.ai",
        "from miles.ai import pricing",
        "from ..ai import pricing",
        "from miles import ai",
        "from miles.calendar import localtime",
        "from miles.timer import runs",
        "from miles.privatefiles import check_private_dir",
    ],
)
def test_guard_reports_a_forbidden_import(tmp_path: Path, source: str) -> None:
    package = tmp_path / "miles" / "tasks"
    package.mkdir(parents=True)
    (package / "_tmp.py").write_text(source + "\n", encoding="utf-8")
    offenders = _offenders(package, tmp_path)
    assert len(offenders) == 1
    assert offenders[0].startswith("miles/tasks/_tmp.py: ")


def test_guard_allows_the_lower_layers_activity_and_itself(tmp_path: Path) -> None:
    package = tmp_path / "miles" / "tasks"
    package.mkdir(parents=True)
    (package / "_tmp.py").write_text(
        "from miles.config import Settings\n"
        "from miles.db import MilesModel\n"
        "from miles.activity.entries import add_entry\n"
        "from miles.tasks import clock\n"
        "from . import clock\n"
        "from datetime import date\n",
        encoding="utf-8",
    )
    assert _offenders(package, tmp_path) == []


def test_importing_tasks_loads_no_http_window_or_higher_layer() -> None:
    code = (
        "import sys, miles.tasks, miles.tasks.clock, miles.tasks.runtime\n"
        "import miles.tasks.errors, miles.tasks.ordering, miles.tasks.service\n"
        "import miles.tasks.catchup, miles.tasks.checklists\n"
        "banned = ('fastapi', 'starlette', 'miles.api', 'miles.cli',\n"
        "          'miles.server', 'miles.desktop', 'webview', 'miles.ai',\n"
        "          'miles.calendar', 'miles.timer')\n"
        "loaded = [m for m in sys.modules\n"
        "          if any(m == b or m.startswith(b + '.') for b in banned)]\n"
        "assert not loaded, loaded\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
