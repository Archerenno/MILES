"""Tests for ``miles.config`` (synthetic values only)."""

import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from miles.config import Settings, check_private_dir, find_repo_root, load_settings

REPO_ROOT = Path(__file__).resolve().parent.parent
FAKE_KEY = "sk-ant-invented-000"


def _write_env(path: Path, lines: list[str]) -> Path:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_settings_has_exactly_expected_fields() -> None:
    assert set(Settings.model_fields) == {
        "db_path",
        "private_dir",
        "port",
        "anthropic_api_key",
        "ai_monthly_cap_nzd",
        "ai_hard_stop",
        "ai_nzd_per_usd",
    }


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
    values = _parse_env_template(example)
    assert set(values) == {
        "MILES_DB_PATH",
        "MILES_PRIVATE_DIR",
        "MILES_PORT",
        "MILES_ANTHROPIC_API_KEY",
        "MILES_AI_MONTHLY_CAP_NZD",
        "MILES_AI_HARD_STOP",
        "MILES_AI_NZD_PER_USD",
    }
    assert values["MILES_ANTHROPIC_API_KEY"] == ""

    monkeypatch.delenv("MILES_DB_PATH")
    monkeypatch.delenv("MILES_PRIVATE_DIR")
    from_example = load_settings(env_file=example)
    defaults = load_settings(env_file=None)
    assert from_example == defaults


def test_ai_defaults() -> None:
    settings = load_settings()
    assert settings.anthropic_api_key is None
    assert settings.ai_monthly_cap_nzd == Decimal("30")
    assert settings.ai_hard_stop is False
    assert settings.ai_nzd_per_usd == Decimal("1.80")


@pytest.mark.parametrize("blank", ["", "   ", "\t"])
def test_blank_key_in_environment_is_no_key(
    monkeypatch: pytest.MonkeyPatch, blank: str
) -> None:
    defaults = load_settings()
    monkeypatch.setenv("MILES_ANTHROPIC_API_KEY", blank)
    settings = load_settings()
    assert settings.anthropic_api_key is None
    assert settings == defaults


@pytest.mark.parametrize(
    "line", ["MILES_ANTHROPIC_API_KEY=", 'MILES_ANTHROPIC_API_KEY="  "']
)
def test_blank_key_in_env_file_is_no_key(tmp_path: Path, line: str) -> None:
    env_file = _write_env(tmp_path / ".env", [line])
    settings = load_settings(env_file=env_file)
    assert settings.anthropic_api_key is None
    assert settings == load_settings(env_file=None)


def test_key_is_kept_as_a_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MILES_ANTHROPIC_API_KEY", FAKE_KEY)
    settings = load_settings()
    assert settings.anthropic_api_key is not None
    assert settings.anthropic_api_key.get_secret_value() == FAKE_KEY
    assert FAKE_KEY not in repr(settings)
    assert FAKE_KEY not in str(settings)


def test_environment_key_overrides_env_file_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_file = _write_env(
        tmp_path / ".env", ["MILES_ANTHROPIC_API_KEY=sk-ant-invented-111"]
    )
    monkeypatch.setenv("MILES_ANTHROPIC_API_KEY", FAKE_KEY)
    settings = load_settings(env_file=env_file)
    assert settings.anthropic_api_key is not None
    assert settings.anthropic_api_key.get_secret_value() == FAKE_KEY


@pytest.mark.parametrize("field", ["ai_monthly_cap_nzd", "ai_nzd_per_usd"])
@pytest.mark.parametrize("value", ["0", "-1", "-0.01", "NaN", "Infinity", "", "lots"])
def test_bad_cap_or_rate_is_rejected_without_showing_the_key(
    monkeypatch: pytest.MonkeyPatch, field: str, value: str
) -> None:
    monkeypatch.setenv("MILES_ANTHROPIC_API_KEY", FAKE_KEY)
    monkeypatch.setenv(f"MILES_{field.upper()}", value)
    with pytest.raises(ValidationError) as caught:
        load_settings()
    errors = caught.value.errors()
    assert [error["loc"] for error in errors] == [(field,)]
    assert FAKE_KEY not in str(caught.value)
    assert FAKE_KEY not in repr(errors)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ai_monthly_cap_nzd", "0.01"),
        ("ai_monthly_cap_nzd", "45.50"),
        ("ai_nzd_per_usd", "1.65"),
    ],
)
def test_cap_and_rate_are_exact_decimals(
    monkeypatch: pytest.MonkeyPatch, field: str, value: str
) -> None:
    monkeypatch.setenv(f"MILES_{field.upper()}", value)
    loaded = getattr(load_settings(), field)
    assert isinstance(loaded, Decimal)
    assert loaded == Decimal(value)


def test_hard_stop_can_be_turned_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MILES_AI_HARD_STOP", "true")
    assert load_settings().ai_hard_stop is True


def test_hard_stop_that_is_not_a_boolean_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MILES_AI_HARD_STOP", "maybe")
    with pytest.raises(ValidationError):
        load_settings()


def test_check_private_dir_walks_past_a_path_under_a_file(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "private").write_bytes(b"not a folder")
    (repo / "data").write_bytes(b"not a folder")
    assert check_private_dir(repo / "private" / "systems" / "x.md", repo) is None
    assert check_private_dir(repo / "data" / "systems" / "x.md", repo) is not None
