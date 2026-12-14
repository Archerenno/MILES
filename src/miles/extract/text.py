"""Reading exported text: decoding, lines, dates and file order.

Exports are read as bytes. Split their text with :func:`split_lines`, never
``str.splitlines()``, which also splits on U+2028 and other characters that
belong inside a line.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from miles.extract import staging

_UTF8_BOM = b"\xef\xbb\xbf"

_MONTHS = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}

# \s also matches U+202F and U+00A0, which exports put before AM/PM.
_EXPORT_DATE = re.compile(
    r"([0-9]{1,2})\s+([A-Za-z]{3})\s+([0-9]{4})\s+at\s+"
    r"([0-9]{1,2}):([0-9]{2})\s+(AM|PM)"
)

_NUMBERED_STEM = re.compile(r"(.*)-([0-9]+)")


@dataclass(frozen=True, slots=True)
class DecodedText:
    """Text decoded from an export."""

    text: str
    """The text, without a BOM and with every newline as LF."""

    repaired_bytes: int
    """How many bytes were not valid UTF-8; 0 if none."""


def decode_export(data: bytes) -> DecodedText:
    """Decode export bytes as UTF-8, repairing invalid bytes one by one.

    A leading UTF-8 BOM is dropped. Each invalid byte is read as cp1252, or as
    U+FFFD if cp1252 has no character for it; valid text around it is
    unaffected. CRLF and lone CR become LF.
    """
    data = data.removeprefix(_UTF8_BOM)
    parts: list[str] = []
    repaired = 0
    pos = 0
    while True:
        try:
            parts.append(data[pos:].decode("utf-8"))
            break
        except UnicodeDecodeError as exc:
            parts.append(exc.object[: exc.start].decode("utf-8"))
            for value in exc.object[exc.start : exc.end]:
                parts.append(bytes([value]).decode("cp1252", errors="replace"))
            repaired += exc.end - exc.start
            pos += exc.end
    text = "".join(parts).replace("\r\n", "\n").replace("\r", "\n")
    return DecodedText(text=text, repaired_bytes=repaired)


def read_export(path: Path) -> DecodedText:
    """Read and decode one export file. ``OSError`` propagates."""
    return decode_export(path.read_bytes())


def split_lines(text: str) -> list[str]:
    """Split on LF only, so U+2028 and the like stay inside their line.

    Lossless: text ending in a newline gives a last empty string.
    """
    return text.split("\n")


def parse_export_date(value: str) -> datetime | None:
    """Parse ``D Mon YYYY at H:MM AM|PM`` into a naive datetime.

    Any run of Unicode whitespace counts as one space. Month names are English
    whatever the machine's settings. Returns ``None`` if the value doesn't fit.
    """
    match = _EXPORT_DATE.fullmatch(value.strip())
    if match is None:
        return None
    day, month_name, year, hour, minute, half = match.groups()
    month = _MONTHS.get(month_name)
    if month is None or not 1 <= int(hour) <= 12:
        return None
    hour24 = int(hour) % 12 + (12 if half == "PM" else 0)
    try:
        return datetime(int(year), month, int(day), hour24, int(minute))
    except ValueError:
        return None


def list_export_files(folder: Path, suffix: str) -> list[Path]:
    """List the files directly in ``folder`` with ``suffix``, in export order.

    ``suffix`` includes the dot; its case is ignored. Files are ordered by name
    stem, then by the number in a trailing ``-<n>`` (no number counts as 1), so
    ``Export-2.txt`` comes before ``Export-10.txt``.

    Raises ``SourceFailed`` if the folder is missing or holds no such file, so
    the result is never empty.
    """
    if not folder.is_dir():
        raise staging.SourceFailed(staging.REASON_FOLDER_MISSING)
    files = [
        path
        for path in folder.iterdir()
        if path.suffix.lower() == suffix.lower() and path.is_file()
    ]
    if not files:
        raise staging.SourceFailed(staging.REASON_NO_FILES)
    return sorted(files, key=_export_order)


def _export_order(path: Path) -> tuple[str, int, str, str]:
    # The stem breaks ties before the name: "-" sorts before ".", so names alone
    # would put Export-1.txt before Export.txt.
    stem = path.stem
    match = _NUMBERED_STEM.fullmatch(stem)
    base, number = (match[1], int(match[2])) if match else (stem, 1)
    return base, number, stem, path.name
