"""Guards: what ``miles.garmin`` may import, and who may import it.

From MILES, only ``miles.config``, ``miles.db`` and ``miles.garmin`` itself.
Never ``fastapi``, ``starlette`` or ``webview``. Only ``miles.garmin.provider``
imports ``requests``. No ``miles.ai`` module and no chat route imports
``miles.garmin``, so that run data isn't sent to Claude.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SRC, imported_names

GARMIN_PACKAGE = SRC / "miles" / "garmin"
ALLOWED_MILES = ("miles.config", "miles.db", "miles.garmin")
FORBIDDEN_OUTSIDE = ("fastapi", "starlette", "webview")


def _within(name: str, package: str) -> bool:
    return name == package or name.startswith(f"{package}.")


def _is_allowed(name: str) -> bool:
    top = name.split(".")[0]
    if top != "miles":
        return top not in FORBIDDEN_OUTSIDE
    return any(_within(name, allowed) for allowed in ALLOWED_MILES)


def _offenders(package: Path, root: Path) -> list[str]:
    return [
        f"{path.relative_to(root).as_posix()}: {name}"
        for path in sorted(package.rglob("*.py"))
        for name in imported_names(path, root)
        if not _is_allowed(name)
    ]


def _requests_importers(root: Path) -> list[str]:
    return [
        path.relative_to(root).as_posix()
        for path in sorted((root / "miles" / "garmin").rglob("*.py"))
        if any(_within(name, "requests") for name in imported_names(path, root))
    ]


def _chat_side_importers(root: Path) -> list[str]:
    paths = sorted((root / "miles" / "ai").rglob("*.py"))
    paths.append(root / "miles" / "api" / "chat.py")
    return [
        path.relative_to(root).as_posix()
        for path in paths
        if path.exists()
        and any(_within(name, "miles.garmin") for name in imported_names(path, root))
    ]


def _plant(root: Path, where: str, source: str) -> None:
    path = root / where
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source + "\n", encoding="utf-8")


def test_garmin_imports_only_the_lower_layers_and_itself_from_miles() -> None:
    assert sorted(GARMIN_PACKAGE.rglob("*.py"))
    assert _offenders(GARMIN_PACKAGE, SRC) == []


@pytest.mark.parametrize(
    "source",
    [
        "import fastapi",
        "from fastapi import APIRouter",
        "import starlette.requests",
        "import webview",
        "import miles.api",
        "from miles.api import deps",
        "from miles import cli",
        "import miles.server",
        "from miles.desktop import run",
        "from miles.privatefiles import check_private_dir",
        "from miles.activity.recorder import record",
        "from miles.ai import pricing",
        "from miles.calendar.model import ProviderError",
        "from miles.timer import runs",
        "from ..calendar import model",
        "def f():\n    import fastapi",
        "import miles",
        "from miles import __version__",
    ],
)
def test_guard_reports_a_forbidden_import(tmp_path: Path, source: str) -> None:
    _plant(tmp_path, "miles/garmin/_tmp.py", source)
    offenders = _offenders(tmp_path / "miles" / "garmin", tmp_path)
    assert len(offenders) == 1
    assert offenders[0].startswith("miles/garmin/_tmp.py: ")


def test_guard_allows_the_lower_layers_and_itself(tmp_path: Path) -> None:
    _plant(
        tmp_path,
        "miles/garmin/_tmp.py",
        "from miles.config import Settings\n"
        "from miles.db import MilesModel\n"
        "from miles.garmin import model\n"
        "from . import model\n"
        "import datetime",
    )
    assert _offenders(tmp_path / "miles" / "garmin", tmp_path) == []


def test_only_the_provider_imports_requests() -> None:
    assert _requests_importers(SRC) == ["miles/garmin/provider.py"]


@pytest.mark.parametrize(
    "source",
    [
        "import requests",
        "from requests import Session",
        "import requests.adapters",
        "def f():\n    import requests",
    ],
)
def test_requests_guard_reports_an_importer(tmp_path: Path, source: str) -> None:
    _plant(tmp_path, "miles/garmin/_tmp.py", source)
    assert _requests_importers(tmp_path) == ["miles/garmin/_tmp.py"]


def test_neither_ai_nor_chat_imports_garmin() -> None:
    assert sorted((SRC / "miles" / "ai").rglob("*.py"))
    assert (SRC / "miles" / "api" / "chat.py").is_file()
    assert _chat_side_importers(SRC) == []


@pytest.mark.parametrize(
    ("where", "source"),
    [
        ("miles/ai/_tmp.py", "import miles.garmin"),
        ("miles/ai/deep/_tmp.py", "from miles.garmin.model import PulledRun"),
        ("miles/ai/_tmp.py", "def f():\n    from miles import garmin"),
        ("miles/ai/_tmp.py", "from ..garmin import model"),
        ("miles/api/chat.py", "from miles.garmin.model import PulledRun"),
        ("miles/api/chat.py", "from .. import garmin"),
    ],
)
def test_chat_side_guard_reports_an_importer(
    tmp_path: Path, where: str, source: str
) -> None:
    _plant(tmp_path, where, source)
    assert _chat_side_importers(tmp_path) == [where]


def test_importing_garmin_loads_no_network_library_or_higher_layer() -> None:
    code = (
        "import sys, miles.garmin, miles.garmin.model\n"
        "banned = ('fastapi', 'starlette', 'miles.api', 'miles.cli',\n"
        "          'miles.server', 'miles.desktop', 'webview', 'requests',\n"
        "          'miles.calendar', 'miles.timer', 'miles.ai')\n"
        "loaded = [m for m in sys.modules\n"
        "          if any(m == b or m.startswith(b + '.') for b in banned)]\n"
        "assert not loaded, loaded\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
