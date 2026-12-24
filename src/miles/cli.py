"""The ``miles`` command, and all the wording it shows the owner.

``miles`` opens the MILES window and runs until it is closed. ``miles serve``
runs the HTTP server in the foreground, without a window, until interrupted. A
start that fails prints one message and exits with code 1. No message shows a
setting's rejected value or an unexpected error's text: either could be personal.
"""

import argparse
import signal
import socket
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager

import uvicorn
from pydantic import ValidationError

from miles.config import Settings, load_settings
from miles.db.migrate import (
    DatabaseSetupError,
    describe_database_error,
    migrate_to_head,
)
from miles.server import HOST, PortUnavailableError, bind_socket, build_server

SERVER_FAILED = "the server failed during startup. The error is above."


class StartupError(Exception):
    """MILES could not start. The message is written for the owner."""


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ``miles`` command and return its exit code."""
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "serve":
            _serve()
        else:
            _desktop()
    except StartupError as error:
        print(f"MILES could not start: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        # How a clean shutdown of "serve" ends: uvicorn raises the interrupt again.
        pass
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="miles",
        description='Open the MILES window. "miles serve" runs MILES without one.',
    )
    commands = parser.add_subparsers(dest="command")
    summary = "run the MILES server in the foreground until interrupted"
    commands.add_parser("serve", help=summary, description=summary)
    return parser


def _desktop() -> None:
    from miles import desktop  # only this command needs it

    with _prepared_server() as (server, sock, settings):
        print(
            f"MILES is opening its window at http://{HOST}:{settings.port} "
            "(close the window to stop)",
            flush=True,
        )
        storage_dir = settings.private_dir / desktop.STORAGE_DIR_NAME
        try:
            desktop.run(server, sock, storage_dir)
        except desktop.ServerNotReadyError as error:
            if not error.timed_out:
                raise StartupError(_server_failure(server, settings)) from error
            raise StartupError(
                f"the server was not ready after {desktop.READY_TIMEOUT:g} seconds. "
                'Run "uv run miles serve" to see whether it starts without the window.'
            ) from error
        except desktop.StorageDirError as error:
            raise StartupError(
                f"the folder {storage_dir} is not MILES's own. MILES keeps the "
                "window's temporary data there and deletes the folder on exit. Move "
                "or delete it, then start MILES again."
            ) from error
        except desktop.WindowError as error:
            raise StartupError(
                f"the window could not be opened ({error.kind}). MILES still works "
                'in a browser: run "uv run miles serve".'
            ) from error


def _serve() -> None:
    with _prepared_server() as (server, sock, settings):
        print(
            f"MILES is starting at http://{HOST}:{server.config.port} "
            "(press Ctrl+C to stop)",
            flush=True,
        )
        with _ctrl_break_as_ctrl_c():
            try:
                server.run(sockets=[sock])
            except SystemExit:
                pass  # uvicorn exits when the app fails to start
        if not server.started:
            raise StartupError(_server_failure(server, settings))


def _server_failure(server: uvicorn.Server, settings: Settings) -> str:
    error = server.config.app.state.startup_error
    if error is None:
        return SERVER_FAILED
    if isinstance(error, DatabaseSetupError):
        return str(error)
    return describe_database_error(settings, error) or (
        f"the server failed during startup ({type(error).__name__})."
    )


@contextmanager
def _prepared_server() -> Iterator[tuple[uvicorn.Server, socket.socket, Settings]]:
    """Do every check a start needs, then give the server, bound socket and settings.

    The port comes before the database, so a second copy of MILES never opens
    the database. Raises :class:`StartupError`; the socket is always closed.
    """
    settings = _load_settings()
    try:
        sock = bind_socket(settings.port)
    except PortUnavailableError as error:
        raise StartupError(
            f"port {error.port} on {HOST} is not available. Another program, maybe "
            "another copy of MILES, is using it, or it isn't allowed. Stop that "
            "program, or set MILES_PORT to another port."
        ) from error
    with sock:
        _upgrade_database(settings)
        yield build_server(settings), sock, settings


def _load_settings() -> Settings:
    try:
        return load_settings()
    except ValidationError as error:
        lines = [
            _describe_setting(str(detail["loc"][0]), detail["msg"])
            for detail in error.errors()
        ]
        lines.append("Fix it in .env or in the environment.")
        raise StartupError("\n".join(lines)) from error
    except UnicodeDecodeError as error:
        raise StartupError(
            "the .env file is not valid UTF-8 text. Save it again as UTF-8."
        ) from error
    except OSError as error:
        raise StartupError(
            f"the .env file could not be read ({type(error).__name__}). Check that "
            "you have permission to read it and that no other program has it locked."
        ) from error


def _describe_setting(field: str, problem: str) -> str:
    if field == "port":
        return "MILES_PORT must be a whole number from 1 to 65535."
    return f"MILES_{field.upper()}: {problem}"


def _upgrade_database(settings: Settings) -> None:
    # The app does this too when it starts, but uvicorn would hide the error
    # behind a traceback of its own.
    print(f"MILES database: {settings.db_path}", flush=True)
    try:
        migrate_to_head(settings)
    except DatabaseSetupError as error:
        raise StartupError(str(error)) from error
    except Exception as error:
        raise StartupError(
            f"upgrading the database failed ({type(error).__name__}). To see the "
            'full error, run "npm run alembic -- upgrade head" with the same settings.'
        ) from error


@contextmanager
def _ctrl_break_as_ctrl_c() -> Iterator[None]:
    """On Windows, make Ctrl+Break end a clean shutdown the way Ctrl+C does.

    Without this, Windows ends the process with exit code 3.
    """
    if sys.platform != "win32":
        yield
        return
    previous = signal.signal(signal.SIGBREAK, signal.default_int_handler)
    try:
        yield
    finally:
        signal.signal(signal.SIGBREAK, previous)
