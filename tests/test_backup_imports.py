"""Guards: what ``miles.backup`` may import.

From MILES, only ``miles.config``, ``miles.privatefiles``, ``miles.db``,
``miles.activity`` and ``miles.backup`` itself. Never ``fastapi``, ``starlette``
or ``webview``. Only ``miles/backup/encryption.py`` imports ``cryptography``.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SRC, imported_names

BACKUP_PACKAGE = SRC / "miles" / "backup"
ALLOWED_MILES = (
    "miles.config",
    "miles.privatefiles",
    "miles.db",
    "miles.activity",
    "miles.backup",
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


def test_backup_imports_only_the_lower_layers_and_itself_from_miles() -> None:
    assert sorted(BACKUP_PACKAGE.rglob("*.py"))
    assert _offenders(BACKUP_PACKAGE, SRC) == []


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
        "from miles.desktop import run",
        "import miles.notify",
        "from miles.calendar import due",
        "from miles.ai import pricing",
        "from .. import api",
        "from ..api import deps",
        "def f():\n    import fastapi",
        "import miles",
        "from miles import __version__",
    ],
)
def test_guard_reports_a_forbidden_import(tmp_path: Path, source: str) -> None:
    package = tmp_path / "miles" / "backup"
    package.mkdir(parents=True)
    (package / "_tmp.py").write_text(source + "\n", encoding="utf-8")
    offenders = _offenders(package, tmp_path)
    assert len(offenders) == 1
    assert offenders[0].startswith("miles/backup/_tmp.py: ")


def test_guard_allows_the_lower_layers_activity_and_itself(tmp_path: Path) -> None:
    package = tmp_path / "miles" / "backup"
    package.mkdir(parents=True)
    (package / "_tmp.py").write_text(
        "from miles.config import Settings\n"
        "from miles.privatefiles import check_private_dir\n"
        "from miles.db import MilesModel\n"
        "from miles.activity.entries import add_entry\n"
        "from miles.backup import errors\n"
        "from . import errors\n"
        "import tarfile\n",
        encoding="utf-8",
    )
    assert _offenders(package, tmp_path) == []


def test_importing_backup_loads_no_http_window_or_higher_layer() -> None:
    code = (
        "import sys, miles.backup, miles.backup.encryption, miles.backup.errors\n"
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


def _cryptography_importers(root: Path) -> list[str]:
    return [
        path.relative_to(root).as_posix()
        for path in sorted((root / "miles").rglob("*.py"))
        if any(
            name.split(".")[0] == "cryptography" for name in imported_names(path, root)
        )
    ]


def test_only_the_encryption_module_imports_cryptography() -> None:
    assert _cryptography_importers(SRC) == ["miles/backup/encryption.py"]


@pytest.mark.parametrize(
    "source",
    [
        "import cryptography",
        "from cryptography.fernet import Fernet",
        "def f():\n    import cryptography.hazmat.primitives",
    ],
)
def test_cryptography_guard_reports_another_importer(
    tmp_path: Path, source: str
) -> None:
    other = tmp_path / "miles" / "backup" / "_tmp.py"
    other.parent.mkdir(parents=True)
    other.write_text(source + "\n", encoding="utf-8")
    assert _cryptography_importers(tmp_path) == ["miles/backup/_tmp.py"]
