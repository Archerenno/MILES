"""Guards: what ``miles.systems`` may import, and who reaches its tables.

``miles.systems`` imports, from MILES, only ``miles.config``, ``miles.db``,
``miles.privatefiles`` and itself, and never ``fastapi``, ``starlette`` or
``webview``. ``miles.api`` never imports the systems tables.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SRC, imported_names

SYSTEMS_PACKAGE = SRC / "miles" / "systems"
API_PACKAGE = SRC / "miles" / "api"
ALLOWED_MILES = ("miles.config", "miles.db", "miles.privatefiles", "miles.systems")
FORBIDDEN_OUTSIDE = ("fastapi", "starlette", "webview")
# The second is the registry, which would hand the module out too.
TABLES = ("miles.db.systems", "miles.db.models.systems")


def _within(name: str, modules: tuple[str, ...]) -> bool:
    return any(name == module or name.startswith(f"{module}.") for module in modules)


def _is_allowed(name: str) -> bool:
    top = name.split(".")[0]
    if top != "miles":
        return top not in FORBIDDEN_OUTSIDE
    return _within(name, ALLOWED_MILES)


def _offenders(package: Path, root: Path) -> list[str]:
    return [
        f"{path.relative_to(root).as_posix()}: {name}"
        for path in sorted(package.rglob("*.py"))
        for name in imported_names(path, root)
        if not _is_allowed(name)
    ]


def _table_imports(package: Path, root: Path) -> list[str]:
    return [
        f"{path.relative_to(root).as_posix()}: {name}"
        for path in sorted(package.rglob("*.py"))
        for name in imported_names(path, root)
        if _within(name, TABLES)
    ]


def _write(tmp_path: Path, package: str, source: str) -> Path:
    folder = tmp_path / "miles" / package
    folder.mkdir(parents=True)
    (folder / "_tmp.py").write_text(source + "\n", encoding="utf-8")
    return folder


def test_systems_imports_only_the_lower_layers_and_itself_from_miles() -> None:
    assert sorted(SYSTEMS_PACKAGE.rglob("*.py"))
    assert _offenders(SYSTEMS_PACKAGE, SRC) == []


@pytest.mark.parametrize(
    "source",
    [
        "import fastapi",
        "from fastapi import APIRouter",
        "import starlette.requests",
        "import webview",
        "import miles.api",
        "from miles.api import errors",
        "from miles.activity.recorder import record",
        "from miles.timer import rules",
        "from ..api import deps",
        "def f():\n    import fastapi",
        "import miles",
    ],
)
def test_guard_reports_a_forbidden_import(tmp_path: Path, source: str) -> None:
    package = _write(tmp_path, "systems", source)
    offenders = _offenders(package, tmp_path)
    assert len(offenders) == 1
    assert offenders[0].startswith("miles/systems/_tmp.py: ")


def test_nothing_in_the_api_imports_the_systems_tables() -> None:
    assert sorted(API_PACKAGE.rglob("*.py"))
    assert _table_imports(API_PACKAGE, SRC) == []


@pytest.mark.parametrize(
    "source",
    [
        "import miles.db.systems",
        "from miles.db import systems",
        "from miles.db.systems import System",
        "from miles.db.models import systems",
        "from ..db.systems import System",
        "def f():\n    from miles.db import systems",
    ],
)
def test_table_guard_reports_an_import(tmp_path: Path, source: str) -> None:
    package = _write(tmp_path, "api", source)
    assert len(_table_imports(package, tmp_path)) == 1


def test_importing_the_service_loads_no_http_window_or_higher_layer() -> None:
    code = (
        "import sys, miles.systems.service\n"
        "banned = ('fastapi', 'starlette', 'miles.api', 'miles.cli',\n"
        "          'miles.server', 'miles.desktop', 'webview')\n"
        "loaded = [m for m in sys.modules\n"
        "          if any(m == b or m.startswith(b + '.') for b in banned)]\n"
        "assert not loaded, loaded\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
