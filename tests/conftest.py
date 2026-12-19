"""Suite-wide test isolation.

Every test runs with no inherited ``MILES_*`` or ``ANTHROPIC_*`` environment
variables (so a developer's own Claude key, address or logging switch can't
reach a test), ``MILES_DB_PATH`` pointing into the test's own ``tmp_path``, and
the default ``.env`` lookup disabled. So no test, and no code under test that calls
``load_settings()`` itself, can read the real ``.env`` or touch the real
``private/`` folder, which holds personal data. The default UI folder points at
a missing folder in ``tmp_path``, so no test depends on whether the checkout has
a built UI. Importing ``webview`` fails, so no test can open a real window, even
if the code under test calls it by mistake.
"""

import ast
import asyncio
import os
import shutil
import socket
import sys
import textwrap
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from fake_claude import FakeClaudeClient
from miles import config
from miles.api import create_app, ui
from miles.config import Settings, load_settings
from miles.db import create_db_engine, migrate

SRC = Path(__file__).resolve().parent.parent / "src"
# Every TestClient uses this: the Host check refuses the default "testserver".
BASE_URL = "http://127.0.0.1"


@pytest.fixture(autouse=True)
def _isolate_miles(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for key in list(os.environ):
        if key.upper().startswith(("MILES_", "ANTHROPIC_")):
            monkeypatch.delenv(key)
    monkeypatch.setenv("MILES_DB_PATH", str(tmp_path / "miles.db"))
    monkeypatch.setenv("MILES_PRIVATE_DIR", str(tmp_path / "private"))
    monkeypatch.setattr(config, "default_env_file", lambda: None)
    monkeypatch.setattr(ui, "default_ui_dir", lambda: tmp_path / "frontend" / "dist")
    monkeypatch.setitem(sys.modules, "webview", None)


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
