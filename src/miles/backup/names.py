"""The name of a backup file: ``miles-<set id>-<UTC time>.milesbackup``.

The set id says which installation made the file.
"""

import re
from datetime import UTC, datetime
from typing import NamedTuple

SET_ID = re.compile(r"[0-9a-f]{8}")
_NAME = re.compile(
    rf"miles-({SET_ID.pattern})-"
    r"([0-9]{4})([0-9]{2})([0-9]{2})T([0-9]{2})([0-9]{2})([0-9]{2})Z"
    r"\.milesbackup"
)


class BackupName(NamedTuple):
    set_id: str
    made_at: datetime


def backup_name(set_id: str, made_at: datetime) -> str:
    """Name the backup of ``set_id`` made at ``made_at``, to the second."""
    if not SET_ID.fullmatch(set_id):
        raise ValueError("not a set id")
    if made_at.utcoffset() is None:
        raise ValueError("the time needs a time zone")
    t = made_at.astimezone(UTC)
    return (
        f"miles-{set_id}-{t.year:04}{t.month:02}{t.day:02}"
        f"T{t.hour:02}{t.minute:02}{t.second:02}Z.milesbackup"
    )


def parse_name(name: str) -> BackupName | None:
    """Return what ``name`` says, or ``None`` if it is not a backup's full name."""
    match = _NAME.fullmatch(name)
    if match is None:
        return None
    set_id, *parts = match.groups()
    try:
        made_at = datetime(*map(int, parts), tzinfo=UTC)
    except ValueError:  # Such as month 13.
        return None
    return BackupName(set_id, made_at)
