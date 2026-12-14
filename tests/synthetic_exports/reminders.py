"""Build synthetic Apple Reminders exports. Every value is invented."""

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from synthetic_exports import export_date, write_export

DEFAULT_CREATED = export_date(datetime(2031, 12, 5, 20, 41))


def reminder_export(
    *,
    list_name: str = "Example list",
    title: str = "Example task",
    due: str = "",
    created: str = DEFAULT_CREATED,
    tags: Sequence[str] = (),
    parent: str = "",
    notes: str = "",
) -> bytes:
    """Build one reminder's file, laid out as real exports are.

    Values are written as given. There is no final newline.
    """
    lines = [
        "=== REMINDER",
        f"List: {list_name}",
        f"Title: {title}",
        f"Due: {due}",
        f"Created: {created}",
        "Tags: " + "\n".join(tags),
        f"Parent: {parent}",
        f"Notes: {notes}",
    ]
    return "\n".join(lines).encode("utf-8")


def reminder_file_name(number: int) -> str:
    """Name of the ``number``-th file: only the first has no number."""
    return "RemindersExport.txt" if number == 1 else f"RemindersExport-{number}.txt"


def write_reminders(folder: Path, exports: Sequence[bytes]) -> list[Path]:
    """Write ``exports`` to ``folder`` in order, named as real exports are."""
    return [
        write_export(folder, reminder_file_name(number), data)
        for number, data in enumerate(exports, start=1)
    ]
