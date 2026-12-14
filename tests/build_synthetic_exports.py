"""Build a full set of synthetic exports for trying the import command by hand.

Run ``uv run python tests/build_synthetic_exports.py <folder>``, then
``uv run python -m miles.extract --private-dir <folder>``. Every value is invented.
"""

import argparse
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from synthetic_exports import export_date
from synthetic_exports.checklist import write_checklists
from synthetic_exports.notes import write_sample_notes
from synthetic_exports.reminders import reminder_export, write_reminders

REPO_ROOT = Path(__file__).resolve().parent.parent
EXPORT_FOLDERS = ("notes", "reminders", "sheets")


def build_exports(private_dir: Path) -> None:
    """Write ``notes``, ``reminders`` and ``sheets`` into ``private_dir``.

    Every file imports without being skipped.
    """
    write_sample_notes(private_dir / "notes")
    write_reminders(private_dir / "reminders", _reminders())
    write_checklists(private_dir / "sheets")


def _reminders() -> list[bytes]:
    """Return reminders of two interleaved lists and a recurring one."""
    return [
        reminder_export(
            title="Example parent",
            due=export_date(datetime(2031, 12, 8, 9, 30)),
            tags=["exampletag", "anothertag"],
        ),
        reminder_export(list_name="Another list", title="Example errand"),
        reminder_export(
            title="Example child",
            parent="Example parent",
            notes="First example line\n\nLast example line",
        ),
        reminder_export(
            list_name="Another list",
            title="Example purchase",
            due=export_date(datetime(2031, 12, 9)),
        ),
        reminder_export(
            list_name="Recurring",
            title="Example habit",
            due=export_date(datetime(2031, 12, 10, 18, 0)),
        ),
    ]


def main(argv: Sequence[str] | None = None) -> int:
    """Write the exports to the folder named in ``argv`` and return the exit code."""
    parser = argparse.ArgumentParser(description="Build synthetic exports.")
    parser.add_argument("folder", type=Path, help="a folder outside this checkout")
    try:
        folder = parser.parse_args(argv).folder.resolve()
    except SystemExit as exc:  # argparse has already printed help or an error
        return exc.code
    if folder.is_relative_to(REPO_ROOT):
        return _refuse("the folder is inside this checkout")
    if any((folder / name).exists() for name in EXPORT_FOLDERS):
        return _refuse(f"the folder already holds one of: {', '.join(EXPORT_FOLDERS)}")
    build_exports(folder)
    line = f"wrote synthetic exports to {folder}"
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    return 0


def _refuse(reason: str) -> int:
    print(f"error: {reason}; nothing was written", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
