"""Build synthetic Apple Notes exports: one text file per note."""

from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

from synthetic_exports import LINE_SEP, NBSP, NNBSP, export_date, write_export

MARKERS = ("⁃", "•", "◦", "✓", "–", "-", "1.")
"""Every list marker real notes use."""

LAYOUTS = tuple((leading, gap) for leading in ("\t", "") for gap in ("\t", "\t\t", " "))
"""What real notes have before and after a marker."""


def note_bytes(
    title: str,
    *,
    folder: str | None = "Notes",
    created: datetime | str | None = None,
    modified: datetime | str | None = None,
    extra_headers: Mapping[str, str] | None = None,
    body: str = "",
    blank_line: bool = True,
    final_newline: bool = True,
    space: str = NNBSP,
    newline: str = "\n",
) -> bytes:
    """Return one note file as UTF-8.

    ``None`` leaves a header line out. A date is a ``datetime``, written as
    exports do with ``space`` before AM/PM, or ready-made text. ``blank_line``
    is the empty line after the header.
    """
    lines = [f"# {title}"]
    if folder is not None:
        lines.append(f"Folder: {folder}")
    for label, value in (("Created", created), ("Modified", modified)):
        if isinstance(value, datetime):
            value = export_date(value, space=space)
        if value is not None:
            lines.append(f"{label}: {value}")
    for label, value in (extra_headers or {}).items():
        lines.append(f"{label}: {value}")
    if blank_line:
        lines.append("")
    if body:
        lines.append(body)
    text = "\n".join(lines) + ("\n" if final_newline else "")
    return text.replace("\n", newline).encode("utf-8")


def write_sample_notes(folder: Path) -> list[Path]:
    """Write a small set of valid notes to ``folder`` and return their paths.

    Every file gives a record; one needs its encoding repaired.
    """
    created = datetime(2031, 6, 3, 19, 2)
    modified = datetime(2031, 11, 14, 10, 15)

    def note(title: str, body: str = "") -> bytes:
        return note_bytes(title, created=created, modified=modified, body=body)

    every_list_line = "\n".join(
        f"{leading}{marker}{gap}Example item"
        for marker in MARKERS
        for leading, gap in LAYOUTS
    )
    special = f"Soft{LINE_SEP}break\n\nFixed{NBSP}space \nTrailing spaces  "
    files = {
        "NotesExport.txt": note("Example note", "Intro line\n\t⁃\tFirst point"),
        "NotesExport-2.txt": note("Example title only"),
        "NotesExport-3.txt": note("Example repeated title", "First example"),
        "NotesExport-4.txt": note("Example repeated title", "Second example"),
        "NotesExport-5.txt": note("Example lists", every_list_line),
        # No number 6: real exports have a gap too.
        "NotesExport-7.txt": note("Example spaces", special),
        "NotesExport-8.txt": note("Example damage", "\t•\tIt@s fine").replace(
            b"@", b"\x92"
        ),
        "NotesExport-9.txt": note("Example cut-off ti…", "Example cut-off title"),
        "NotesExport-10.txt": note("Example last note", "Last example"),
        "Example sheet.txt": note_bytes(
            "Example sheet",
            extra_headers={"Source": "an invented page"},
            body="1. First step\n2. Second step",
        ),
    }
    return [write_export(folder, name, data) for name, data in files.items()]
