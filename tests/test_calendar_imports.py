"""Guards: what ``miles.calendar`` may import.

From MILES, only ``miles.config``, ``miles.privatefiles``, ``miles.db`` and
``miles.calendar`` itself. Never ``fastapi``, ``starlette`` or ``webview``. Which
module of MILES may import each calendar library is pinned too.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SRC, imported_names

CALENDAR_PACKAGE = SRC / "miles" / "calendar"
ALLOWED_MILES = ("miles.config", "miles.privatefiles", "miles.db", "miles.calendar")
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


def test_calendar_imports_only_the_lower_layers_and_itself_from_miles() -> None:
    assert sorted(CALENDAR_PACKAGE.rglob("*.py"))
    assert _offenders(CALENDAR_PACKAGE, SRC) == []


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
        "from miles.activity.recorder import record",
        "from miles.ai import pricing",
        "from .. import api",
        "from ..api import deps",
        "def f():\n    import fastapi",
        "import miles",
        "from miles import __version__",
    ],
)
def test_guard_reports_a_forbidden_import(tmp_path: Path, source: str) -> None:
    package = tmp_path / "miles" / "calendar"
    package.mkdir(parents=True)
    (package / "_tmp.py").write_text(source + "\n", encoding="utf-8")
    offenders = _offenders(package, tmp_path)
    assert len(offenders) == 1
    assert offenders[0].startswith("miles/calendar/_tmp.py: ")


def test_guard_allows_the_lower_layers_and_itself(tmp_path: Path) -> None:
    package = tmp_path / "miles" / "calendar"
    package.mkdir(parents=True)
    (package / "_tmp.py").write_text(
        "from miles.config import Settings\n"
        "from miles.privatefiles import check_private_dir\n"
        "from miles.db import MilesModel\n"
        "from miles.calendar import model\n"
        "from . import model\n"
        "import calendar\n",
        encoding="utf-8",
    )
    assert _offenders(package, tmp_path) == []


def test_importing_calendar_loads_no_window_library_or_higher_layer() -> None:
    code = (
        "import sys, miles.calendar, miles.calendar.localtime\n"
        "import miles.calendar.model, miles.calendar.text\n"
        "import miles.calendar.sources, miles.calendar.google.mapping\n"
        "banned = ('fastapi', 'starlette', 'miles.api', 'miles.cli',\n"
        "          'miles.server', 'miles.desktop', 'webview', 'google',\n"
        "          'google_auth_oauthlib', 'caldav', 'icalendar',\n"
        "          'recurring_ical_events')\n"
        "loaded = [m for m in sys.modules\n"
        "          if any(m == b or m.startswith(b + '.') for b in banned)]\n"
        "assert not loaded, loaded\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def test_the_google_mapping_imports_no_google_library() -> None:
    path = CALENDAR_PACKAGE / "google" / "mapping.py"
    assert [
        name
        for name in imported_names(path, SRC)
        if _is_library(name.split(".")[0], "google*")
    ] == []


# The modules allowed to import each calendar library. ``google*``
# covers every top-level name that starts with "google".
LIBRARY_OWNERS: dict[str, list[str]] = {
    "google*": ["miles/calendar/google/provider.py"],
    "google_auth_oauthlib": ["miles/calendar/google/provider.py"],
    "caldav": [],
    "icalendar": ["miles/calendar/icloud/parse.py"],
    "recurring_ical_events": ["miles/calendar/icloud/parse.py"],
}


def _is_library(top: str, library: str) -> bool:
    if library.endswith("*"):
        return top.startswith(library.removesuffix("*"))
    return top == library


def _library_importers(root: Path, library: str) -> list[str]:
    return [
        path.relative_to(root).as_posix()
        for path in sorted((root / "miles").rglob("*.py"))
        if any(
            _is_library(name.split(".")[0], library)
            for name in imported_names(path, root)
        )
    ]


@pytest.mark.parametrize(("library", "owners"), LIBRARY_OWNERS.items())
def test_only_the_named_modules_import_a_calendar_library(
    library: str, owners: list[str]
) -> None:
    assert _library_importers(SRC, library) == owners


@pytest.mark.parametrize(
    ("library", "source"),
    [
        ("google*", "import google.auth"),
        ("google*", "from google.oauth2.credentials import Credentials"),
        ("google*", "import googleapiclient.discovery"),
        ("google_auth_oauthlib", "from google_auth_oauthlib.flow import Flow"),
        ("caldav", "def f():\n    import caldav"),
        ("icalendar", "from icalendar import Calendar"),
        ("recurring_ical_events", "import recurring_ical_events"),
    ],
)
def test_library_guard_reports_an_importer(
    tmp_path: Path, library: str, source: str
) -> None:
    other = tmp_path / "miles" / "api" / "_tmp.py"
    other.parent.mkdir(parents=True)
    other.write_text(source + "\n", encoding="utf-8")
    assert _library_importers(tmp_path, library) == ["miles/api/_tmp.py"]
