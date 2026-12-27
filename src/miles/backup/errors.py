"""Why a backup action failed, as codes from one fixed list.

A code is safe to log and show. It never holds a path, a passphrase or anything
read from a file.
"""

from enum import StrEnum


class Failure(StrEnum):
    """Every failure code of the backup package. New ones are added here."""

    NOT_A_BACKUP = "not_a_backup"
    UNSUPPORTED_VERSION = "unsupported_version"
    WRONG_PASSPHRASE = "wrong_passphrase"
    DAMAGED = "damaged"


class BackupError(Exception):
    """A backup action failed for the reason in ``code``."""

    def __init__(self, code: Failure) -> None:
        super().__init__(code)
        self.code = code
