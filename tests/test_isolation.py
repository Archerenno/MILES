"""O10: the autouse fixture keeps tests away from the real ``.env`` and ``private/``."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from miles import config
from miles.config import load_settings

# Bound at collection time, before the autouse fixture patches the module.
_ORIGINAL_DEFAULT_ENV_FILE = config.default_env_file

REPO_ROOT = Path(__file__).resolve().parent.parent
PRIVATE_DIR = REPO_ROOT / "private"


@pytest.fixture(scope="module", autouse=True)
def _outer_miles_port() -> Iterator[None]:
    """Simulate a ``MILES_PORT`` set in the developer's shell before the test."""
    previous = os.environ.get("MILES_PORT")
    os.environ["MILES_PORT"] = "9999"
    yield
    if previous is None:
        del os.environ["MILES_PORT"]
    else:
        os.environ["MILES_PORT"] = previous


def test_no_argument_load_settings_stays_in_tmp_path(tmp_path: Path) -> None:
    settings = load_settings()
    assert settings.db_path.is_relative_to(tmp_path)
    assert not settings.db_path.is_relative_to(PRIVATE_DIR)
    assert settings.private_dir.is_relative_to(tmp_path)
    assert not settings.private_dir.is_relative_to(PRIVATE_DIR)


def test_default_env_file_is_disabled() -> None:
    assert config.default_env_file() is None


def test_outer_miles_port_is_not_visible() -> None:
    assert "MILES_PORT" not in os.environ
    assert load_settings().port == 8765


def test_unpatched_default_env_file_points_at_repo_root() -> None:
    assert _ORIGINAL_DEFAULT_ENV_FILE() == REPO_ROOT / ".env"


def test_settings_fixture_is_outside_private(settings, tmp_path: Path) -> None:
    assert settings.db_path == tmp_path / "miles.db"
    assert not settings.db_path.is_relative_to(PRIVATE_DIR)
    assert settings.private_dir == tmp_path / "private"
    assert not settings.private_dir.is_relative_to(PRIVATE_DIR)
