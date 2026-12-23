"""Guards: what ``miles.activity`` may import, and no work done at import time.

From MILES, only ``miles.config``, ``miles.privatefiles``, ``miles.db`` and
``miles.activity`` itself. Every other service package may import this one, so it
imports none of them. Never ``fastapi``, ``starlette`` or ``webview``.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SRC, imported_names

ACTIVITY_PACKAGE = SRC / "miles" / "activity"
ALLOWED_MILES = ("miles.config", "miles.privatefiles", "miles.db", "miles.activity")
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


def test_activity_imports_only_the_lower_layers_and_itself_from_miles() -> None:
    assert sorted(ACTIVITY_PACKAGE.rglob("*.py"))
    assert _offenders(ACTIVITY_PACKAGE, SRC) == []


@pytest.mark.parametrize(
    "source",
    [
        "import fastapi",
        "from fastapi import APIRouter",
        "import starlette.requests",
        "import webview",
        "from miles.ai import pricing",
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
    ],
)
def test_guard_reports_a_forbidden_import(tmp_path: Path, source: str) -> None:
    package = tmp_path / "miles" / "activity"
    package.mkdir(parents=True)
    (package / "_tmp.py").write_text(source + "\n", encoding="utf-8")
    offenders = _offenders(package, tmp_path)
    assert len(offenders) == 1
    assert offenders[0].startswith("miles/activity/_tmp.py: ")


def test_guard_allows_the_lower_layers_and_itself(tmp_path: Path) -> None:
    package = tmp_path / "miles" / "activity"
    package.mkdir(parents=True)
    (package / "_tmp.py").write_text(
        "from miles.config import Settings\n"
        "from miles.privatefiles import check_private_dir\n"
        "from miles.db import MilesModel\n"
        "from miles.activity import errors\n"
        "from . import errors\n"
        "from datetime import date\n",
        encoding="utf-8",
    )
    assert _offenders(package, tmp_path) == []


def test_importing_activity_builds_nothing_and_loads_no_higher_layer() -> None:
    code = """
import importlib
import pkgutil
import sys

import sqlalchemy

import miles.config


def refuse(*args, **kwargs):
    raise AssertionError("built at import time")


miles.config.load_settings = refuse
miles.config.Settings.__init__ = refuse
sqlalchemy.create_engine = refuse

import miles.activity

names = {m.name for m in pkgutil.iter_modules(miles.activity.__path__)}
assert {"entries", "errors", "localday"} <= names, names
for name in names:
    importlib.import_module(f"miles.activity.{name}")

banned = ("fastapi", "starlette", "miles.ai", "miles.api", "miles.cli",
          "miles.server", "miles.desktop", "webview")
loaded = [m for m in sys.modules
          if any(m == b or m.startswith(b + ".") for b in banned)]
assert not loaded, loaded
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
