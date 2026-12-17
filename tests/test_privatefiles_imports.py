"""Guard: ``miles.privatefiles`` imports at most ``miles.config`` from ``miles``.

It takes explicit paths, so it never looks up settings or the repo root.
"""

import pytest

from conftest import SRC, imported_names

MODULE = SRC / "miles" / "privatefiles.py"
SETTINGS_NAMES = ("load_settings", "find_repo_root")


def is_offender(name: str) -> bool:
    """Whether importing ``name`` would put ``miles.privatefiles`` above it."""
    parts = name.split(".")
    return parts[0] == "miles" and parts[:2] != ["miles", "config"]


def test_imports_nothing_above_config() -> None:
    assert [name for name in imported_names(MODULE) if is_offender(name)] == []


@pytest.mark.parametrize(
    ("name", "offends"),
    [
        ("miles.db", True),
        ("miles.extract.staging", True),
        ("miles.api", True),
        ("miles.systems", True),
        ("miles.config", False),
        ("miles.config.Settings", False),
        ("os.path", False),
    ],
)
def test_predicate(name: str, offends: bool) -> None:
    assert is_offender(name) is offends


def test_never_looks_up_settings() -> None:
    source = MODULE.read_text(encoding="utf-8")
    assert [name for name in SETTINGS_NAMES if name in source] == []
