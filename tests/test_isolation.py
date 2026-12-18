"""O10: the autouse fixture keeps tests away from the real ``.env`` and ``private/``."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from miles import config
from miles.config import load_settings

# Bound at collection time, before the autouse fixture patches the module.
_ORIGINAL_DEFAULT_ENV_FILE = config.default_env_file

REPO_ROOT = Path(__file__).resolve().parent.parent
PRIVATE_DIR = REPO_ROOT / "private"


_OUTER_VARIABLES = {
    "MILES_PORT": "9999",
    "MILES_ANTHROPIC_API_KEY": "sk-ant-invented-outer-000",
    "ANTHROPIC_API_KEY": "sk-ant-invented-000",
    "ANTHROPIC_BASE_URL": "http://127.0.0.1:9",
    "ANTHROPIC_LOG": "debug",
}


@pytest.fixture(scope="module", autouse=True)
def _outer_variables() -> Iterator[None]:
    """Simulate variables set in the developer's shell before the test.

    ``monkeypatch`` can't be used at module scope, so each variable's previous
    value is saved and put back by hand.
    """
    previous = {name: os.environ.get(name) for name in _OUTER_VARIABLES}
    os.environ.update(_OUTER_VARIABLES)
    yield
    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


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


def test_outer_anthropic_variables_are_not_visible() -> None:
    names = [name for name in os.environ if name.upper().startswith("ANTHROPIC_")]
    assert names == []


def test_outer_anthropic_key_is_not_taken_as_the_miles_key() -> None:
    assert load_settings().anthropic_api_key is None


def test_outer_miles_key_never_gives_a_test_app_a_claude_client(
    app: FastAPI, client: TestClient
) -> None:
    assert load_settings().anthropic_api_key is None
    assert app.state.ai_service.has_client is False


def test_unpatched_default_env_file_points_at_repo_root() -> None:
    assert _ORIGINAL_DEFAULT_ENV_FILE() == REPO_ROOT / ".env"


def test_settings_fixture_is_outside_private(settings, tmp_path: Path) -> None:
    assert settings.db_path == tmp_path / "miles.db"
    assert not settings.db_path.is_relative_to(PRIVATE_DIR)
    assert settings.private_dir == tmp_path / "private"
    assert not settings.private_dir.is_relative_to(PRIVATE_DIR)
