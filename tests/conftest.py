"""Suite-wide test isolation.

Every test runs with no inherited ``MILES_*``, ``ANTHROPIC_*``, ``CALDAV_*``,
``PYTHON_CALDAV*``, ``OAUTHLIB_*``, ``GOOGLE_*`` or ``GARMIN_*`` environment
variables (so a developer's own keys, addresses or logging switches can't reach a
test),
``MILES_DB_PATH`` pointing into the test's own ``tmp_path``, and
the default ``.env`` lookup disabled. So no test, and no code under test that calls
``load_settings()`` itself, can read the real ``.env`` or touch the real
``private/`` folder, which holds personal data. The default UI folder points at
a missing folder in ``tmp_path``, so no test depends on whether the checkout has
a built UI. Importing ``webview`` fails, so no test can open a real window, even
if the code under test calls it by mistake. The ``gh`` MILES runs by default is
a program that doesn't exist, because the real one creates public GitHub issues.

The test process can only connect to this computer. Any other connection or name
lookup raises ``OutsideConnectionRefused``, from before collection to the end of
the run. Child processes, an unconnected UDP ``sendto`` and sockets that compiled
code opens itself aren't covered, so tests still use fakes and mock transports.
"""

import ast
import asyncio
import ipaddress
import os
import shutil
import socket
import sys
import textwrap
import time
from collections.abc import Iterator
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path

import pytest
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlmodel import Session

from fake_calendar import FakeCalendarProvider
from fake_claude import FakeClaudeClient
from miles import config
from miles.api import create_app, ui
from miles.config import Settings, load_settings
from miles.db import create_db_engine, migrate
from miles.db.tasks import Task, TaskList
from miles.feedback import github
from miles.tasks import service
from miles.tasks.clock import FixedClock

SRC = Path(__file__).resolve().parent.parent / "src"
# The date of the ``fixed_clock`` fixture.
FIXED_TODAY = date(2031, 6, 3)

# Every TestClient uses this: the Host check refuses the default "testserver".
BASE_URL = "http://127.0.0.1"

_CLEARED_PREFIXES = (
    "MILES_",
    "ANTHROPIC_",
    "CALDAV_",
    "PYTHON_CALDAV",
    "OAUTHLIB_",
    "GOOGLE_",
    "GARMIN_",
)
_GUARD = pytest.StashKey[pytest.MonkeyPatch]()


class OutsideConnectionRefused(RuntimeError):
    """A test tried to reach another computer.

    Not an ``OSError``, so code that handles network errors can't swallow it.
    """

    def __init__(self, host: object, port: object) -> None:
        super().__init__(
            f"tests may only connect to this computer; refused {host}:{port}"
        )


def _ip_address(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """``host`` as an address, or ``None`` if it is a name."""
    try:
        return ipaddress.ip_address(host.partition("%")[0])
    except ValueError:
        return None


def _host_text(host: str | bytes | bytearray) -> str:
    return host if isinstance(host, str) else host.decode("ascii", "replace")


def _check_name(host: str | bytes | bytearray | None, port: object = None) -> None:
    """Raise if looking ``host`` up would leave this computer."""
    if host:
        name = _host_text(host)
        if name.lower() != "localhost" and _ip_address(name) is None:
            raise OutsideConnectionRefused(name, port)


def _check_address(sock: socket.socket, address: object) -> None:
    """Raise unless ``sock`` may connect to ``address``."""
    if sock.family not in (socket.AF_INET, socket.AF_INET6):
        return
    if not isinstance(address, tuple) or len(address) < 2:
        return  # Malformed; the real call reports it.
    host = _host_text(address[0])
    ip = _ip_address(host)
    if host.lower() != "localhost" and (ip is None or not ip.is_loopback):
        raise OutsideConnectionRefused(host, address[1])


def _refuse_outside_connections(patch: pytest.MonkeyPatch) -> None:
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex
    getaddrinfo = socket.getaddrinfo
    gethostbyname = socket.gethostbyname
    gethostbyname_ex = socket.gethostbyname_ex
    gethostbyaddr = socket.gethostbyaddr

    def guarded_connect(sock, address):
        _check_address(sock, address)
        return connect(sock, address)

    def guarded_connect_ex(sock, address):
        _check_address(sock, address)
        return connect_ex(sock, address)

    def guarded_getaddrinfo(host, port, *args, **kwargs):
        _check_name(host, port)
        return getaddrinfo(host, port, *args, **kwargs)

    def guarded_gethostbyname(host):
        _check_name(host)
        return gethostbyname(host)

    def guarded_gethostbyname_ex(host):
        _check_name(host)
        return gethostbyname_ex(host)

    def guarded_gethostbyaddr(host):
        # Unlike a forward lookup, looking up an outside address leaves this computer.
        name = _host_text(host)
        ip = _ip_address(name)
        if name.lower() != "localhost" and (ip is None or not ip.is_loopback):
            raise OutsideConnectionRefused(name, None)
        return gethostbyaddr(host)

    patch.setattr(socket.socket, "connect", guarded_connect)
    patch.setattr(socket.socket, "connect_ex", guarded_connect_ex)
    patch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)
    patch.setattr(socket, "gethostbyname", guarded_gethostbyname)
    patch.setattr(socket, "gethostbyname_ex", guarded_gethostbyname_ex)
    patch.setattr(socket, "gethostbyaddr", guarded_gethostbyaddr)

    if sys.platform == "win32":
        # asyncio connects through ConnectEx here, which never calls connect().
        from asyncio.windows_events import IocpProactor

        proactor_connect = IocpProactor.connect

        def guarded_proactor_connect(proactor, conn, address):
            _check_address(conn, address)
            return proactor_connect(proactor, conn, address)

        patch.setattr(IocpProactor, "connect", guarded_proactor_connect)


def pytest_configure(config: pytest.Config) -> None:
    patch = config.stash[_GUARD] = pytest.MonkeyPatch()
    _refuse_outside_connections(patch)


def pytest_unconfigure(config: pytest.Config) -> None:
    config.stash[_GUARD].undo()


@pytest.fixture(autouse=True)
def _isolate_miles(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for key in list(os.environ):
        if key.upper().startswith(_CLEARED_PREFIXES):
            monkeypatch.delenv(key)
    monkeypatch.setenv("MILES_DB_PATH", str(tmp_path / "miles.db"))
    monkeypatch.setenv("MILES_PRIVATE_DIR", str(tmp_path / "private"))
    monkeypatch.setattr(config, "default_env_file", lambda: None)
    monkeypatch.setattr(ui, "default_ui_dir", lambda: tmp_path / "frontend" / "dist")
    monkeypatch.setitem(sys.modules, "webview", None)
    # No test may run the real gh, which is signed in and makes public issues.
    monkeypatch.setattr(github, "DEFAULT_COMMAND", (str(tmp_path / "no-gh"),))


@pytest.fixture
def settings() -> Settings:
    """Isolated settings: ``db_path`` inside ``tmp_path``, default port."""
    return load_settings()


@pytest.fixture
def engine(settings: Settings) -> Iterator[Engine]:
    """Engine on the isolated database, disposed before ``tmp_path`` is cleaned up.

    Windows can't delete a database file that still has an open connection.
    """
    engine = create_db_engine(settings)
    yield engine
    engine.dispose()


@pytest.fixture
def migrations_copy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A temporary copy of the migrations folder, used by ``migrate_to_head``.

    Tests add revisions here, never to the real folder.
    """
    copy = tmp_path / "migrations"
    shutil.copytree(
        migrate.MIGRATIONS_DIR, copy, ignore=shutil.ignore_patterns("__pycache__")
    )
    monkeypatch.setattr(migrate, "MIGRATIONS_DIR", copy)
    return copy


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    """The MILES app on isolated settings. Not started."""
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """A started app: migrated on entry, engine disposed on exit.

    Without ``with``, the test client never starts the app, so there is no
    engine and every database route fails. Without the ``127.0.0.1`` base
    address, the Host check refuses every request with 400.
    """
    with TestClient(app, base_url=BASE_URL) as client:
        yield client


class SlowServer:
    """Stands in for a uvicorn server that never becomes ready."""

    started = False
    should_exit = False

    def run(self, sockets: list[socket.socket]) -> None:
        while not self.should_exit:
            time.sleep(0.01)


def lose_connections(patch: pytest.MonkeyPatch) -> None:
    """Make asyncio wait forever for connections that are already gone.

    On Windows, closing a connection can raise if the other side resets it at that
    very moment. asyncio then never counts it as closed. The moment is too short to
    hit on purpose, so this raises the same error from the same call. On other
    systems asyncio doesn't make that call, so there the wait itself never ends.
    """
    if sys.platform != "win32":

        async def wait_forever(server: asyncio.Server) -> None:
            await asyncio.Event().wait()

        patch.setattr(asyncio.Server, "wait_closed", wait_forever)
        return

    # Keeping the errors keeps their connections alive, through the traceback.
    # asyncio stops waiting for a connection that was garbage collected.
    errors = []

    def reset(sock: socket.socket, how: int) -> None:
        errors.append(ConnectionResetError(10054, "made-up reset"))
        raise errors[-1]

    patch.setattr(socket.socket, "shutdown", reset)


@pytest.fixture
def free_port() -> int:
    """A port on ``127.0.0.1`` that was free a moment ago."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def fixed_clock() -> FixedClock:
    """A clock fixed at ``FIXED_TODAY``, 12:00 UTC. Move it with ``move_to``."""
    return FixedClock(FIXED_TODAY)


@pytest.fixture
def task_session(settings: Settings, engine: Engine) -> Iterator[Session]:
    """A session on a migrated database, for tests of the task service."""
    migrate.migrate_to_head(settings)
    with Session(engine) as session:
        yield session


class TaskFactory:
    """Synthetic lists and tasks, made through the service. Commits nothing."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.made = 0

    def _name(self, kind: str) -> str:
        self.made += 1
        return f"Synthetic {kind} {self.made}"

    def list(self, name: str | None = None) -> TaskList:
        return service.create_list(self.session, name or self._name("list"))

    def task(self, task_list: TaskList | None = None, **fields: object) -> Task:
        """A task in the inbox, or at the end of ``task_list``."""
        title = fields.pop("title", None) or self._name("task")
        task = service.create_inbox_task(self.session, title, **fields)
        if task_list is not None:
            service.move_task(self.session, task.id, place="list", list_id=task_list.id)
        return task

    def subtask(self, parent: Task, **fields: object) -> Task:
        """A subtask at the end of ``parent``'s."""
        title = fields.pop("title", None) or self._name("subtask")
        return service.create_subtask(self.session, parent.id, title, **fields)


@pytest.fixture
def make(task_session: Session) -> TaskFactory:
    return TaskFactory(task_session)


def head_revision(settings: Settings) -> str:
    """The latest revision in the migrations folder."""
    config = migrate.alembic_config(settings)
    head = ScriptDirectory.from_config(config).get_current_head()
    assert head is not None
    return head


def table_names(engine: Engine) -> list[str]:
    with engine.connect() as connection:
        query = text("SELECT name FROM sqlite_master WHERE type = 'table'")
        return list(connection.scalars(query))


def write_revision(
    migrations: Path, revision: str, down_revision: str, upgrade: str
) -> None:
    """Add a revision to a ``migrations_copy``. ``upgrade`` is the function body."""
    source = f"""
import sqlalchemy as sa
from alembic import op

revision = {revision!r}
down_revision = {down_revision!r}


def upgrade():
{textwrap.indent(textwrap.dedent(upgrade).strip(), "    ")}
"""
    path = migrations / "versions" / f"{revision}.py"
    path.write_text(source, encoding="utf-8")


class WindowsLike(tzinfo):
    """UTC+12, failing as the computer's zone does on Windows with Python 3.15.

    Before 1601 that is an ``OverflowError``, and after 3000 an ``OSError``.
    ``error`` replaces both, to try another type on each side.
    """

    first = datetime(1601, 1, 1)
    last = datetime(3000, 12, 31)

    def __init__(self, error: type[Exception] | None = None) -> None:
        self.error = error

    def utcoffset(self, when: datetime | None) -> timedelta:
        return timedelta(hours=12)

    def dst(self, when: datetime | None) -> timedelta:
        return timedelta(0)

    def fromutc(self, when: datetime) -> datetime:
        utc = when.replace(tzinfo=None)
        if utc < self.first:
            raise (self.error or OverflowError)("out of range")
        if utc > self.last:
            raise (self.error or OSError)("out of range")
        return when + timedelta(hours=12)


def imported_names(path: Path, root: Path = SRC) -> list[str]:
    """Absolute dotted names of everything ``path`` imports, at any depth.

    Relative imports resolve from ``path``'s place below ``root``.
    """
    package = path.relative_to(root).parent.parts
    names = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            parts = package[: len(package) - node.level + 1] if node.level else ()
            module = ".".join([*parts, *([node.module] if node.module else [])])
            names += [f"{module}.{alias.name}" for alias in node.names]
    return names


@pytest.fixture
def fake_claude() -> FakeClaudeClient:
    """The fake Claude client inside ``ai_app`` and ``ai_client``."""
    return FakeClaudeClient()


@pytest.fixture
def ai_app(settings: Settings, fake_claude: FakeClaudeClient) -> FastAPI:
    """The MILES app with the fake Claude client. Not started."""
    return create_app(settings, claude_client=fake_claude)


@pytest.fixture
def ai_client(ai_app: FastAPI) -> Iterator[TestClient]:
    """A started ``ai_app``."""
    with TestClient(ai_app, base_url="http://127.0.0.1") as client:
        yield client


@pytest.fixture
def calendar_providers() -> Iterator[dict[str, FakeCalendarProvider]]:
    """The fake providers inside ``calendar_app``, by source."""
    providers = {
        source: FakeCalendarProvider(source) for source in ("google", "icloud")
    }
    yield providers
    for provider in providers.values():
        provider.release()


@pytest.fixture
def calendar_app(
    settings: Settings, calendar_providers: dict[str, FakeCalendarProvider]
) -> FastAPI:
    """The MILES app with fake calendar providers. Not started."""
    return create_app(
        settings,
        calendar_providers=list(calendar_providers.values()),
        calendar_auto_pull=False,
    )


@pytest.fixture
def calendar_client(calendar_app: FastAPI) -> Iterator[TestClient]:
    """A started ``calendar_app``."""
    with TestClient(calendar_app, base_url=BASE_URL) as client:
        yield client
