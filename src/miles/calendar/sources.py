"""Whether each calendar source can be used, worked out from settings and files.

No network call and no provider library. Nothing here raises, logs or returns
a value read from the settings or a file: results hold fixed names only.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from miles.calendar.model import Source
from miles.config import Settings, find_repo_root
from miles.privatefiles import check_private_dir

READONLY_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
"""The only Google scope MILES asks for or accepts."""

CLIENT_FILE_NAME = "google_oauth_client.json"
TOKEN_FILE_NAME = "google_token.json"
_SECRETS_FOLDER = "secrets"
_AUTH_PREFIX = "https://accounts.google.com/"
_TOKEN_URI = "https://oauth2.googleapis.com/token"

Reason = Literal["missing", "invalid", "unsafe_private_dir"]


@dataclass(frozen=True)
class SourceConfig:
    """One source. When not configured, ``missing`` names what is needed."""

    configured: bool
    missing: tuple[str, ...] = ()
    reason: Reason | None = None


def client_file_path(private_dir: Path) -> Path:
    """The owner's OAuth client file. MILES only reads it."""
    return private_dir / _SECRETS_FOLDER / CLIENT_FILE_NAME


def token_file_path(private_dir: Path) -> Path:
    """The Google token file, which MILES writes."""
    return private_dir / _SECRETS_FOLDER / TOKEN_FILE_NAME


def check_sources(settings: Settings) -> dict[Source, SourceConfig]:
    """Say which sources are configured."""
    return {"google": _check_google(settings), "icloud": _check_icloud(settings)}


def has_usable_token(settings: Settings) -> bool:
    """Whether there is a token file for exactly :data:`READONLY_SCOPE`.

    It doesn't say that Google still accepts the token.
    """
    path = token_file_path(settings.private_dir)
    if not is_safe_path(settings.private_dir, path):
        return False
    try:
        token = json.loads(path.read_bytes())
        return token["scopes"] == [READONLY_SCOPE]
    except Exception:  # Anything unreadable is no token.
        return False


def _check_icloud(settings: Settings) -> SourceConfig:
    values = {
        "MILES_ICLOUD_USERNAME": settings.icloud_username,
        "MILES_ICLOUD_APP_PASSWORD": settings.icloud_app_password,
    }
    missing = tuple(name for name, value in values.items() if value is None)
    if missing:
        return SourceConfig(False, missing, "missing")
    return SourceConfig(True)


def _check_google(settings: Settings) -> SourceConfig:
    reason = _google_problem(settings)
    if reason is None:
        return SourceConfig(True)
    return SourceConfig(False, (CLIENT_FILE_NAME,), reason)


def _google_problem(settings: Settings) -> Reason | None:
    path = client_file_path(settings.private_dir)
    if not is_safe_path(settings.private_dir, path):
        return "unsafe_private_dir"
    try:
        client = json.loads(path.read_bytes())
        # Google's library prefers "web", so its endpoints would be the ones used.
        if "web" in client:
            return "invalid"
        desktop = client["installed"]
        if (
            desktop["auth_uri"].startswith(_AUTH_PREFIX)
            and desktop["token_uri"] == _TOKEN_URI
        ):
            return None
        return "invalid"
    except FileNotFoundError, NotADirectoryError:
        return "missing"
    except Exception:  # Unreadable, not JSON or the wrong shape; never stops MILES.
        return "invalid"


def is_safe_path(private_dir: Path, path: Path) -> bool:
    """Whether ``path`` in ``private_dir`` may be opened.

    A check that can't be made doesn't count as safe.
    """
    try:
        repo_root = find_repo_root()
        return all(
            check_private_dir(target.resolve(), repo_root) is None
            for target in (private_dir, path)
        )
    except Exception:
        return False
