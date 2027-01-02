"""Apply an approved system change to its document, and recover from a crash.

:func:`approve` is the only code that overwrites a system document. The order of
its steps is what keeps the document safe: the row says what is about to happen
and a full copy of the old bytes exists before the document changes. A row left
``applying`` by a crash is settled by :func:`recover`, from the document's hash.

One lock covers both, so recovery never reads a write in progress.

The texts, keys and file names are private: nothing here logs them or puts them
in an error.
"""

import hashlib
import logging
import os
import threading

from sqlalchemy import Engine
from sqlmodel import Session

from miles.activity.recorder import record
from miles.ai import changes
from miles.ai.documents import MAX_DOCUMENT_BYTES
from miles.ai.editable import EditError, lines_to_text, replace_lines, text_to_lines
from miles.ai.editable_files import EditableDocument, load_editable_document
from miles.config import Settings, find_repo_root
from miles.db import base
from miles.db.system_change import SystemChange
from miles.privatefiles import (
    check_private_dir,
    create_bytes_atomic,
    write_bytes_atomic,
)

HISTORY_DIR = "system-history"
"""Folder for previous-version copies, inside the private folder."""

_APPLIED_KIND = "system_change_applied"

_LOCK = threading.Lock()
"""One write or recovery at a time in this process."""

_logger = logging.getLogger(__name__)


class DocumentChanged(Exception):
    """The document isn't the one the draft was made from. Nothing was written."""

    code = "document_changed"

    def __init__(self) -> None:
        super().__init__("the document changed after the draft was made")


class DocumentBusy(Exception):
    """The copy or the write failed. The document is as it was."""

    code = "document_busy"

    def __init__(self) -> None:
        super().__init__("the document couldn't be written")


class InvalidAfterText(Exception):
    """The new lines can't be applied. Nothing was written."""

    code = "validation_failed"

    def __init__(self, message: str) -> None:
        """``message`` is fixed text."""
        super().__init__(message)


def approve(
    settings: Settings, engine: Engine, change_id: int, after_text: str
) -> SystemChange:
    """Write the draft ``change_id`` to its document with ``after_text`` as the
    new lines, and return the applied change.

    Raises :class:`~miles.ai.changes.ChangeNotFound`,
    :class:`~miles.ai.changes.StaleChange` when it is no longer a draft,
    :class:`InvalidAfterText`, :class:`DocumentChanged`, :class:`DocumentBusy`
    and :class:`~miles.ai.changes.ChangeStoreFailed`. After the last, the row may
    be left ``applying`` for :func:`recover` to settle.
    """
    with _LOCK:
        _recover_safely(settings, engine)
        with Session(engine, expire_on_commit=False) as session:
            applied = _apply(settings, session, change_id, after_text)
    # After the session has closed: an open write would lose the entry.
    _record_applied(engine, change_id)
    return applied


def recover(settings: Settings, engine: Engine) -> None:
    """Settle a change that a crash left ``applying``. Never raises."""
    with _LOCK:
        _recover_safely(settings, engine)


def open_change(settings: Settings, engine: Engine) -> SystemChange | None:
    """:func:`miles.ai.changes.read_open`, after recovery."""
    recover(settings, engine)
    with Session(engine) as session:
        return changes.read_open(session)


def change_page(
    settings: Settings, engine: Engine, *, before: int | None = None
) -> changes.ChangePage:
    """:func:`miles.ai.changes.list_changes`, after recovery."""
    recover(settings, engine)
    with Session(engine) as session:
        return changes.list_changes(session, before=before)


def _apply(
    settings: Settings, session: Session, change_id: int, after_text: str
) -> SystemChange:
    """Steps 1 to 6 of the approval."""
    row = changes.get_change(session, change_id)
    if row.status != "draft":
        raise changes.StaleChange(change_id)
    document = _unchanged_document(settings, row)
    if document is None:
        raise DocumentChanged
    new_lines = text_to_lines(after_text)
    after_text = lines_to_text(new_lines)
    data = document.document.data
    new_data = _edited(data, row, new_lines, after_text)
    copy_name = f"{base.utc_now().strftime('%Y%m%dT%H%M%S%fZ')}-{change_id}-apply.bak"
    owner_edited = row.owner_edited or after_text != row.after_text
    # End the read, so the update below doesn't have to upgrade its lock.
    session.commit()

    if not changes.move(
        session,
        change_id,
        "draft",
        "applying",
        after_text=after_text,
        owner_edited=owner_edited,
        after_sha256=hashlib.sha256(new_data).hexdigest(),
        copy_name=copy_name,
    ):
        raise changes.StaleChange(change_id)

    failed = False
    current = None
    try:
        _write_copy(settings, copy_name, data)
        # Another program may have saved the document since the first read.
        current = _unchanged_document(settings, row)
        if current is not None:
            write_bytes_atomic(current.path, new_data)
    except OSError:
        failed = True
    # Raised out here, so the error that names a file isn't chained to these.
    if failed or current is None:
        _back_to_draft(session, change_id)
        raise DocumentBusy if failed else DocumentChanged

    changes.move(session, change_id, "applying", "applied", decided_at=base.utc_now())
    return changes.get_change(session, change_id)


def _unchanged_document(
    settings: Settings, row: SystemChange
) -> EditableDocument | None:
    """The document of ``row``, if it is still editable and as drafted."""
    document = load_editable_document(settings, row.document_key)
    if document is None or document.document.sha256 != row.base_sha256:
        return None
    return document


def _edited(
    data: bytes, row: SystemChange, new_lines: tuple[str, ...], after_text: str
) -> bytes:
    """``data`` with the change of ``row`` made."""
    if after_text == row.before_text:
        raise InvalidAfterText("the new lines are the same as the old ones")
    if "\0" in after_text:
        raise InvalidAfterText("a new line holds a character no text file holds")
    try:
        new_data = replace_lines(data, row.start_line, row.before_line_count, new_lines)
    except EditError as error:
        problem = str(error)  # Fixed text.
    else:
        if len(new_data) > MAX_DOCUMENT_BYTES:
            raise InvalidAfterText("the document would be too large")
        return new_data
    raise InvalidAfterText(problem)


def _write_copy(settings: Settings, name: str, data: bytes) -> None:
    """Keep ``data`` as the new file ``name`` in the history folder.

    Raises ``OSError``, also when the folder isn't a safe place for it.
    """
    try:
        folder = settings.private_dir.resolve() / HISTORY_DIR
        resolved = folder.resolve()
    except RuntimeError:
        raise OSError("the history folder can't be resolved") from None
    if (
        os.path.isjunction(folder)
        or os.path.normcase(resolved) != os.path.normcase(folder)
        or check_private_dir(resolved, find_repo_root()) is not None
    ):
        raise OSError("the history folder isn't safe to write to")
    folder.mkdir(parents=True, exist_ok=True)
    create_bytes_atomic(folder / name, data)


def _back_to_draft(session: Session, change_id: int) -> None:
    try:
        changes.move(
            session,
            change_id,
            "applying",
            "draft",
            after_sha256=None,
            copy_name=None,
        )
    except changes.ChangeStoreFailed as error:
        # The document is unchanged, so recovery will make it a draft.
        _logger.warning("A system change stays half done: %s", error.error_type)


def _recover_safely(settings: Settings, engine: Engine) -> None:
    """Recover with the lock held."""
    failure = None
    try:
        settled = _settle(settings, engine)
        if settled is not None:
            _record_applied(engine, settled)
    except Exception as error:
        failure = type(error).__name__
    # Logged outside the except block, where the error and its values are gone.
    if failure is not None:
        _logger.warning("System change recovery failed: %s", failure)


def _settle(settings: Settings, engine: Engine) -> int | None:
    """Settle the ``applying`` row, and return its id if it became ``applied``."""
    with Session(engine, expire_on_commit=False) as session:
        row = changes.read_open(session)
        if row is None or row.status != "applying":
            return None
        session.commit()
        document = load_editable_document(settings, row.document_key)
        found = None if document is None else document.document.sha256
        now = base.utc_now()
        if found is not None and found == row.after_sha256:
            if changes.move(session, row.id, "applying", "applied", decided_at=now):
                return row.id
        elif found is not None and found == row.base_sha256:
            _back_to_draft(session, row.id)
        else:
            changes.move(session, row.id, "applying", "needs_check", decided_at=now)
    return None


def _record_applied(engine: Engine, change_id: int) -> None:
    record(engine, _APPLIED_KIND, item=("system_change", str(change_id)))
