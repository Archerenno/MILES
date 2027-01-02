"""Guards: what ``miles.api`` may import, and no work done at import time."""

import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SRC, imported_names

API_PACKAGE = SRC / "miles" / "api"


def _run(code: str, *args: str) -> None:
    result = subprocess.run(
        [sys.executable, "-c", code, *args], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def test_health_works_without_webview_or_a_higher_layer(tmp_path: Path) -> None:
    code = """
import sys
from pathlib import Path

import pytest

sys.modules["webview"] = None  # any "import webview" now fails

from fastapi.testclient import TestClient

from miles.api import create_app
from miles.config import Settings

settings = Settings(db_path=Path(sys.argv[1]), private_dir=Path(sys.argv[2]))
with TestClient(create_app(settings), base_url="http://127.0.0.1") as client:
    assert client.get("/api/health").status_code == 200

loaded = [
    m
    for m in sys.modules
    if m in ("miles.desktop", "miles.cli", "miles.server")
    or m.startswith(("miles.desktop.", "miles.cli.", "webview."))
]
assert not loaded, loaded
"""
    _run(code, str(tmp_path / "miles.db"), str(tmp_path / "private"))


def _is_allowed(name: str) -> bool:
    if name.split(".")[0] != "miles" or name in ("miles", "miles.__version__"):
        return True
    return any(
        name == allowed or name.startswith(f"{allowed}.")
        for allowed in (
            "miles.config",
            "miles.db",
            "miles.activity",
            "miles.ai",
            "miles.backup",
            "miles.calendar",
            "miles.feedback",
            "miles.garmin",
            "miles.systems",
            "miles.tasks",
            "miles.timer",
            "miles.api",
        )
    )


def test_api_imports_only_config_db_and_service_packages_from_miles() -> None:
    paths = sorted(API_PACKAGE.rglob("*.py"))
    assert paths
    offenders = [
        f"{path.relative_to(SRC)}: {name}"
        for path in paths
        for name in imported_names(path)
        if not _is_allowed(name)
    ]
    assert offenders == []


def test_importing_the_api_builds_no_settings_and_no_app() -> None:
    _run("""
import fastapi

import miles.config


def refuse(*args, **kwargs):
    raise AssertionError("built at import time")


miles.config.load_settings = refuse
miles.config.Settings.__init__ = refuse
fastapi.FastAPI.__init__ = refuse

import miles.api
import miles.api.router
""")


@pytest.mark.parametrize(
    ("name", "allowed"),
    [
        ("miles.activity", True),
        ("miles.activity.entries.add_entry", True),
        ("miles.ai", True),
        ("miles.ai.pricing.cost", True),
        ("miles.backup", True),
        ("miles.backup.errors.Failure", True),
        ("miles.calendar", True),
        ("miles.calendar.model.ProviderError", True),
        ("miles.feedback.notes.save_note", True),
        ("miles.feedbackx", False),
        ("miles.garmin", True),
        ("miles.garmin.model.GarminError", True),
        ("miles.systems", True),
        ("miles.systems.service.create_system", True),
        ("miles.systemsx", False),
        ("miles.tasks", True),
        ("miles.tasks.clock.Clock", True),
        ("miles.timer", True),
        ("miles.timer.runs.start", True),
        ("miles.config.Settings", True),
        ("miles.db.session", True),
        ("miles.__version__", True),
        ("miles.cli", False),
        ("miles.server", False),
        ("miles.desktop", False),
        ("miles.extract", False),
        ("miles.aim", False),
        ("miles.activityx", False),
        ("miles.backupx", False),
        ("miles.calendarx", False),
        ("miles.garminx", False),
        ("miles.tasksx", False),
        ("miles.timerx", False),
    ],
)
def test_api_import_rule(name: str, allowed: bool) -> None:
    assert _is_allowed(name) is allowed
