"""The import command: ``uv run python -m miles.extract``.

Runs the importers on the exports in the private folder and writes one staging
file per source. A source that fails keeps its old staging file and doesn't stop
the others.

The output is meant to be safe to paste in a public issue: ASCII only, and only
counts, warning codes, fixed texts, exception class names and folder or staging
paths. It never holds an exception's message, which can quote an export.

This is the only module of the package that looks up settings or the repo root.
"""

import argparse
import os
import sys
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from pydantic import ValidationError

from miles.config import find_repo_root, load_settings
from miles.extract.checklist import (
    WARN_SUSPECT_DATE_COLUMNS,
    ChecklistDocument,
    import_checklist,
)
from miles.extract.notes import NotesDocument, import_notes
from miles.extract.reminders import RemindersDocument, import_reminders
from miles.extract.staging import (
    SourceFailed,
    StagingWarning,
    WriteResult,
    write_staging,
)

EXIT_OK = 0
"""Every requested source was staged and no file was skipped."""

EXIT_INCOMPLETE = 1
"""A source failed, or a staged document lists a skipped file."""

EXIT_REFUSED = 2
"""Bad arguments, settings or private folder; nothing was read or written."""

IGNORED_FOLDER = "private"
"""The folder name ``.gitignore`` keeps out of the repo."""

STAGING_FOLDER = "staging"

_Document = NotesDocument | RemindersDocument | ChecklistDocument


@dataclass(frozen=True, slots=True)
class SourceSpec:
    """One source: its name on the command line, its folders and its importer."""

    name: str
    input_folder: str
    staging_file: str
    importer: Callable[[Path], _Document]


SOURCES = (
    SourceSpec("notes", "notes", "notes.json", import_notes),
    SourceSpec("reminders", "reminders", "reminders.json", import_reminders),
    SourceSpec("checklist", "sheets", "checklist.json", import_checklist),
)
"""Every source, in the order they run."""


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command and return its exit code. ``None`` means ``sys.argv[1:]``."""
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exc:  # argparse has already printed help or an error
        return exc.code
    try:
        private_dir = args.private_dir or load_settings().private_dir
        private_dir = private_dir.resolve()
        repo_root = find_repo_root()
        # The staging folder may be a link that leads somewhere else.
        staging = (private_dir / STAGING_FOLDER).resolve()
        refusal = check_private_dir(private_dir, repo_root) or check_private_dir(
            staging, repo_root
        )
    except ValidationError as exc:
        refusal = _describe_invalid_settings(exc)
    except UnicodeDecodeError:
        refusal = "the .env file is not valid UTF-8"
    except OSError as exc:
        refusal = (
            f"cannot check the settings and private folder ({type(exc).__name__}); "
            "nothing was read or written"
        )
    except RuntimeError as exc:  # no repo root
        refusal = str(exc)
    if refusal is not None:
        _say(f"error: {refusal}", sys.stderr)
        return EXIT_REFUSED

    requested = [
        source for source in SOURCES if not args.sources or source.name in args.sources
    ]
    # A list, so that every source runs even after one has failed.
    complete = [_run_source(source, private_dir) for source in requested]
    return EXIT_OK if all(complete) else EXIT_INCOMPLETE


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
        except FileNotFoundError:
            continue
    else:
        return None
    if IGNORED_FOLDER in private_dir.relative_to(ancestor).parts:
        return None
    return (
        f"private folder {private_dir} is inside the repository but not under a "
        f'folder named "{IGNORED_FOLDER}"; nothing was read or written'
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m miles.extract",
        description="Import the exports in the private folder into staging files.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "sources",
        nargs="*",
        choices=[source.name for source in SOURCES],
        help="what to import (default: everything)",
    )
    parser.add_argument(
        "--private-dir",
        type=_folder_argument,
        metavar="PATH",
        help="folder holding the exports (default: the MILES_PRIVATE_DIR setting)",
    )
    return parser


def _folder_argument(value: str) -> Path:
    if not value.strip():
        raise argparse.ArgumentTypeError("the path is empty")
    return Path(value)


def _describe_invalid_settings(error: ValidationError) -> str:
    """Name the invalid settings, but not their values, which may be private."""
    names = dict.fromkeys(f"MILES_{item['loc'][0]}".upper() for item in error.errors())
    return f"invalid setting {', '.join(names)} (check the environment and .env)"


def _run_source(source: SourceSpec, private_dir: Path) -> bool:
    """Import and stage one source and print its summary.

    Returns whether it was staged with no file skipped.
    """
    input_folder = private_dir / source.input_folder
    staging_file = private_dir / STAGING_FOLDER / source.staging_file

    def failed(reason: str, folder: Path) -> bool:
        _say(f"{source.name}: FAILED {reason} in {folder}")
        return False

    try:
        document = source.importer(input_folder)
    except SourceFailed as exc:
        return failed(exc.reason, input_folder)
    except OSError as exc:
        return failed(f"cannot read input files ({type(exc).__name__})", input_folder)
    except Exception as exc:
        return failed(f"unexpected error ({type(exc).__name__})", input_folder)

    # A blank sheet is valid CSV, but must not replace good staging.
    if isinstance(document, ChecklistDocument) and not document.courses:
        return failed("checklist has no courses", input_folder)

    try:
        result = write_staging(document, staging_file)
    except OSError as exc:
        return failed(
            f"cannot write staging file ({type(exc).__name__})", staging_file.parent
        )
    except Exception as exc:
        return failed(f"unexpected error ({type(exc).__name__})", staging_file.parent)

    for line in _summarise(source.name, document, staging_file, result):
        _say(line)
    return not document.skipped


def _summarise(
    name: str, document: _Document, staging_file: Path, result: WriteResult
) -> list[str]:
    """Return the summary lines of a staged source."""
    if isinstance(document, ChecklistDocument):
        courses = sum(course.code is not None for course in document.courses)
        items = sum(len(course.items) for course in document.courses)
        counts = [_count(1, "file"), _count(courses, "course"), _count(items, "item")]
    else:
        records = len(document.records)
        # Every input file gives either a record or a skipped entry.
        files = records + len(document.skipped)
        counts = [_count(files, "file"), _count(records, "record")]
    counts.append(f"{len(document.skipped)} skipped")
    counts.append(_count(len(document.warnings), "warning"))
    return [
        f"{name}: {', '.join(counts)} -> {staging_file} ({result})",
        *_summarise_warnings(document.warnings),
    ]


def _summarise_warnings(warnings: Sequence[StagingWarning]) -> list[str]:
    """Return one line per warning code, sorted by code."""
    details: defaultdict[str, list[str]] = defaultdict(list)
    for warning in warnings:
        details[warning.code].append(warning.detail)
    lines = []
    for code, values in sorted(details.items()):
        count = str(len(values))
        # One warning covers all the columns, and its detail says how many.
        if code == WARN_SUSPECT_DATE_COLUMNS and all(v.isdecimal() for v in values):
            count = _count(sum(map(int, values)), "column")
        lines.append(f"  {code}: {count}")
    return lines


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _say(line: str, stream: TextIO | None = None) -> None:
    """Print ``line`` as ASCII, so that no console code page can reject it."""
    print(line.encode("ascii", "backslashreplace").decode("ascii"), file=stream)


if __name__ == "__main__":
    sys.exit(main())
