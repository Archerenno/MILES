"""MILES settings.

One settings object, :class:`Settings`, built explicitly by :func:`load_settings`
and passed to whatever needs it. Importing this module reads nothing: no
environment variables, no ``.env`` file, no filesystem.

Sources, highest precedence first:

1. arguments passed to ``Settings(...)``;
2. environment variables prefixed ``MILES_`` (e.g. ``MILES_DB_PATH``);
3. the ``.env`` file (the repo root's by default, or the path given to
   :func:`load_settings`); a missing file is not an error;
4. field defaults.

A relative ``db_path`` or ``private_dir`` is resolved against the repo root (the
nearest ancestor of this package holding ``pyproject.toml``), never the current
directory. A blank one is refused, since it would mean the repo root itself.
``backup_dir`` is different: blank means unset, and a relative one is left as
it is, for the code that uses it to refuse.

The Claude API key, the iCloud username, the iCloud app-specific password, the
backup passphrase and the Garmin API key are held as pydantic secrets, so printing
the settings never shows them, and a blank or whitespace-only value counts as
unset.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum, StrEnum
from pathlib import Path

from pydantic import Field, SecretStr, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE_NAME = ".env"


class _Unset(Enum):
    UNSET = "UNSET"


UNSET = _Unset.UNSET


class BackupSetup(StrEnum):
    """Whether the settings turn backups on."""

    ON = "on"
    """The folder and the passphrase are both set."""

    OFF = "off"
    """Neither is set."""

    INCOMPLETE = "incomplete"
    """Only one of them is set."""


_MODIFIERS = ("ctrl", "alt", "shift", "win")
_KEYS = frozenset(
    (*"abcdefghijklmnopqrstuvwxyz0123456789", "space")
    + tuple(f"f{number}" for number in range(1, 25))
)


@dataclass(frozen=True)
class VoiceKey:
    """The talk key, as parsed from ``MILES_VOICE_KEY``."""

    modifiers: frozenset[str]
    """Some of ``ctrl``, ``alt``, ``shift`` and ``win``."""

    key: str
    """A letter, a digit, ``space`` or ``f1`` to ``f24``."""

    copilot: bool = False
    """The Copilot key, which sends Left Shift + Windows + F23."""


def parse_voice_key(text: str) -> VoiceKey:
    """Parse ``copilot``, or modifiers and one key joined by ``+``.

    At least one modifier must be ``ctrl``, ``alt`` or ``win``, so that the
    talk key can't take over ordinary typing. Case and spaces around the parts
    don't matter. Raises ``ValueError`` for anything else.
    """
    value = text.strip().lower()
    if value == "copilot":
        return VoiceKey(frozenset({"shift", "win"}), "f23", copilot=True)
    *modifiers, key = (part.strip() for part in value.split("+"))
    if (
        key not in _KEYS
        or len(set(modifiers)) != len(modifiers)
        or not set(modifiers) <= set(_MODIFIERS)
        or not set(modifiers) - {"shift"}
    ):
        raise ValueError(f"not a talk key: {text!r}")
    return VoiceKey(frozenset(modifiers), key)


def find_repo_root() -> Path:
    """Return the nearest ancestor of this package that holds ``pyproject.toml``.

    Raises ``RuntimeError`` if there is none (MILES is not running from a
    source checkout).
    """
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").is_file():
            return parent
    raise RuntimeError(
        "MILES must run from a source checkout: no pyproject.toml found "
        f"above {Path(__file__).resolve().parent}"
    )


def default_env_file() -> Path | None:
    """Return the repo root's ``.env`` path, whether or not the file exists."""
    return find_repo_root() / ENV_FILE_NAME


class Settings(BaseSettings):
    """MILES settings. Build with :func:`load_settings` to include ``.env``.

    A bare ``Settings(...)`` reads the environment but never a ``.env`` file.
    """

    model_config = SettingsConfigDict(
        env_prefix="MILES_", env_file=None, extra="ignore"
    )

    db_path: Path = Field(default=Path("private/miles.db"), validate_default=True)
    """SQLite database file (``MILES_DB_PATH``). Always absolute once built."""

    private_dir: Path = Field(default=Path("private"), validate_default=True)
    """Folder for personal data: exports and staging (``MILES_PRIVATE_DIR``).

    Always absolute once built.
    """

    port: int = Field(default=8765, ge=1, le=65535)
    """Local port for the MILES HTTP server (``MILES_PORT``)."""

    anthropic_api_key: SecretStr | None = None
    """Claude API key (``MILES_ANTHROPIC_API_KEY``). ``None`` when unset or blank."""

    ai_monthly_cap_nzd: Decimal = Field(default=Decimal("30"), gt=0)
    """Monthly cap for Claude calls, NZ dollars (``MILES_AI_MONTHLY_CAP_NZD``)."""

    ai_hard_stop: bool = False
    """Refuse every Claude call once the cap is reached (``MILES_AI_HARD_STOP``)."""

    ai_nzd_per_usd: Decimal = Field(default=Decimal("1.90"), gt=0)
    """Fixed NZ dollars per US dollar, for costing calls (``MILES_AI_NZD_PER_USD``)."""

    icloud_username: SecretStr | None = None
    """Apple ID email (``MILES_ICLOUD_USERNAME``). ``None`` when unset or blank."""

    icloud_app_password: SecretStr | None = None
    """iCloud app-specific password (``MILES_ICLOUD_APP_PASSWORD``).

    ``None`` when unset or blank.
    """

    backup_dir: Path | None = None
    """Folder the encrypted backups go to (``MILES_BACKUP_DIR``).

    ``None`` when unset or blank. Kept as given, so it can be relative.
    """

    backup_passphrase: SecretStr | None = None
    """Passphrase the backups are encrypted with (``MILES_BACKUP_PASSPHRASE``).

    ``None`` when unset or blank.
    """

    backup_keep_daily: int = Field(default=7, ge=1)
    """Daily backups to keep (``MILES_BACKUP_KEEP_DAILY``)."""

    backup_keep_weekly: int = Field(default=4, ge=0)
    """Weekly backups to keep (``MILES_BACKUP_KEEP_WEEKLY``)."""

    backup_keep_monthly: int = Field(default=6, ge=0)
    """Monthly backups to keep (``MILES_BACKUP_KEEP_MONTHLY``)."""

    voice: bool = False
    """Turn on the talk key, speech and notifications (``MILES_VOICE``)."""

    voice_key: str = "copilot"
    """The key that starts and stops a recording (``MILES_VOICE_KEY``).

    Read it with :func:`parse_voice_key`.
    """

    garmin_api_key: SecretStr | None = None
    """Garmin Personal API key (``MILES_GARMIN_API_KEY``).

    ``None`` when unset or blank.
    """

    garmin_key_expires: date | None = None
    """Day the Garmin key expires (``MILES_GARMIN_KEY_EXPIRES``), as YYYY-MM-DD.

    Optional. ``None`` when unset or blank.
    """

    @property
    def backup_setup(self) -> BackupSetup:
        """Whether backups are on, off or incomplete."""
        given = (self.backup_dir is not None, self.backup_passphrase is not None)
        if all(given):
            return BackupSetup.ON
        return BackupSetup.INCOMPLETE if any(given) else BackupSetup.OFF

    @field_validator(
        "anthropic_api_key",
        "icloud_username",
        "icloud_app_password",
        "backup_dir",
        "backup_passphrase",
        "garmin_api_key",
        "garmin_key_expires",
        mode="before",
    )
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("voice_key")
    @classmethod
    def _refuse_bad_voice_key(cls, value: str) -> str:
        try:
            parse_voice_key(value)
        except ValueError:
            raise PydanticCustomError(
                "bad_voice_key",
                "MILES_VOICE_KEY must be copilot, or ctrl, alt or win (shift can "
                "be added) and one key (a letter, a digit, space or f1 to f24), "
                "such as ctrl+alt+space.",
            ) from None
        return value

    @field_validator("db_path", "private_dir", mode="before")
    @classmethod
    def _refuse_blank_path(cls, value: object, info: ValidationInfo) -> object:
        # Before parsing: Path("") is Path("."), which would mean the repo root.
        if isinstance(value, str) and not value.strip():
            raise PydanticCustomError(
                "blank_path",
                "{variable} is empty or blank. Give it a path, or remove it to use "
                "the default.",
                {"variable": f"MILES_{info.field_name.upper()}"},
            )
        return value

    @field_validator("db_path", "private_dir", mode="after")
    @classmethod
    def _resolve_against_repo_root(cls, value: Path) -> Path:
        # Join only; no Path.resolve(), so nothing on disk is touched.
        if value.is_absolute():
            return value
        return find_repo_root() / value


def load_settings(env_file: Path | None | _Unset = UNSET) -> Settings:
    """Build :class:`Settings` from the environment plus an optional ``.env``.

    ``env_file`` omitted: the repo root's ``.env`` (via :func:`default_env_file`).
    ``None``: no ``.env`` file. A path: that file. A file that does not exist is
    skipped. Raises pydantic's ``ValidationError`` on an invalid value.
    """
    if env_file is UNSET:
        env_file = default_env_file()
    return Settings(_env_file=env_file)
