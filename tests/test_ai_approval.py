"""Approving a system change, and recovering one a crash left half done.

Every document here is invented.
"""

import hashlib
import logging
import os
import re
import sys
import threading
import traceback
from codecs import BOM_UTF8
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlmodel import Session, select

from miles.ai import approval, changes, editable_files
from miles.ai.approval import (
    DocumentBusy,
    DocumentChanged,
    InvalidAfterText,
    approve,
    change_page,
    open_change,
    recover,
)
from miles.ai.documents import MAX_DOCUMENT_BYTES
from miles.api import create_app
from miles.config import Settings
from miles.db.activity import ActivityEntry
from miles.db.migrate import migrate_to_head
from miles.db.system_change import SystemChange

SECRET = "Invented private words"
KEY = "lamps.md"
ORIGINAL = BOM_UTF8 + b"# Lamps\r\n\r\nFirst rule.\r\nOld rule.\nLast rule.\rEnd"
AFTER = f"{SECRET}.\n"
APPLIED = ORIGINAL.replace(b"Old rule.", SECRET.encode() + b".")
# The ending of the line before the range is used for the new lines.
APPLIED = APPLIED.replace(b".\nLast", b".\r\nLast")


class Crash(BaseException):
    """Stands for the process dying: nothing in the product catches it."""


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    migrate_to_head(settings)
    return engine


@pytest.fixture
def document(settings: Settings) -> Path:
    path = settings.private_dir / "systems" / KEY
    path.parent.mkdir(parents=True)
    path.write_bytes(ORIGINAL)
    return path


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _draft(engine: Engine, **values: Any) -> int:
    draft: dict[str, Any] = {
        "request_text": SECRET,
        "message_id": None,
        "document_key": KEY,
        "document_title": "Lamps",
        "heading_path": ["Lamps"],
        "start_line": 4,
        "before_line_count": 1,
        "before_text": "Old rule.\n",
        "after_text": AFTER,
        "conflicts": [],
        "checked_headings": [["Lamps"]],
        "downgraded": False,
        "base_sha256": _sha(ORIGINAL),
    }
    with Session(engine) as session:
        change_id = changes.add_draft(session, changes.Draft(**{**draft, **values})).id
        session.commit()
    assert change_id is not None
    return change_id


def _row(engine: Engine, change_id: int) -> SystemChange:
    with Session(engine) as session:
        return session.get_one(SystemChange, change_id)


def _entries(engine: Engine) -> list[tuple[str, str | None, str | None, str | None]]:
    with Session(engine) as session:
        return [
            (entry.kind, entry.item_type, entry.item_id, entry.note)
            for entry in session.exec(select(ActivityEntry))
        ]


def _entry(change_id: int) -> tuple[str, str, str, None]:
    return ("system_change_applied", "system_change", str(change_id), None)


def _copies(settings: Settings) -> list[Path]:
    folder = settings.private_dir / "system-history"
    return sorted(folder.iterdir()) if folder.is_dir() else []


def _assert_untouched_draft(
    settings: Settings, engine: Engine, change_id: int, document: Path
) -> None:
    row = _row(engine, change_id)
    assert (row.status, row.after_sha256, row.copy_name) == ("draft", None, None)
    assert row.decided_at is None
    assert document.read_bytes() == ORIGINAL
    assert _entries(engine) == []


# Approving


def test_approval_changes_only_the_approved_line(
    settings: Settings, db: Engine, document: Path
) -> None:
    change_id = _draft(db)

    applied = approve(settings, db, change_id, AFTER)

    assert document.read_bytes() == APPLIED
    assert applied.status == "applied"
    assert applied.decided_at is not None
    assert applied.after_text == AFTER
    assert applied.owner_edited is False
    assert applied.after_sha256 == _sha(APPLIED)
    assert _row(db, change_id).status == "applied"
    assert _entries(db) == [_entry(change_id)]
    [copy] = _copies(settings)
    assert copy.read_bytes() == ORIGINAL
    assert copy.name == applied.copy_name
    assert re.fullmatch(rf"\d{{8}}T\d{{12}}Z-{change_id}-apply\.bak", copy.name)
    assert list(document.parent.iterdir()) == [document]


def test_the_owners_text_replaces_the_draft(
    settings: Settings, db: Engine, document: Path
) -> None:
    change_id = _draft(db)

    applied = approve(settings, db, change_id, "One.\r\nTwo.")

    assert applied.after_text == "One.\nTwo.\n"
    assert applied.owner_edited is True
    assert document.read_bytes() == ORIGINAL.replace(
        b"Old rule.\n", b"One.\r\nTwo.\r\n"
    )


def test_another_line_ending_is_not_an_edit(
    settings: Settings, db: Engine, document: Path
) -> None:
    applied = approve(settings, db, _draft(db), f"{SECRET}.\r\n")

    assert applied.owner_edited is False


def test_a_line_can_be_removed(settings: Settings, db: Engine, document: Path) -> None:
    approve(settings, db, _draft(db), "")

    assert document.read_bytes() == ORIGINAL.replace(b"Old rule.\n", b"")


@pytest.mark.parametrize(
    "after_text",
    [
        "Old rule.\n",
        "Old rule.",
        f"{SECRET}\0",
        f"{SECRET}\ud800",
        "x" * MAX_DOCUMENT_BYTES,
    ],
    ids=["same", "same-without-ending", "nul", "surrogate", "too-large"],
)
def test_text_that_cannot_be_applied_writes_nothing(
    settings: Settings, db: Engine, document: Path, after_text: str
) -> None:
    change_id = _draft(db)

    with pytest.raises(InvalidAfterText) as caught:
        approve(settings, db, change_id, after_text)

    assert SECRET not in "".join(traceback.format_exception(caught.value))
    _assert_untouched_draft(settings, db, change_id, document)
    assert _copies(settings) == []


@pytest.mark.parametrize("fate", ["edited", "gone", "not-utf8", "linked"])
def test_a_changed_document_is_not_written(
    settings: Settings, db: Engine, document: Path, tmp_path: Path, fate: str
) -> None:
    change_id = _draft(db)
    now: bytes | None = ORIGINAL + b"!"
    if fate == "edited":
        document.write_bytes(now)
    elif fate == "gone":
        document.unlink()
        now = None
    elif fate == "not-utf8":
        now = b"\xff"
        document.write_bytes(now)
    else:
        target = tmp_path / "elsewhere.md"
        target.write_bytes(ORIGINAL)
        document.unlink()
        try:
            document.symlink_to(target)
        except OSError:
            pytest.skip("file links can't be made here")
        now = ORIGINAL

    with pytest.raises(DocumentChanged):
        approve(settings, db, change_id, AFTER)

    assert (document.read_bytes() if document.exists() else None) == now
    assert _row(db, change_id).status == "draft"
    assert _row(db, change_id).copy_name is None
    assert _copies(settings) == []
    assert _entries(db) == []


def test_a_document_saved_during_approval_is_kept(
    settings: Settings,
    db: Engine,
    document: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    change_id = _draft(db)
    create = approval.create_bytes_atomic

    def save_meanwhile(path: Path, data: bytes) -> None:
        create(path, data)
        document.write_bytes(b"Saved in another program.\n")

    monkeypatch.setattr(approval, "create_bytes_atomic", save_meanwhile)

    with pytest.raises(DocumentChanged):
        approve(settings, db, change_id, AFTER)

    assert document.read_bytes() == b"Saved in another program.\n"
    assert _row(db, change_id).status == "draft"
    assert _entries(db) == []


@pytest.mark.parametrize("step", ["create_bytes_atomic", "write_bytes_atomic"])
def test_an_os_error_returns_the_row_to_draft(
    settings: Settings,
    db: Engine,
    document: Path,
    monkeypatch: pytest.MonkeyPatch,
    step: str,
) -> None:
    change_id = _draft(db)

    def locked(*_args: object) -> None:
        raise PermissionError(f"{SECRET} is in use")

    with monkeypatch.context() as patch:
        patch.setattr(approval, step, locked)
        with pytest.raises(DocumentBusy) as caught:
            approve(settings, db, change_id, "Owner's own.\n")

    assert SECRET not in "".join(traceback.format_exception(caught.value))
    _assert_untouched_draft(settings, db, change_id, document)
    assert len(_copies(settings)) == (step == "write_bytes_atomic")
    # It can be approved again, and is still known to be the owner's text.
    assert approve(settings, db, change_id, "Owner's own.\n").owner_edited is True


def test_a_failed_replace_leaves_the_document(
    settings: Settings,
    db: Engine,
    document: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    change_id = _draft(db)

    def locked(*_args: object) -> None:
        raise PermissionError("in use")

    monkeypatch.setattr(os, "replace", locked)

    with pytest.raises(DocumentBusy):
        approve(settings, db, change_id, AFTER)

    _assert_untouched_draft(settings, db, change_id, document)
    assert list(document.parent.iterdir()) == [document]


def test_a_copy_never_replaces_a_file(
    settings: Settings,
    db: Engine,
    document: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    change_id = _draft(db)
    now = approval.base.utc_now()
    monkeypatch.setattr(approval.base, "utc_now", lambda: now)
    folder = settings.private_dir / "system-history"
    folder.mkdir()
    taken = folder / f"{now.strftime('%Y%m%dT%H%M%S%fZ')}-{change_id}-apply.bak"
    taken.write_bytes(b"An earlier copy.")

    with pytest.raises(DocumentBusy):
        approve(settings, db, change_id, AFTER)

    assert taken.read_bytes() == b"An earlier copy."
    _assert_untouched_draft(settings, db, change_id, document)


def test_a_history_folder_that_leads_elsewhere_gets_no_copy(
    settings: Settings, db: Engine, document: Path
) -> None:
    change_id = _draft(db)
    folder = settings.private_dir / "system-history"
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(document.parent), str(folder))
    else:
        folder.symlink_to(document.parent, target_is_directory=True)

    with pytest.raises(DocumentBusy):
        approve(settings, db, change_id, AFTER)

    assert list(document.parent.iterdir()) == [document]
    _assert_untouched_draft(settings, db, change_id, document)


def test_an_unsafe_history_folder_gets_no_copy(
    settings: Settings,
    db: Engine,
    document: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    change_id = _draft(db)
    monkeypatch.setattr(approval, "check_private_dir", lambda *_: "unsafe")

    with pytest.raises(DocumentBusy):
        approve(settings, db, change_id, AFTER)

    assert _copies(settings) == []
    _assert_untouched_draft(settings, db, change_id, document)


def test_only_a_draft_can_be_approved(
    settings: Settings, db: Engine, document: Path
) -> None:
    change_id = _draft(db)
    approve(settings, db, change_id, AFTER)

    with pytest.raises(changes.StaleChange):
        approve(settings, db, change_id, "Again.\n")
    with pytest.raises(changes.ChangeNotFound):
        approve(settings, db, change_id + 1, AFTER)

    assert document.read_bytes() == APPLIED
    assert len(_copies(settings)) == 1
    assert _entries(db) == [_entry(change_id)]


def test_a_draft_discarded_meanwhile_is_not_written(
    settings: Settings,
    db: Engine,
    document: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    change_id = _draft(db)
    edited = approval._edited

    def discard_meanwhile(*args: Any) -> bytes:
        with Session(db) as session:
            changes.discard(session, change_id)
            session.commit()
        return edited(*args)

    monkeypatch.setattr(approval, "_edited", discard_meanwhile)

    with pytest.raises(changes.StaleChange):
        approve(settings, db, change_id, AFTER)

    assert document.read_bytes() == ORIGINAL
    assert _row(db, change_id).status == "discarded"
    assert _copies(settings) == []


# Stopping after each step


def _die(*_args: object, **_kwargs: object) -> None:
    raise Crash


def _after(work: Callable[..., Any]) -> Callable[..., None]:
    def run(*args: Any, **kwargs: Any) -> None:
        work(*args, **kwargs)
        raise Crash

    return run


def _die_moving_to(status: str, *, done: bool) -> Callable[..., Any]:
    move = changes.move

    def run(
        session: Session, change_id: int, expected: str, new: str, **values: Any
    ) -> bool:
        if new != status:
            return move(session, change_id, expected, new, **values)
        if done:
            move(session, change_id, expected, new, **values)
        raise Crash

    return run


# Where the process dies, what that leaves, and what recovery makes of it.
CRASHES = {
    "before applying": (
        changes, "move", _die_moving_to("applying", done=False),
        "draft", ORIGINAL, 0, "draft",
    ),
    "after applying": (
        changes, "move", _die_moving_to("applying", done=True),
        "applying", ORIGINAL, 0, "draft",
    ),
    "after the copy": (
        approval, "create_bytes_atomic", _after(approval.create_bytes_atomic),
        "applying", ORIGINAL, 1, "draft",
    ),
    "after the write": (
        approval, "write_bytes_atomic", _after(approval.write_bytes_atomic),
        "applying", APPLIED, 1, "applied",
    ),
    "after applied": (
        changes, "move", _die_moving_to("applied", done=True),
        "applied", APPLIED, 1, "applied",
    ),
    "before the entry": (
        approval, "_record_applied", _die,
        "applied", APPLIED, 1, "applied",
    ),
}  # fmt: skip


@pytest.mark.parametrize("stop", CRASHES)
def test_a_crash_is_recovered(
    settings: Settings,
    db: Engine,
    document: Path,
    monkeypatch: pytest.MonkeyPatch,
    stop: str,
) -> None:
    where, name, fault, left, data, copies, final = CRASHES[stop]
    change_id = _draft(db)

    with monkeypatch.context() as patch:
        patch.setattr(where, name, fault)
        with pytest.raises(Crash):
            approve(settings, db, change_id, AFTER)

    assert _row(db, change_id).status == left
    assert document.read_bytes() == data
    assert len(_copies(settings)) == copies
    assert _entries(db) == []

    for _twice in range(2):
        recover(settings, db)
        assert _row(db, change_id).status == final
        assert document.read_bytes() == data
        # Only a row that recovery itself made applied gets the entry.
        recovered = left == "applying" and final == "applied"
        assert _entries(db) == ([_entry(change_id)] if recovered else [])
    assert (_row(db, change_id).decided_at is None) == (final == "draft")


def _half_done(settings: Settings, db: Engine, monkeypatch: pytest.MonkeyPatch) -> int:
    """A row left ``applying``, with the document as it was."""
    change_id = _draft(db)
    with monkeypatch.context() as patch:
        patch.setattr(approval, "create_bytes_atomic", _die)
        with pytest.raises(Crash):
            approve(settings, db, change_id, AFTER)
    assert _row(db, change_id).status == "applying"
    return change_id


@pytest.mark.parametrize("fate", ["edited", "gone"])
def test_an_unknown_document_needs_a_check(
    settings: Settings,
    db: Engine,
    document: Path,
    monkeypatch: pytest.MonkeyPatch,
    fate: str,
) -> None:
    change_id = _half_done(settings, db, monkeypatch)
    if fate == "edited":
        document.write_bytes(b"Something else.\n")
    else:
        document.unlink()

    recover(settings, db)

    row = _row(db, change_id)
    assert row.status == "needs_check"
    assert row.copy_name is not None
    assert row.decided_at is not None
    assert _entries(db) == []
    with pytest.raises(changes.StaleChange):
        approve(settings, db, change_id, AFTER)


@pytest.mark.parametrize("read", ["open", "list", "approve"])
def test_reads_recover_first(
    settings: Settings,
    db: Engine,
    document: Path,
    monkeypatch: pytest.MonkeyPatch,
    read: str,
) -> None:
    change_id = _half_done(settings, db, monkeypatch)
    document.write_bytes(APPLIED)

    if read == "open":
        assert open_change(settings, db) is None
    elif read == "list":
        [listed] = change_page(settings, db).changes
        assert (listed.change.status, listed.can_undo) == ("applied", True)
    else:
        with pytest.raises(changes.StaleChange):
            approve(settings, db, change_id, AFTER)

    assert _row(db, change_id).status == "applied"
    assert _entries(db) == [_entry(change_id)]


def test_approval_recovers_its_own_half_done_row(
    settings: Settings,
    db: Engine,
    document: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    change_id = _half_done(settings, db, monkeypatch)

    assert approve(settings, db, change_id, AFTER).status == "applied"
    assert document.read_bytes() == APPLIED


def test_starting_the_app_recovers(
    settings: Settings,
    db: Engine,
    document: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    change_id = _half_done(settings, db, monkeypatch)
    document.write_bytes(APPLIED)

    with TestClient(create_app(settings, calendar_auto_pull=False)):
        assert _row(db, change_id).status == "applied"


def test_a_recovery_problem_never_stops_the_start(
    settings: Settings,
    db: Engine,
    document: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    change_id = _half_done(settings, db, monkeypatch)

    def fail(*_args: object) -> None:
        raise RuntimeError(SECRET)

    monkeypatch.setattr(approval, "load_editable_document", fail)

    with (
        caplog.at_level(logging.WARNING),
        TestClient(create_app(settings, calendar_auto_pull=False)),
    ):
        pass

    assert "System change recovery failed: RuntimeError" in caplog.text
    assert SECRET not in caplog.text
    assert _row(db, change_id).status == "applying"


def test_recovery_waits_for_a_write_in_progress(
    settings: Settings,
    db: Engine,
    document: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    change_id = _draft(db)
    write = approval.write_bytes_atomic
    other = threading.Thread(target=recover, args=(settings, db))
    waited: list[bool] = []

    def recover_meanwhile(path: Path, data: bytes) -> None:
        other.start()
        other.join(timeout=0.5)
        waited.append(other.is_alive())
        write(path, data)

    monkeypatch.setattr(approval, "write_bytes_atomic", recover_meanwhile)

    approve(settings, db, change_id, AFTER)
    other.join(timeout=10)

    assert waited == [True]
    assert _row(db, change_id).status == "applied"
    assert _entries(db) == [_entry(change_id)]


def test_a_database_failure_after_the_write_is_recovered(
    settings: Settings, db: Engine, document: Path
) -> None:
    change_id = _draft(db)
    with db.begin() as connection:
        connection.execute(
            text(
                "CREATE TRIGGER no_applied BEFORE UPDATE ON system_change"
                " WHEN new.status = 'applied' BEGIN SELECT RAISE(ABORT, 'no'); END"
            )
        )

    with pytest.raises(changes.ChangeStoreFailed) as caught:
        approve(settings, db, change_id, AFTER)
    recover(settings, db)  # Still failing: it must not raise.

    assert SECRET not in "".join(traceback.format_exception(caught.value))
    assert _row(db, change_id).status == "applying"
    assert document.read_bytes() == APPLIED

    with db.begin() as connection:
        connection.execute(text("DROP TRIGGER no_applied"))
    recover(settings, db)

    assert _row(db, change_id).status == "applied"
    assert _entries(db) == [_entry(change_id)]


def test_nothing_private_is_logged(
    settings: Settings,
    db: Engine,
    document: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG, logger=approval.__name__):
        with caplog.at_level(logging.DEBUG, logger=editable_files.__name__):
            approve(settings, db, _draft(db), AFTER)

    assert SECRET not in caplog.text
    assert KEY not in caplog.text
