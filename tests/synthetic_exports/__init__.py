"""Build synthetic exports as bytes, inside a test's ``tmp_path``.

Every value is invented, and no fixture file is committed. Each importer's
builder is its own module in this package; this file holds only what they share.
"""

from datetime import datetime
from pathlib import Path

NNBSP = "\u202f"
"""Narrow no-break space: the character before AM/PM in real exports."""

NBSP = "\u00a0"
"""No-break space."""

LINE_SEP = "\u2028"
"""Line separator: a soft line break inside one exported line."""

_MONTH_NAMES = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def write_export(folder: Path, name: str, data: bytes) -> Path:
    """Write ``data`` unchanged to ``folder/name`` and return the file's path.

    Creates the folder if needed. Raises ``TypeError`` if ``data`` isn't bytes.
    """
    if not isinstance(data, bytes):
        raise TypeError("export data must be bytes")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(data)
    return path


def export_date(value: datetime, *, space: str = NNBSP) -> str:
    """Format a date as exports do: ``3 Jun 2031 at 7:02<space>PM``."""
    month = _MONTH_NAMES[value.month - 1]
    hour = value.hour % 12 or 12
    half = "PM" if value.hour >= 12 else "AM"
    return f"{value.day} {month} {value.year} at {hour}:{value.minute:02d}{space}{half}"
