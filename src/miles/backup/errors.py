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
    PRIVATE_DIR_UNSAFE = "private_dir_unsafe"
    DATABASE_MISSING = "database_missing"
    DATABASE_BUSY = "database_busy"
    SOURCE_UNREADABLE = "source_unreadable"
    SOURCE_CHANGED = "source_changed"
    WRITE_FAILED = "write_failed"
    SET_ID_INVALID = "set_id_invalid"
    DESTINATION_UNREADABLE = "destination_unreadable"
    NAME_TAKEN = "name_taken"
    ARCHIVE_UNSAFE = "archive_unsafe"
    CONTENTS_MISMATCH = "contents_mismatch"
    NEWER_THAN_CODE = "newer_than_code"
    INCOMPLETE_SETTINGS = "incomplete_settings"
    DESTINATION_MISSING = "destination_missing"
    DESTINATION_UNSAFE = "destination_unsafe"
    VERIFY_FAILED = "verify_failed"
    UNEXPECTED = "unexpected"
    STOPPED = "stopped"


class BackupError(Exception):
    """A backup action failed for the reason in ``code``."""

    def __init__(self, code: Failure) -> None:
        super().__init__(code)
        self.code = code
