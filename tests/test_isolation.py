"""O10: the autouse fixture keeps tests away from the real ``.env`` and ``private/``.

It also hides the developer's own service variables, and the suite-wide guard in
``conftest.py`` refuses every connection that isn't to this computer.
"""

import asyncio
import errno
import os
import socket
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from conftest import OutsideConnectionRefused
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
    "CALDAV_URL": "http://127.0.0.1:9",
    "CALDAV_PASSWORD": "invented-password",
    "PYTHON_CALDAV_COMMDUMP": "1",
    "OAUTHLIB_INSECURE_TRANSPORT": "1",
    "GOOGLE_APPLICATION_CREDENTIALS": "invented-credentials.json",
    "GOOGLE_CLOUD_PROJECT": "invented-project",
    "GARMIN_PERSONAL_API_KEY": "invented-garmin-key",
    "GARMIN_PERSONAL_API_BASE_URL": "http://127.0.0.1:9",
    "MILES_GARMIN_API_KEY": "invented-outer-garmin-key",
    "MILES_GARMIN_KEY_EXPIRES": "2031-01-01",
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


def test_outer_calendar_variables_are_not_visible() -> None:
    prefixes = ("CALDAV_", "PYTHON_CALDAV", "OAUTHLIB_", "GOOGLE_")
    assert [name for name in os.environ if name.upper().startswith(prefixes)] == []


def test_outer_garmin_variables_are_not_visible() -> None:
    assert [name for name in os.environ if name.upper().startswith("GARMIN_")] == []
    settings = load_settings()
    assert settings.garmin_api_key is None
    assert settings.garmin_key_expires is None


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


# Outside addresses come from ranges reserved for documentation, never routed.
OUTSIDE_IPV4 = ("192.0.2.1", 9)
OUTSIDE_IPV6 = ("2001:db8::1", 9)


@pytest.fixture
def listening_port() -> Iterator[int]:
    with socket.create_server(("127.0.0.1", 0)) as server:
        yield server.getsockname()[1]


@pytest.mark.parametrize("method", ["connect", "connect_ex"])
@pytest.mark.parametrize(
    ("family", "kind", "address"),
    [
        (socket.AF_INET, socket.SOCK_STREAM, OUTSIDE_IPV4),
        (socket.AF_INET, socket.SOCK_DGRAM, OUTSIDE_IPV4),
        (socket.AF_INET6, socket.SOCK_STREAM, OUTSIDE_IPV6),
    ],
    ids=["tcp", "udp", "ipv6"],
)
def test_outside_socket_connection_is_refused(method, family, kind, address) -> None:
    try:
        sock = socket.socket(family, kind)
    except OSError as error:
        # Claude Code's cloud machines have no IPv6, so nothing can use it there.
        if family == socket.AF_INET6 and error.errno == errno.EAFNOSUPPORT:
            pytest.skip("this computer has no IPv6")
        raise
    with sock:
        with pytest.raises(OutsideConnectionRefused):
            getattr(sock, method)(address)


def test_outside_create_connection_is_refused() -> None:
    with pytest.raises(OutsideConnectionRefused) as caught:
        socket.create_connection(OUTSIDE_IPV4, timeout=1)
    assert str(caught.value) == (
        "tests may only connect to this computer; refused 192.0.2.1:9"
    )


def test_outside_name_is_refused_before_it_is_looked_up() -> None:
    with pytest.raises(OutsideConnectionRefused, match=r"example\.invalid:443$"):
        socket.create_connection(("example.invalid", 443), timeout=1)


@pytest.mark.parametrize(
    ("lookup", "host"),
    [
        ("gethostbyname", "example.invalid"),
        ("gethostbyname_ex", "example.invalid"),
        ("gethostbyaddr", "example.invalid"),
        ("gethostbyaddr", OUTSIDE_IPV4[0]),
        ("gethostbyaddr", OUTSIDE_IPV6[0]),
    ],
)
def test_outside_host_lookup_is_refused(lookup: str, host: str) -> None:
    with pytest.raises(OutsideConnectionRefused):
        getattr(socket, lookup)(host)


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_loopback_host_lookup_works(host: str) -> None:
    assert socket.gethostbyname(host) == "127.0.0.1"
    assert "127.0.0.1" in socket.gethostbyname_ex(host)[2]
    assert socket.gethostbyaddr(host)[0]


def test_outside_asyncio_connection_is_refused() -> None:
    """Windows asyncio doesn't use ``socket.connect``, so it has its own patch."""

    async def connect() -> None:
        await asyncio.wait_for(asyncio.open_connection(*OUTSIDE_IPV4), timeout=5)

    with pytest.raises(OutsideConnectionRefused):
        asyncio.run(connect())


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_loopback_connection_works(host: str, listening_port: int) -> None:
    with socket.create_connection((host, listening_port), timeout=5) as sock:
        assert sock.getpeername() == ("127.0.0.1", listening_port)


def test_loopback_asyncio_connection_works(listening_port: int) -> None:
    async def connect() -> tuple[str, int]:
        _, writer = await asyncio.open_connection("127.0.0.1", listening_port)
        peer = writer.get_extra_info("peername")
        writer.close()
        await writer.wait_closed()
        return peer

    assert asyncio.run(connect()) == ("127.0.0.1", listening_port)
