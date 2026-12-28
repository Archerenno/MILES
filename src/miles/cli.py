"""The ``miles`` command, and all the wording it shows the owner.

``miles`` opens the MILES window and runs until it is closed. ``miles serve``
runs the HTTP server in the foreground, without a window, until interrupted.
``miles shortcuts add`` and ``remove`` set up one-click and automatic start on
Windows. A start that fails prints one message (or shows it, when started from a
shortcut) and exits with code 1. No message shows a setting's rejected value or
an unexpected error's text: either could be personal.
"""

import argparse
import os
import signal
import socket
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

import uvicorn
from pydantic import ValidationError

from miles import instance, shortcuts
from miles.config import Settings, find_repo_root, load_settings
from miles.db.migrate import (
    DatabaseSetupError,
    describe_database_error,
    migrate_to_head,
)
from miles.privatefiles import STORAGE_DIR_NAME, check_private_dir
from miles.server import HOST, PortUnavailableError, bind_socket, build_server

ICON = Path("frontend", "assets", "miles.ico")
"""The app icon, from the repo root. It is checked in, so it needs no UI build."""

SERVER_FAILED = "the server failed during startup. The error is above."
SERVER_FAILED_UNSEEN = (
    'the server failed during startup. Run "uv run miles serve" to see the error.'
)


class StartupError(Exception):
    """MILES could not start. The message is written for the owner."""


def main(
    argv: Sequence[str] | None = None,
    *,
    show_error: Callable[[str], None] | None = None,
    offer_update: Callable[[Path, bool], bool] | None = None,
) -> int:
    """Run the ``miles`` command and return its exit code.

    ``show_error`` is for a start with no terminal: it gets the message of a
    failed start instead of the error output. ``offer_update`` gets the repo root and
    whether the window starts minimised, just before the first copy of MILES opens.
    If it returns true, an update has started and MILES doesn't open.
    """
    args = _build_parser().parse_args(argv)
    if args.command == "shortcuts":
        return _shortcuts(args.action)
    try:
        if args.command == "serve":
            _serve()
        else:
            _desktop(
                minimised=args.minimised,
                unseen=show_error is not None,
                offer_update=offer_update,
            )
    except StartupError as error:
        message = f"MILES could not start: {error}"
        if show_error is None:
            print(message, file=sys.stderr)
        else:
            show_error(message)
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
    parser.add_argument(
        shortcuts.MINIMISED_ARGUMENT,
        action="store_true",
        help="open the window minimised, as the automatic start does",
    )
    commands = parser.add_subparsers(dest="command")
    summary = "run the MILES server in the foreground until interrupted"
    commands.add_parser("serve", help=summary, description=summary)
    summary = "add or remove the Start menu shortcut and the start with Windows"
    command = commands.add_parser("shortcuts", help=summary, description=summary)
    command.add_argument("action", choices=["add", "remove"])
    return parser


def _shortcuts(action: str) -> int:
    try:
        appdata = os.environ.get("APPDATA")
        if sys.platform != "win32" or not appdata:
            raise shortcuts.ShortcutError("shortcuts need Windows.")
        if action == "add":
            root = find_repo_root()
            paths = shortcuts.add(
                Path(appdata), Path(sys.executable), root, root / ICON
            )
        else:
            paths = shortcuts.remove(Path(appdata))
    except shortcuts.ShortcutError as error:
        print(f"MILES could not {action} the shortcuts: {error}", file=sys.stderr)
        return 1
    done = "Added" if action == "add" else "Removed"
    for path in paths:
        print(f"{done} {path}")
    if not paths:
        print("There were no MILES shortcuts to remove.")
    return 0


def _desktop(
    *,
    minimised: bool,
    unseen: bool,
    offer_update: Callable[[Path, bool], bool] | None,
) -> None:
    from miles import desktop  # only this command needs it

    settings = _load_settings()
    # Before the claim: it changes nothing, and it guards the folder that names it.
    _check_private_folder(settings)
    # Before the port and the database, so a second start only shows the first.
    with instance.claim(settings.private_dir) as claim:
        if not claim.first:
            # An automatic start never takes focus.
            if not minimised:
                claim.ask_to_show()
            print("MILES is already open.")
            return
        # Before the database, which a newer version may upgrade.
        if offer_update is not None and offer_update(find_repo_root(), minimised):
            return
        with _prepared_server(settings) as (server, sock):
            print(
                f"MILES is opening its window at http://{HOST}:{settings.port} "
                "(close the window to stop)",
                flush=True,
            )
            storage_dir = settings.private_dir / STORAGE_DIR_NAME
            try:
                desktop.run(
                    server,
                    sock,
                    storage_dir,
                    minimised=minimised,
                    claim=claim,
                    icon=find_repo_root() / ICON,
                )
            except desktop.ServerNotReadyError as error:
                if not error.timed_out:
                    unexplained = SERVER_FAILED_UNSEEN if unseen else SERVER_FAILED
                    failed = _server_failure(server, settings, unexplained)
                    raise StartupError(failed) from error
                raise StartupError(
                    "the server was not ready after "
                    f"{desktop.READY_TIMEOUT:g} seconds. "
                    'Run "uv run miles serve" to see whether it starts without '
                    "the window."
                ) from error
            except desktop.StorageDirError as error:
                raise StartupError(
                    f"the folder {storage_dir} is not MILES's own. MILES keeps the "
                    "window's temporary data there and deletes the folder on exit. "
                    "Move or delete it, then start MILES again."
                ) from error
            except desktop.WindowError as error:
                raise StartupError(
                    f"the window could not be opened ({error.kind}). MILES still "
                    'works in a browser: run "uv run miles serve".'
                ) from error


def _check_private_folder(settings: Settings) -> None:
    """Refuse a private folder that the window must not keep its data in."""
    try:
        refusal = check_private_dir(settings.private_dir.resolve(), find_repo_root())
    except OSError as error:
        raise StartupError(
            f"the private folder could not be checked ({type(error).__name__}). "
            "Check MILES_PRIVATE_DIR."
        ) from error
    if refusal is not None:
        raise StartupError(f"{refusal}. Change MILES_PRIVATE_DIR.")


def _serve() -> None:
    settings = _load_settings()
    with _prepared_server(settings) as (server, sock):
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
            raise StartupError(_server_failure(server, settings, SERVER_FAILED))


def _server_failure(
    server: uvicorn.Server, settings: Settings, unexplained: str
) -> str:
    """Say why the server didn't start, or ``unexplained`` if no error was kept."""
    error = server.config.app.state.startup_error
    if error is None:
        return unexplained
    if isinstance(error, DatabaseSetupError):
        return str(error)
    return describe_database_error(settings, error) or (
        f"the server failed during startup ({type(error).__name__})."
    )


@contextmanager
def _prepared_server(
    settings: Settings,
) -> Iterator[tuple[uvicorn.Server, socket.socket]]:
    """Do every check a start needs, then give the server and bound socket.

    The port comes before the database, so a second copy of MILES never opens
    the database. Raises :class:`StartupError`; the socket is always closed.
    """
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
        yield build_server(settings), sock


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
    variable = f"MILES_{field.upper()}"
    if problem.startswith(variable):
        return problem
    return f"{variable}: {problem}"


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
