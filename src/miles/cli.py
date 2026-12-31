"""The ``miles`` command, and all the wording it shows the owner.

``miles`` opens the MILES window and runs until it is closed. ``miles serve``
runs the HTTP server in the foreground, without a window, until interrupted.
``miles shortcuts add`` and ``remove`` set up one-click and automatic start on
Windows. ``miles backup verify`` test-restores a backup, also while MILES is
running. A start that fails prints one message (or shows it, when started from a
shortcut) and exits with code 1. No message shows a setting's rejected value or
an unexpected error's text: either could be personal.
"""

import argparse
import getpass
import os
import signal
import socket
import sys
import warnings
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import NoReturn

import uvicorn
from pydantic import SecretStr, ValidationError

from miles import instance, shortcuts
from miles.backup.errors import BackupError, Failure
from miles.backup.files import list_backups, read_set_id
from miles.backup.names import parse_name
from miles.backup.workfolder import command_folder, work_folder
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


BACKUP_FAILURES = {
    Failure.NOT_A_BACKUP: "this file is not a MILES backup.",
    Failure.UNSUPPORTED_VERSION: (
        "this backup is in a format this version of MILES doesn't know. Update "
        "MILES and check again."
    ),
    Failure.WRONG_PASSPHRASE: (
        "the passphrase doesn't open this backup. Compare it with your password "
        "manager, and think whether it was changed after this backup was made. If "
        "you are sure it is right, the start of the file may be damaged: check "
        "another backup."
    ),
    Failure.DAMAGED: (
        "the file is damaged or cut off, so don't rely on it. Another passphrase "
        "won't help. Check another backup, and make sure your cloud client has "
        "finished downloading this one."
    ),
    Failure.ARCHIVE_UNSAFE: (
        "the backup holds a file name MILES won't write, so the check stopped. It "
        "may be a file of yours, such as one with a name Windows reserves or two "
        "names that differ only by case: rename it and make a new backup. Don't "
        "use a backup that you didn't make."
    ),
    Failure.CONTENTS_MISMATCH: (
        "the passphrase opens this backup, but its files don't match what was "
        "recorded, or its database fails SQLite's checks. Don't rely on it."
    ),
    Failure.NEWER_THAN_CODE: (
        "this backup was made by a newer version of MILES. Update MILES and check "
        "again."
    ),
    Failure.PRIVATE_DIR_UNSAFE: (
        "the private folder can't be checked, or isn't safe to write to. Check "
        "MILES_PRIVATE_DIR."
    ),
    Failure.WRITE_FAILED: (
        "the test restore couldn't be written to the backup-work folder in your "
        "private folder. Check the free disk space and your permissions there."
    ),
    Failure.DESTINATION_UNREADABLE: (
        "the backup file or folder is missing or can't be read. Check the path or "
        "MILES_BACKUP_DIR, and that your cloud client can download it."
    ),
    Failure.DESTINATION_UNSAFE: (
        "MILES_BACKUP_DIR must be a full path. Fix it in .env or in the environment."
    ),
    Failure.SET_ID_INVALID: (
        "the backup-set-id file in your private folder can't be read, so this "
        "install's backups can't be picked out. Run \"uv run miles backup verify\" "
        "with the backup file's path."
    ),
    Failure.DATABASE_MISSING: "the database is missing. Check MILES_DB_PATH.",
    Failure.DATABASE_BUSY: "the database stayed busy. Try again.",
    Failure.SOURCE_UNREADABLE: "a file to back up can't be read. Try again.",
    Failure.SOURCE_CHANGED: "a file changed while it was read. Try again.",
    Failure.NAME_TAKEN: "a backup with that name already exists. Try again.",
}
"""What the owner reads for each failure code."""

SETTINGS_PASSPHRASE_HINT = (
    "The passphrase came from MILES_BACKUP_PASSPHRASE. To type it instead, add "
    '--ask-passphrase. In .env, quotes, "#" and spaces at the ends can change '
    "the value."
)
NOT_PROVED_HINT = (
    "This used MILES_BACKUP_PASSPHRASE. To prove that the copy in your password "
    "manager works, run it again with --ask-passphrase."
)
BAD_BACKUP_ARGUMENTS = (
    "invalid arguments. The passphrase is never one: MILES asks for it."
)
PLAIN_FILES_LEFT = (
    "Unencrypted files of the test restore could not be removed. Close whatever "
    'is using the "backup-work" folder in your private folder, then delete the '
    '"command-" folders in it.'
)


class StartupError(Exception):
    """MILES could not start. The message is written for the owner."""


class CommandError(Exception):
    """A command failed. The message is written for the owner."""


class _Parser(argparse.ArgumentParser):
    """A parser whose errors can be kept from repeating what was typed.

    Someone may type a passphrase as an argument, and argparse would echo it.
    """

    def __init__(self, *args, quiet: bool = False, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.quiet = quiet

    def error(self, message: str) -> NoReturn:
        if not self.quiet:
            super().error(message)
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {BAD_BACKUP_ARGUMENTS}\n")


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
    parser = _build_parser()
    args, extra = parser.parse_known_args(argv)
    if extra:
        if args.command == "backup":
            parser.exit(2, f"miles backup: error: {BAD_BACKUP_ARGUMENTS}\n")
        parser.error(f"unrecognized arguments: {' '.join(extra)}")
    if args.command == "backup":
        return _backup_verify(args.file, ask=args.ask_passphrase)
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
    parser = _Parser(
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
    summary = "work with encrypted backups"
    backup = commands.add_parser(
        "backup", help=summary, description=summary, quiet=True
    )
    actions = backup.add_subparsers(dest="action", required=True)
    summary = "test-restore a backup, without touching your data"
    verify = actions.add_parser("verify", help=summary, description=summary, quiet=True)
    verify.add_argument(
        "file",
        nargs="?",
        type=Path,
        help="the backup to check (default: this install's newest)",
    )
    verify.add_argument(
        "--ask-passphrase",
        action="store_true",
        help="ask for the passphrase, even if MILES_BACKUP_PASSPHRASE is set",
    )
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


def _backup_verify(file: Path | None, *, ask: bool) -> int:
    try:
        with _ctrl_break_as_ctrl_c():
            return _verify(file, ask=ask)
    except (StartupError, CommandError) as error:
        message = str(error)
    except BackupError as error:
        message = BACKUP_FAILURES[error.code]
    except KeyboardInterrupt:
        message = "it was stopped, so nothing is proved."
    except Exception as error:
        message = f"an unexpected error stopped the check ({type(error).__name__})."
    print(f"MILES could not check the backup: {message}", file=sys.stderr)
    return 1


def _verify(file: Path | None, *, ask: bool) -> int:
    """Test-restore one backup and print the result. Raises on failure."""
    # Only this command needs it, and it loads the encryption package.
    from miles.backup.restore import unpack_backup

    settings = _load_settings()
    root = find_repo_root()
    # Before anything is read from the private folder, or written to it.
    work_folder(settings.private_dir, root)
    if file is None:
        file = _newest_backup(settings)
    elif not file.is_file():
        raise BackupError(Failure.DESTINATION_UNREADABLE)
    stored = None if ask else settings.backup_passphrase
    passphrase = stored if stored is not None else _ask_passphrase()
    folder = None
    try:
        with command_folder(settings.private_dir, root) as folder:
            print("Checking the backup. A large one takes a while.", flush=True)
            manifest = unpack_backup(file, passphrase, folder.path, settings).manifest
    except BackupError as error:
        if error.code is Failure.WRONG_PASSPHRASE and stored is not None:
            raise CommandError(
                f"{BACKUP_FAILURES[error.code]}\n{SETTINGS_PASSPHRASE_HINT}"
            ) from None
        raise
    finally:
        # Said whatever else happened, because these files are not encrypted.
        if folder is not None and folder.left_behind:
            print(PLAIN_FILES_LEFT, file=sys.stderr)
    # A name of another shape is not repeated: it is whatever was typed.
    name = parse_name(file.name)
    which = ""
    if name is not None:
        which = f": {file.name}, made {name.made_at:%Y-%m-%d %H:%M} UTC"
    print(f"The backup is good{which}.")
    print(
        f"Its database and private files ({len(manifest.files)}) were restored to "
        "a temporary folder and checked. Your data was not touched."
    )
    if stored is not None:
        print(NOT_PROVED_HINT)
    return 1 if folder.left_behind else 0


def _newest_backup(settings: Settings) -> Path:
    """This install's newest backup. Writes nothing, so it makes no set id."""
    destination = settings.backup_dir
    if destination is None:
        raise CommandError(
            "MILES_BACKUP_DIR isn't set. Set it in .env, or give the backup file's "
            "path."
        )
    # A relative one would mean a different folder from each place.
    if not destination.is_absolute():
        raise BackupError(Failure.DESTINATION_UNSAFE)
    set_id = read_set_id(settings.private_dir)
    if set_id is None:
        raise CommandError(
            "this install has made no backup yet (it has no backup-set-id). To "
            "check a backup from elsewhere, give the file's path."
        )
    backups = list_backups(destination, set_id)
    if not backups:
        raise CommandError(
            "MILES_BACKUP_DIR holds no backup of this install. To check another "
            "file, give its path."
        )
    return backups[0]


def _ask_passphrase() -> SecretStr:
    with warnings.catch_warnings():
        # getpass warns, then reads visibly. As an error, it reads nothing.
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            typed = getpass.getpass("Backup passphrase: ")
        except getpass.GetPassWarning:
            raise CommandError(
                "the passphrase can't be typed here without showing it. Run this in "
                "a terminal, or set MILES_BACKUP_PASSPHRASE."
            ) from None
        except EOFError:
            typed = ""
    if not typed.strip():
        raise CommandError("no passphrase was typed.")
    return SecretStr(typed)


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
