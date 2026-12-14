"""Tests for ``miles.config`` (synthetic values only)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from miles.config import Settings, find_repo_root, load_settings

REPO_ROOT = Path(__file__).resolve().parent.parent


def _write_env(path: Path, lines: list[str]) -> Path:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_settings_has_exactly_expected_fields() -> None:
    assert set(Settings.model_fields) == {"db_path", "private_dir", "port"}


def test_find_repo_root_is_directory_holding_pyproject() -> None:
    root = find_repo_root()
    assert root == REPO_ROOT
    assert (root / "pyproject.toml").is_file()


def test_defaults_without_env_file_or_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MILES_DB_PATH")
    monkeypatch.delenv("MILES_PRIVATE_DIR")
    settings = load_settings(env_file=None)
    assert settings.port == 8765
    assert settings.db_path == find_repo_root() / "private" / "miles.db"
    assert settings.private_dir == find_repo_root() / "private"


def test_environment_sets_db_path_and_port(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    target = tmp_path / "elsewhere" / "other.db"
    monkeypatch.setenv("MILES_DB_PATH", str(target))
    monkeypatch.setenv("MILES_PORT", "9123")
    settings = load_settings(env_file=None)
    assert settings.db_path == target
    assert settings.port == 9123


def test_env_file_values_used_when_environment_unset(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("MILES_DB_PATH")
    target = tmp_path / "from-dotenv.db"
    env_file = _write_env(
        tmp_path / ".env", [f"MILES_DB_PATH={target}", "MILES_PORT=9001"]
    )
    settings = load_settings(env_file=env_file)
    assert settings.db_path == target
    assert settings.port == 9001


def test_environment_overrides_env_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_file = _write_env(tmp_path / ".env", ["MILES_PORT=9001"])
    monkeypatch.setenv("MILES_PORT", "9002")
    assert load_settings(env_file=env_file).port == 9002


def test_missing_env_file_loads_defaults(tmp_path: Path) -> None:
    settings = load_settings(env_file=tmp_path / "does-not-exist.env")
    assert settings.port == 8765
    assert settings.db_path == tmp_path / "miles.db"


def test_relative_db_path_from_environment_resolves_against_repo_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MILES_DB_PATH", str(Path("data") / "x.db"))
    settings = load_settings(env_file=None)
    assert settings.db_path == find_repo_root() / "data" / "x.db"
    assert settings.db_path.is_absolute()


def test_relative_db_path_from_env_file_resolves_against_repo_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MILES_DB_PATH")
    env_file = _write_env(tmp_path / ".env", ["MILES_DB_PATH=data/y.db"])
    settings = load_settings(env_file=env_file)
    assert settings.db_path == find_repo_root() / "data" / "y.db"


def test_relative_db_path_init_argument_resolves_against_repo_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    assert Settings(db_path=Path("z.db")).db_path == find_repo_root() / "z.db"


def test_absolute_db_path_kept_unchanged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    target = tmp_path / "abs" / "kept.db"
    monkeypatch.setenv("MILES_DB_PATH", str(target))
    assert load_settings(env_file=None).db_path == target


def test_relative_private_dir_from_environment_resolves_against_repo_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MILES_PRIVATE_DIR", str(Path("data") / "exports"))
    settings = load_settings(env_file=None)
    assert settings.private_dir == find_repo_root() / "data" / "exports"
    assert settings.private_dir.is_absolute()


def test_relative_private_dir_from_env_file_resolves_against_repo_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MILES_PRIVATE_DIR")
    env_file = _write_env(tmp_path / ".env", ["MILES_PRIVATE_DIR=data/exports"])
    settings = load_settings(env_file=env_file)
    assert settings.private_dir == find_repo_root() / "data" / "exports"


def test_relative_private_dir_init_argument_resolves_against_repo_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    settings = Settings(private_dir=Path("exports"))
    assert settings.private_dir == find_repo_root() / "exports"


def test_absolute_private_dir_kept_unchanged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    target = tmp_path / "abs" / "exports"
    monkeypatch.setenv("MILES_PRIVATE_DIR", str(target))
    assert load_settings(env_file=None).private_dir == target


def test_db_path_does_not_follow_private_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("MILES_DB_PATH")
    monkeypatch.setenv("MILES_PRIVATE_DIR", str(tmp_path / "exports"))
    settings = load_settings(env_file=None)
    assert settings.db_path == find_repo_root() / "private" / "miles.db"


def test_loading_settings_does_not_create_private_dir() -> None:
    assert not load_settings().private_dir.exists()


def test_unrelated_keys_in_env_file_are_ignored(tmp_path: Path) -> None:
    env_file = _write_env(
        tmp_path / ".env",
        ["SOME_OTHER_KEY=synthetic", "MILES_NOT_A_FIELD=synthetic", "MILES_PORT=9003"],
    )
    settings = load_settings(env_file=env_file)
    assert settings.port == 9003


def test_import_reads_nothing_and_load_validates(tmp_path: Path) -> None:
    env = {"MILES_PORT": "not-a-number"}
    for key in ("SYSTEMROOT", "PATH"):  # needed for Python to start on Windows
        if key in os.environ:
            env[key] = os.environ[key]
    result = subprocess.run(
        [sys.executable, "-c", "import miles.config"],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_invalid_port_raises_validation_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MILES_PORT", "not-a-number")
    with pytest.raises(ValidationError):
        load_settings()


@pytest.mark.parametrize("port", ["0", "-1", "65536"])
def test_port_outside_the_range_is_rejected(
    monkeypatch: pytest.MonkeyPatch, port: str
) -> None:
    monkeypatch.setenv("MILES_PORT", port)
    with pytest.raises(ValidationError):
        load_settings()


@pytest.mark.parametrize("port", ["1", "65535"])
def test_port_at_either_end_of_the_range_is_accepted(
    monkeypatch: pytest.MonkeyPatch, port: str
) -> None:
    monkeypatch.setenv("MILES_PORT", port)
    assert load_settings().port == int(port)


def _parse_env_template(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    return values


def test_env_example_matches_settings_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    example = REPO_ROOT / ".env.example"
    assert set(_parse_env_template(example)) == {
        "MILES_DB_PATH",
        "MILES_PRIVATE_DIR",
        "MILES_PORT",
    }

    monkeypatch.delenv("MILES_DB_PATH")
    monkeypatch.delenv("MILES_PRIVATE_DIR")
    from_example = load_settings(env_file=example)
    defaults = load_settings(env_file=None)
    assert from_example == defaults
