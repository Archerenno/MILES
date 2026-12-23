"""The calendar packages (ML-07) are declared, installed and usable.

CI runs this on Linux, which proves them there. Which module may import which
package is a separate matter, for ``tests/test_calendar_imports.py``.
"""

import importlib
import importlib.metadata
import re
import tomllib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


@pytest.mark.parametrize(
    "module",
    [
        "google.auth",
        "google.auth.transport.requests",
        "google.oauth2.credentials",
        "google_auth_oauthlib.flow",
        "caldav",
        "icalendar",
        "recurring_ical_events",
        "tzdata",
    ],
)
def test_module_imports(module: str) -> None:
    importlib.import_module(module)


@pytest.mark.parametrize(("month", "hours"), [(1, 13), (7, 12)])
def test_named_time_zone_resolves(month: int, hours: int) -> None:
    instant = datetime(2026, month, 15, tzinfo=UTC)
    local = instant.astimezone(ZoneInfo("Pacific/Auckland"))
    assert local.utcoffset() == timedelta(hours=hours)


def test_packages_are_declared_directly() -> None:
    """Some would import anyway, because ``caldav`` brings them."""
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
    declared = {re.split(r"[^\w.-]", line)[0] for line in project["dependencies"]}
    assert declared >= {
        "google-auth-oauthlib",
        "google-auth",
        "caldav",
        "icalendar",
        "recurring-ical-events",
        "tzdata",
    }


def test_urllib3_is_not_replaced_by_its_fork() -> None:
    """``urllib3-future`` overwrites it unless ``[tool.uv]`` prevents that."""
    urllib3 = importlib.import_module("urllib3")
    assert urllib3.__version__ == importlib.metadata.version("urllib3")
