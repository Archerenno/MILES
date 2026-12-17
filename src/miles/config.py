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
directory.

The Claude API key is held as a pydantic secret, so printing the settings never
shows it, and a blank or whitespace-only key counts as no key.

:func:`check_private_dir` says whether a private folder is safe to use; every
reader or writer of ``private_dir`` calls it, and it touches the disk only when
called.
"""

import os
from decimal import Decimal
from enum import Enum
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE_NAME = ".env"


class _Unset(Enum):
    UNSET = "UNSET"


UNSET = _Unset.UNSET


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


IGNORED_FOLDER = "private"
"""The folder name ``.gitignore`` keeps out of the repo."""


def check_private_dir(private_dir: Path, repo_root: Path) -> str | None:
    """Return why ``private_dir`` is unsafe, or ``None`` if it is fine.

    Inside this public repo, only a folder that ``.gitignore`` covers may hold
    personal files. ``private_dir`` must already be resolved; it need not exist.

    The repo root is recognised on disk, not by its text, because Windows has
    several spellings of one path, such as network and extended-length paths.
    Raises ``OSError`` if that comparison fails, which must not count as safe.
    """
    repo_root.stat()  # A missing root would look like a missing ancestor below.
    for ancestor in (private_dir, *private_dir.parents):
        try:
            if os.path.samefile(ancestor, repo_root):
                break
        except FileNotFoundError, NotADirectoryError:
            # Missing, or under a file (POSIX raises ENOTDIR there).
            continue
    else:
        return None
    if IGNORED_FOLDER in private_dir.relative_to(ancestor).parts:
        return None
    return (
        f"private folder {private_dir} is inside the repository but not under a "
        f'folder named "{IGNORED_FOLDER}"; nothing was read or written'
    )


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

    ai_nzd_per_usd: Decimal = Field(default=Decimal("1.80"), gt=0)
    """Fixed NZ dollars per US dollar, for costing calls (``MILES_AI_NZD_PER_USD``)."""

    @field_validator("anthropic_api_key", mode="before")
    @classmethod
    def _blank_key_is_no_key(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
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
