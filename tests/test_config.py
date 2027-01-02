"""Tests for ``miles.config`` (synthetic values only)."""

import os
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from miles.config import BackupSetup, Settings, find_repo_root, load_settings

REPO_ROOT = Path(__file__).resolve().parent.parent
FAKE_KEY = "sk-ant-invented-000"
FAKE_APPLE_ID = "someone@example.invalid"
FAKE_APP_PASSWORD = "abcd-efgh-ijkl-mnop"
FAKE_PASSPHRASE = "invented passphrase, not a real one"
SECRET_FIELDS = [
    "anthropic_api_key",
    "icloud_username",
    "icloud_app_password",
    "backup_passphrase",
    "garmin_api_key",
]
KEEP_FIELDS = [
    ("backup_keep_daily", 7, 1),
    ("backup_keep_weekly", 4, 0),
    ("backup_keep_monthly", 6, 0),
]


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
        "icloud_username",
        "icloud_app_password",
        "backup_dir",
        "backup_passphrase",
        "backup_keep_daily",
        "backup_keep_weekly",
        "backup_keep_monthly",
        "voice",
        "voice_key",
        "garmin_api_key",
        "garmin_key_expires",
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


PATH_FIELDS = ["db_path", "private_dir"]


@pytest.mark.parametrize("field", PATH_FIELDS)
@pytest.mark.parametrize("source", ["environment", "env file", "argument"])
@pytest.mark.parametrize("blank", ["", "   ", "\t"])
def test_empty_or_blank_path_is_refused(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    field: str,
    source: str,
    blank: str,
) -> None:
    variable = f"MILES_{field.upper()}"
    monkeypatch.delenv(variable)
    arguments, env_file = {}, None
    if source == "environment":
        monkeypatch.setenv(variable, blank)
    elif source == "env file":
        env_file = _write_env(tmp_path / ".env", [f'{variable}="{blank}"'])
    else:
        arguments = {field: blank}
    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=env_file, **arguments)
    (error,) = caught.value.errors()
    assert error["loc"] == (field,)
    assert error["msg"] == (
        f"{variable} is empty or blank. Give it a path, or remove it to use the "
        "default."
    )


@pytest.mark.parametrize("field", PATH_FIELDS)
def test_unquoted_empty_env_file_line_is_refused(
    tmp_path: Path, monkeypatch, field
) -> None:
    variable = f"MILES_{field.upper()}"
    monkeypatch.delenv(variable)
    env_file = _write_env(tmp_path / ".env", [f"{variable}="])
    with pytest.raises(ValidationError, match=f"{variable} is empty or blank"):
        load_settings(env_file=env_file)


@pytest.mark.parametrize("field", PATH_FIELDS)
@pytest.mark.parametrize("value", ["data", " data ", "."])
def test_normal_path_is_accepted(
    monkeypatch: pytest.MonkeyPatch, field: str, value: str
) -> None:
    monkeypatch.setenv(f"MILES_{field.upper()}", value)
    assert getattr(load_settings(), field) == find_repo_root() / value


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
        "MILES_ICLOUD_USERNAME",
        "MILES_ICLOUD_APP_PASSWORD",
        "MILES_BACKUP_DIR",
        "MILES_BACKUP_PASSPHRASE",
        "MILES_BACKUP_KEEP_DAILY",
        "MILES_BACKUP_KEEP_WEEKLY",
        "MILES_BACKUP_KEEP_MONTHLY",
        "MILES_VOICE",
        "MILES_VOICE_KEY",
        "MILES_GARMIN_API_KEY",
        "MILES_GARMIN_KEY_EXPIRES",
    }
    assert values["MILES_ANTHROPIC_API_KEY"] == ""
    assert values["MILES_ICLOUD_USERNAME"] == ""
    assert values["MILES_ICLOUD_APP_PASSWORD"] == ""
    assert values["MILES_BACKUP_DIR"] == ""
    assert values["MILES_BACKUP_PASSPHRASE"] == ""
    assert values["MILES_GARMIN_API_KEY"] == ""
    assert values["MILES_GARMIN_KEY_EXPIRES"] == ""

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
    assert settings.ai_nzd_per_usd == Decimal("1.90")


@pytest.mark.parametrize("field", SECRET_FIELDS)
@pytest.mark.parametrize("blank", ["", "   ", "\t"])
def test_blank_secret_in_environment_is_unset(
    monkeypatch: pytest.MonkeyPatch, field: str, blank: str
) -> None:
    defaults = load_settings()
    monkeypatch.setenv(f"MILES_{field.upper()}", blank)
    settings = load_settings()
    assert getattr(settings, field) is None
    assert settings == defaults


@pytest.mark.parametrize("field", SECRET_FIELDS)
@pytest.mark.parametrize("value", ["", '"  "'])
def test_blank_secret_in_env_file_is_unset(
    tmp_path: Path, field: str, value: str
) -> None:
    env_file = _write_env(tmp_path / ".env", [f"MILES_{field.upper()}={value}"])
    settings = load_settings(env_file=env_file)
    assert getattr(settings, field) is None
    assert settings == load_settings(env_file=None)


@pytest.mark.parametrize("field", SECRET_FIELDS)
@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_secret_init_argument_is_unset(field: str, blank: str) -> None:
    assert getattr(Settings(**{field: blank}), field) is None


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


def test_icloud_defaults() -> None:
    settings = load_settings(env_file=None)
    assert settings.icloud_username is None
    assert settings.icloud_app_password is None


def test_icloud_values_are_kept_as_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MILES_ICLOUD_USERNAME", FAKE_APPLE_ID)
    monkeypatch.setenv("MILES_ICLOUD_APP_PASSWORD", FAKE_APP_PASSWORD)
    settings = load_settings()
    assert settings.icloud_username is not None
    assert settings.icloud_username.get_secret_value() == FAKE_APPLE_ID
    assert settings.icloud_app_password is not None
    assert settings.icloud_app_password.get_secret_value() == FAKE_APP_PASSWORD
    for shown in (repr(settings), str(settings)):
        assert FAKE_APPLE_ID not in shown
        assert FAKE_APP_PASSWORD not in shown


@pytest.mark.parametrize("field", SECRET_FIELDS)
def test_secret_is_kept_exactly_as_typed(
    monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    monkeypatch.setenv(f"MILES_{field.upper()}", "  made-up value ")
    assert getattr(load_settings(), field).get_secret_value() == "  made-up value "


@pytest.mark.parametrize("field", ["icloud_username", "icloud_app_password"])
def test_environment_icloud_value_overrides_env_file_value(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, field: str
) -> None:
    variable = f"MILES_{field.upper()}"
    env_file = _write_env(tmp_path / ".env", [f"{variable}=from-dotenv"])
    assert (
        getattr(load_settings(env_file=env_file), field).get_secret_value()
        == "from-dotenv"
    )
    monkeypatch.setenv(variable, "from-environment")
    assert (
        getattr(load_settings(env_file=env_file), field).get_secret_value()
        == "from-environment"
    )


def test_bad_cap_is_rejected_without_showing_the_icloud_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MILES_ICLOUD_USERNAME", FAKE_APPLE_ID)
    monkeypatch.setenv("MILES_ICLOUD_APP_PASSWORD", FAKE_APP_PASSWORD)
    monkeypatch.setenv("MILES_AI_MONTHLY_CAP_NZD", "0")
    with pytest.raises(ValidationError) as caught:
        load_settings()
    errors = caught.value.errors()
    assert [error["loc"] for error in errors] == [("ai_monthly_cap_nzd",)]
    for shown in (str(caught.value), repr(errors)):
        assert FAKE_APPLE_ID not in shown
        assert FAKE_APP_PASSWORD not in shown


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


def test_backups_are_off_by_default_even_with_a_cloud_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for name in ("OneDrive", "ONEDRIVE"):
        monkeypatch.setenv(name, str(tmp_path / "cloud"))
    settings = load_settings()
    assert settings.backup_dir is None
    assert settings.backup_passphrase is None
    assert settings.backup_setup is BackupSetup.OFF


@pytest.mark.parametrize("blank", ["", "   ", "\t"])
def test_blank_backup_dir_is_unset(monkeypatch: pytest.MonkeyPatch, blank: str) -> None:
    monkeypatch.setenv("MILES_BACKUP_DIR", blank)
    assert load_settings().backup_dir is None
    assert Settings(backup_dir=blank).backup_dir is None


@pytest.mark.parametrize("value", ["", '"  "'])
def test_blank_backup_dir_in_env_file_is_unset(tmp_path: Path, value: str) -> None:
    env_file = _write_env(tmp_path / ".env", [f"MILES_BACKUP_DIR={value}"])
    assert load_settings(env_file=env_file).backup_dir is None


def test_an_absolute_backup_dir_is_kept(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("MILES_BACKUP_DIR", str(tmp_path / "backups"))
    assert load_settings().backup_dir == tmp_path / "backups"


@pytest.mark.parametrize("relative", ["backups", "private/backups", "."])
def test_a_relative_backup_dir_is_accepted_and_left_relative(
    monkeypatch: pytest.MonkeyPatch, relative: str
) -> None:
    monkeypatch.setenv("MILES_BACKUP_DIR", relative)
    backup_dir = load_settings().backup_dir
    assert backup_dir == Path(relative)
    assert not backup_dir.is_absolute()


@pytest.mark.parametrize("source", ["environment", "env file"])
def test_passphrase_is_a_secret_kept_exactly_as_typed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, source: str
) -> None:
    typed = f"  {FAKE_PASSPHRASE}  "
    if source == "environment":
        monkeypatch.setenv("MILES_BACKUP_PASSPHRASE", typed)
        settings = load_settings()
    else:
        line = f'MILES_BACKUP_PASSPHRASE="{typed}"'
        settings = load_settings(env_file=_write_env(tmp_path / ".env", [line]))
    assert settings.backup_passphrase is not None
    assert settings.backup_passphrase.get_secret_value() == typed
    for shown in (repr(settings), str(settings), settings.model_dump_json()):
        assert FAKE_PASSPHRASE not in shown


def test_passphrase_is_not_in_the_error_for_another_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MILES_BACKUP_PASSPHRASE", FAKE_PASSPHRASE)
    monkeypatch.setenv("MILES_BACKUP_KEEP_DAILY", "0")
    with pytest.raises(ValidationError) as caught:
        load_settings()
    assert FAKE_PASSPHRASE not in str(caught.value)
    assert FAKE_PASSPHRASE not in repr(caught.value)


@pytest.mark.parametrize(
    ("backup_dir", "passphrase", "expected"),
    [
        ("backups", FAKE_PASSPHRASE, BackupSetup.ON),
        (None, None, BackupSetup.OFF),
        ("backups", None, BackupSetup.INCOMPLETE),
        (None, FAKE_PASSPHRASE, BackupSetup.INCOMPLETE),
        ("backups", "   ", BackupSetup.INCOMPLETE),
        ("   ", FAKE_PASSPHRASE, BackupSetup.INCOMPLETE),
    ],
)
def test_backup_setup(
    backup_dir: str | None, passphrase: str | None, expected: BackupSetup
) -> None:
    settings = Settings(backup_dir=backup_dir, backup_passphrase=passphrase)
    assert settings.backup_setup is expected


@pytest.mark.parametrize(("field", "default", "minimum"), KEEP_FIELDS)
def test_keep_count_default_and_minimum(
    monkeypatch: pytest.MonkeyPatch, field: str, default: int, minimum: int
) -> None:
    assert getattr(load_settings(), field) == default
    monkeypatch.setenv(f"MILES_{field.upper()}", str(minimum))
    assert getattr(load_settings(), field) == minimum
    monkeypatch.setenv(f"MILES_{field.upper()}", str(minimum - 1))
    with pytest.raises(ValidationError):
        load_settings()


FAKE_GARMIN_KEY = "invented-garmin-key-000"


@pytest.mark.parametrize("source", ["environment", "env file"])
def test_garmin_settings_are_read_and_the_key_is_never_shown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, source: str
) -> None:
    lines = {
        "MILES_GARMIN_API_KEY": FAKE_GARMIN_KEY,
        "MILES_GARMIN_KEY_EXPIRES": "2031-05-04",
    }
    env_file = None
    if source == "environment":
        for name, value in lines.items():
            monkeypatch.setenv(name, value)
    else:
        env_file = _write_env(
            tmp_path / ".env", [f"{name}={value}" for name, value in lines.items()]
        )
    settings = load_settings(env_file=env_file)
    assert settings.garmin_api_key is not None
    assert settings.garmin_api_key.get_secret_value() == FAKE_GARMIN_KEY
    assert settings.garmin_key_expires == date(2031, 5, 4)
    for shown in (repr(settings), str(settings), settings.model_dump_json()):
        assert FAKE_GARMIN_KEY not in shown


@pytest.mark.parametrize("blank", ["", "   ", "\t"])
def test_blank_garmin_expiry_is_unset(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, blank: str
) -> None:
    assert Settings(garmin_key_expires=blank).garmin_key_expires is None
    env_file = _write_env(tmp_path / ".env", [f'MILES_GARMIN_KEY_EXPIRES="{blank}"'])
    assert load_settings(env_file=env_file).garmin_key_expires is None
    monkeypatch.setenv("MILES_GARMIN_KEY_EXPIRES", blank)
    assert load_settings().garmin_key_expires is None
