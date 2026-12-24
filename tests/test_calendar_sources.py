"""Which calendar sources are configured (ML-07). Every file here is invented."""

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

from miles.calendar import sources
from miles.calendar.sources import (
    READONLY_SCOPE,
    SourceConfig,
    check_sources,
    client_file_path,
    has_usable_token,
    token_file_path,
)
from miles.config import Settings

APPLE_ID = "MARKER-APPLE-ID@example.com"
PASSWORD = "MARKER-APP-PASSWORD"
CLIENT_SECRET = "MARKER-CLIENT-SECRET"
MARKERS = (APPLE_ID, PASSWORD, CLIENT_SECRET)
AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
TOKEN_URI = "https://oauth2.googleapis.com/token"


def desktop(**changes: object) -> dict[str, object]:
    return {
        "client_id": "invented-id",
        "client_secret": CLIENT_SECRET,
        "auth_uri": AUTH_URI,
        "token_uri": TOKEN_URI,
    } | changes


def write(path: Path, content: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = content if isinstance(content, bytes) else json.dumps(content).encode()
    path.write_bytes(data)


def write_client(settings: Settings, content: object) -> None:
    write(client_file_path(settings.private_dir), content)


def write_token(settings: Settings, content: object) -> None:
    write(token_file_path(settings.private_dir), content)


def google(settings: Settings) -> SourceConfig:
    return check_sources(settings)["google"]


def not_google(reason: sources.Reason) -> SourceConfig:
    return SourceConfig(False, ("google_oauth_client.json",), reason)


def link_folder(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        import _winapi  # A junction needs no privilege, unlike a symlink.

        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


def test_file_paths_are_fixed_under_the_private_folder(tmp_path: Path) -> None:
    secrets = tmp_path / "secrets"
    assert client_file_path(tmp_path) == secrets / "google_oauth_client.json"
    assert token_file_path(tmp_path) == secrets / "google_token.json"
    assert READONLY_SCOPE == "https://www.googleapis.com/auth/calendar.readonly"


@pytest.mark.parametrize(
    ("username", "password", "missing"),
    [
        (None, None, ("MILES_ICLOUD_USERNAME", "MILES_ICLOUD_APP_PASSWORD")),
        (None, PASSWORD, ("MILES_ICLOUD_USERNAME",)),
        (APPLE_ID, None, ("MILES_ICLOUD_APP_PASSWORD",)),
        (APPLE_ID, "  ", ("MILES_ICLOUD_APP_PASSWORD",)),
    ],
)
def test_icloud_names_the_unset_variables(
    username: str | None, password: str | None, missing: tuple[str, ...]
) -> None:
    settings = Settings(icloud_username=username, icloud_app_password=password)
    assert check_sources(settings)["icloud"] == SourceConfig(False, missing, "missing")


def test_icloud_is_configured_when_both_are_set() -> None:
    settings = Settings(icloud_username=APPLE_ID, icloud_app_password=PASSWORD)
    assert check_sources(settings)["icloud"] == SourceConfig(True)


def test_google_is_configured_by_a_desktop_client_file(settings: Settings) -> None:
    write_client(settings, {"installed": desktop()})
    assert google(settings) == SourceConfig(True)


def test_google_without_a_client_file_is_missing(settings: Settings) -> None:
    assert google(settings) == not_google("missing")


def test_google_with_a_file_for_the_private_folder_is_missing(
    settings: Settings,
) -> None:
    write(settings.private_dir, b"a file, not a folder")
    assert google(settings) == not_google("missing")


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"not json " + CLIENT_SECRET.encode(),
        b"\xff\xfe\xfa",
        b"[" * 100_000,
        None,
        5,
        [],
        ["installed"],
        {},
        {"web": desktop()},
        {"installed": desktop(), "web": desktop()},
        {"installed": None},
        {"installed": []},
        {"installed": {}},
        {"installed": desktop(auth_uri=None)},
        {"installed": desktop(auth_uri="https://evil.example/o/oauth2/auth")},
        {"installed": desktop(auth_uri="http://accounts.google.com/o/oauth2/auth")},
        {"installed": desktop(auth_uri="https://accounts.google.com.evil.example/")},
        {"installed": desktop(auth_uri="https://accounts.google.com@evil.example/")},
        {"installed": desktop(token_uri=None)},
        {"installed": desktop(token_uri="https://evil.example/token")},
        {"installed": desktop(token_uri=TOKEN_URI + "/")},
        {"installed": desktop(token_uri=TOKEN_URI + ".evil.example")},
    ],
)
def test_google_refuses_any_other_client_file(
    settings: Settings, content: object
) -> None:
    write_client(settings, content)
    assert google(settings) == not_google("invalid")


def test_google_client_path_that_is_a_folder_is_invalid(settings: Settings) -> None:
    client_file_path(settings.private_dir).mkdir(parents=True)
    assert google(settings) == not_google("invalid")


def test_an_error_reading_either_file_is_not_raised(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_client(settings, {"installed": desktop()})
    write_token(settings, {"scopes": [READONLY_SCOPE]})

    def fail(path: Path) -> bytes:
        raise PermissionError(CLIENT_SECRET)

    monkeypatch.setattr(Path, "read_bytes", fail)
    assert google(settings) == not_google("invalid")
    assert has_usable_token(settings) is False


@pytest.mark.parametrize("error", [OSError, RuntimeError])
@pytest.mark.parametrize("name", ["check_private_dir", "find_repo_root"])
def test_a_folder_check_that_fails_counts_as_unsafe(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    error: type[Exception],
) -> None:
    write_client(settings, {"installed": desktop()})
    write_token(settings, {"scopes": [READONLY_SCOPE]})

    def fail(*args: object) -> None:
        raise error("made-up failure")

    monkeypatch.setattr(sources, name, fail)
    assert google(settings) == not_google("unsafe_private_dir")
    assert has_usable_token(settings) is False


def test_an_unsafe_private_folder_is_never_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sources, "find_repo_root", lambda: tmp_path)
    settings = Settings(private_dir=tmp_path / "exports")
    write_client(settings, {"installed": desktop()})
    write_token(settings, {"scopes": [READONLY_SCOPE]})

    def fail(path: Path) -> bytes:
        raise AssertionError("read a file in an unsafe folder")

    monkeypatch.setattr(Path, "read_bytes", fail)
    assert google(settings) == not_google("unsafe_private_dir")
    assert has_usable_token(settings) is False


def test_a_secrets_folder_linking_into_the_repo_is_unsafe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repo"
    target = repo / "docs"
    write(target / "google_oauth_client.json", {"installed": desktop()})
    write(target / "google_token.json", {"scopes": [READONLY_SCOPE]})
    monkeypatch.setattr(sources, "find_repo_root", lambda: repo)
    settings = Settings(private_dir=tmp_path / "outside")
    link_folder(settings.private_dir / "secrets", target)

    assert google(settings) == not_google("unsafe_private_dir")
    assert has_usable_token(settings) is False


def test_a_private_folder_linking_into_the_repo_is_unsafe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    # The files themselves lead back out, so only the folder's own check fails.
    elsewhere = tmp_path / "elsewhere"
    write(elsewhere / "google_oauth_client.json", {"installed": desktop()})
    link_folder(repo / "docs" / "secrets", elsewhere)
    link_folder(tmp_path / "linked", repo / "docs")
    monkeypatch.setattr(sources, "find_repo_root", lambda: repo)
    settings = Settings(private_dir=tmp_path / "linked")

    assert google(settings) == not_google("unsafe_private_dir")


def test_a_read_only_token_is_usable(settings: Settings) -> None:
    write_token(settings, {"token": "invented", "scopes": [READONLY_SCOPE]})
    assert has_usable_token(settings) is True


@pytest.mark.parametrize(
    "content",
    [
        b"not json",
        None,
        [],
        {},
        {"scopes": None},
        {"scopes": []},
        {"scopes": READONLY_SCOPE},
        {"scopes": ["https://www.googleapis.com/auth/calendar"]},
        {"scopes": [READONLY_SCOPE, "https://www.googleapis.com/auth/calendar"]},
    ],
)
def test_any_other_token_file_is_not_usable(
    settings: Settings, content: object
) -> None:
    write_token(settings, content)
    assert has_usable_token(settings) is False


def test_no_token_file_is_not_usable(settings: Settings) -> None:
    assert has_usable_token(settings) is False


@pytest.mark.parametrize(
    "content",
    [
        {"installed": desktop()},
        {"web": desktop()},
        {"installed": desktop(token_uri="https://evil.example/" + CLIENT_SECRET)},
        b"not json " + CLIENT_SECRET.encode(),
    ],
)
def test_no_secret_reaches_a_result_log_or_console(
    content: object,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    settings = Settings(icloud_username=APPLE_ID, icloud_app_password=PASSWORD)
    write_client(settings, content)
    write_token(settings, content)

    results = repr((check_sources(settings), has_usable_token(settings)))

    output = capsys.readouterr()
    for marker in MARKERS:
        assert marker not in results + caplog.text + output.out + output.err


def test_isolated_settings_configure_nothing_and_load_no_library() -> None:
    code = (
        "import sys\n"
        "from miles.calendar.sources import check_sources, has_usable_token\n"
        "from miles.config import Settings\n"
        "settings = Settings()\n"
        "results = check_sources(settings)\n"
        "assert sorted(results) == ['google', 'icloud'], results\n"
        "assert not any(r.configured for r in results.values()), results\n"
        "assert not has_usable_token(settings)\n"
        "loaded = [m for m in sys.modules\n"
        "          if m.split('.')[0].startswith(('google', 'caldav', 'icalendar'))]\n"
        "assert not loaded, loaded\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
