"""Guards: what ``miles.ai`` may import.

From MILES, only ``miles.config``, ``miles.privatefiles``, ``miles.db``,
``miles.activity`` and ``miles.ai`` itself. Never ``fastapi``, ``starlette`` or
``webview``. A new service package copies this file; ``miles.activity`` is the
only sibling it may import. Only ``miles/ai/client.py`` imports ``anthropic``, and
nothing under ``src`` imports ``httpx`` or ``httpx2``.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SRC, imported_names

AI_PACKAGE = SRC / "miles" / "ai"
ALLOWED_MILES = (
    "miles.config",
    "miles.privatefiles",
    "miles.db",
    "miles.activity",
    "miles.ai",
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


def test_ai_imports_only_the_lower_layers_and_itself_from_miles() -> None:
    assert sorted(AI_PACKAGE.rglob("*.py"))
    assert _offenders(AI_PACKAGE, SRC) == []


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
    ],
)
def test_guard_reports_a_forbidden_import(tmp_path: Path, source: str) -> None:
    package = tmp_path / "miles" / "ai"
    package.mkdir(parents=True)
    (package / "_tmp.py").write_text(source + "\n", encoding="utf-8")
    offenders = _offenders(package, tmp_path)
    assert len(offenders) == 1
    assert offenders[0].startswith("miles/ai/_tmp.py: ")


def test_guard_allows_the_lower_layers_activity_and_itself(tmp_path: Path) -> None:
    package = tmp_path / "miles" / "ai"
    package.mkdir(parents=True)
    (package / "_tmp.py").write_text(
        "from miles.config import Settings\n"
        "from miles.privatefiles import check_private_dir\n"
        "from miles.db import MilesModel\n"
        "from miles.activity.entries import add_entry\n"
        "from miles.ai import pricing\n"
        "from . import pricing\n"
        "from decimal import Decimal\n",
        encoding="utf-8",
    )
    assert _offenders(package, tmp_path) == []


def test_importing_ai_loads_no_http_window_or_higher_layer() -> None:
    code = (
        "import sys, miles.ai, miles.ai.client, miles.ai.documents\n"
        "import miles.ai.pricing, miles.ai.service\n"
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


SDK_OWNER = "miles/ai/client.py"


def _sdk_importers(root: Path, banned: tuple[str, ...]) -> list[str]:
    return [
        path.relative_to(root).as_posix()
        for path in sorted((root / "miles").rglob("*.py"))
        if any(name.split(".")[0] in banned for name in imported_names(path, root))
    ]


def test_only_the_client_imports_anthropic() -> None:
    assert _sdk_importers(SRC, ("anthropic",)) == [SDK_OWNER]


def test_nothing_under_src_imports_an_http_client_library() -> None:
    assert _sdk_importers(SRC, ("httpx", "httpx2")) == []


@pytest.mark.parametrize(
    "source",
    [
        "import anthropic",
        "from anthropic import Anthropic",
        "def f():\n    import anthropic.types",
    ],
)
def test_sdk_guard_reports_another_importer(tmp_path: Path, source: str) -> None:
    other = tmp_path / "miles" / "api" / "_tmp.py"
    other.parent.mkdir(parents=True)
    other.write_text(source + "\n", encoding="utf-8")
    assert _sdk_importers(tmp_path, ("anthropic",)) == ["miles/api/_tmp.py"]
