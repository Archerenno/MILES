"""Tests for the system change store (synthetic data only)."""

import logging
import threading
import traceback
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlmodel import Session

from miles.ai import changes
from miles.ai.changes import (
    PAGE_SIZE,
    ChangeNotFound,
    ChangeStoreFailed,
    Draft,
    DraftAlreadyOpen,
    StaleChange,
    add_draft,
    discard,
    list_changes,
    read_open,
)
from miles.config import Settings
from miles.db import base
from miles.db.conversation import Conversation
from miles.db.migrate import migrate_to_head
from miles.db.system_change import SystemChange

SECRET = "Synthetic private words"
NOW = datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC)

DRAFT = Draft(
    request_text=SECRET,
    message_id=None,
    document_key="synthetic-key",
    document_title=f"{SECRET} title",
    heading_path=[SECRET, "Part"],
    start_line=3,
    before_line_count=1,
    before_text=f"{SECRET} before",
    after_text=f"{SECRET} after",
    conflicts=[
        {"document_title": "T", "heading_path": ["H"], "line": 2, "found": SECRET}
    ],
    checked_headings=[["One"], ["Two", "Three"]],
    downgraded=True,
    base_sha256="a" * 64,
)


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    migrate_to_head(settings)
    return engine


def _add(engine: Engine, draft: Draft = DRAFT) -> int:
    with Session(engine) as session:
        change_id = add_draft(session, draft).id
        session.commit()
    assert change_id is not None
    return change_id


def _status(engine: Engine, change_id: int) -> str:
    with Session(engine) as session:
        return session.get_one(SystemChange, change_id).status


def _row(engine: Engine, status: str) -> int:
    """A row in ``status``, as later tasks would leave one."""
    change_id = _add(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE system_change SET status = :status, after_sha256 = 'h',"
                " copy_name = 'c.bak' WHERE id = :id"
            ),
            {"status": status, "id": change_id},
        )
    return change_id


def _listed(engine: Engine, before: int | None = None) -> list[tuple[int, bool]]:
    with Session(engine) as session:
        page = list_changes(session, before=before)
        return [(item.change.id, item.can_undo) for item in page.changes]


def test_add_stores_every_field(db: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: NOW)
    change_id = _add(db)
    with Session(db) as session:
        row = session.get_one(SystemChange, change_id)
        assert {name: getattr(row, name) for name in vars(DRAFT)} == vars(DRAFT)
        assert (row.status, row.owner_edited) == ("draft", False)
        assert (row.created_at, row.updated_at) == (NOW, NOW)
        assert row.after_sha256 is row.copy_name is None
        assert row.decided_at is row.undone_at is None


def test_add_is_committed_by_the_caller_with_other_rows(db: Engine) -> None:
    with Session(db) as session:
        session.add(Conversation())
        session.flush()
        add_draft(session, DRAFT)
        # Nothing is committed until the caller does it.
        session.rollback()
    with db.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM system_change")) == 0
        assert connection.scalar(text("SELECT count(*) FROM conversation")) == 0

    with Session(db) as session:
        session.add(Conversation())
        session.flush()
        add_draft(session, DRAFT)
        session.commit()
    with db.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM system_change")) == 1
        assert connection.scalar(text("SELECT count(*) FROM conversation")) == 1


@pytest.mark.parametrize("status", ["draft", "applying", "undoing"])
def test_a_second_open_change_is_refused(db: Engine, status: str) -> None:
    first = _row(db, status)
    with Session(db) as session:
        with pytest.raises(DraftAlreadyOpen) as caught:
            add_draft(session, DRAFT)
        assert caught.value.code == "change_draft_open"
        # The session is still usable.
        assert read_open(session).id == first
    with db.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM system_change")) == 1


def test_two_racing_adds_give_one_draft(db: Engine) -> None:
    second: list[BaseException | int] = []
    started = threading.Event()

    def add_second() -> None:
        started.set()
        try:
            second.append(_add(db))
        except BaseException as error:
            second.append(error)

    with Session(db) as session:
        add_draft(session, DRAFT)
        racer = threading.Thread(target=add_second)
        racer.start()
        assert started.wait(5)
        # The first isn't committed, so the second has to wait for it.
        racer.join(0.5)
        assert racer.is_alive()
        session.commit()
    racer.join(10)

    (outcome,) = second
    assert isinstance(outcome, DraftAlreadyOpen)


@pytest.mark.parametrize("status", ["applied", "undone", "discarded", "needs_check"])
def test_a_closed_change_does_not_block_a_draft(db: Engine, status: str) -> None:
    first = _row(db, status)
    assert _add(db) > first


@pytest.mark.parametrize("status", ["draft", "applying", "undoing"])
def test_read_open_returns_the_open_change(db: Engine, status: str) -> None:
    _row(db, "applied")
    change_id = _row(db, status)
    with Session(db) as session:
        assert read_open(session).id == change_id


def test_read_open_with_nothing_open(db: Engine) -> None:
    for status in ("applied", "undone", "discarded", "needs_check"):
        _row(db, status)
    with Session(db) as session:
        assert read_open(session) is None


def test_discard(db: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    change_id = _add(db)
    monkeypatch.setattr(base, "utc_now", lambda: NOW)
    with Session(db) as session:
        row = discard(session, change_id)
        assert (row.status, row.decided_at, row.updated_at) == ("discarded", NOW, NOW)
        session.rollback()
    assert _status(db, change_id) == "draft"
    with Session(db) as session:
        discard(session, change_id)
        session.commit()
    assert _status(db, change_id) == "discarded"
    assert _listed(db) == []


@pytest.mark.parametrize(
    "status",
    ["applying", "applied", "undoing", "undone", "discarded", "needs_check"],
)
def test_discard_only_from_draft(db: Engine, status: str) -> None:
    change_id = _row(db, status)
    with Session(db) as session:
        with pytest.raises(StaleChange) as caught:
            discard(session, change_id)
        assert caught.value.code == "stale_write"
    assert _status(db, change_id) == status


def test_discard_that_loses_a_race(db: Engine) -> None:
    change_id = _add(db)
    with Session(db) as session:
        # The caller saw a draft before someone else settled it.
        assert read_open(session).status == "draft"
        with Session(db) as other:
            discard(other, change_id)
            other.commit()
        with pytest.raises(StaleChange):
            discard(session, change_id)


@pytest.mark.parametrize("change_id", [0, -1, 99, 2**63])
def test_discard_of_an_unknown_id(db: Engine, change_id: int) -> None:
    draft = _add(db)
    with Session(db) as session, pytest.raises(ChangeNotFound) as caught:
        discard(session, change_id)
    assert caught.value.code == "not_found"
    assert _status(db, draft) == "draft"


def test_list_shows_only_finished_changes_newest_first(db: Engine) -> None:
    rows = [
        _row(db, status) for status in ("applied", "discarded", "undone", "needs_check")
    ]
    _row(db, "draft")
    assert [change_id for change_id, _ in _listed(db)] == [rows[3], rows[2], rows[0]]


@pytest.mark.parametrize(
    ("statuses", "undoable"),
    [
        ([], None),
        (["applied"], 0),
        (["applied", "applied"], 1),
        (["applied", "undone"], None),
        (["undone", "applied"], 1),
        # Neither counts as the newest change.
        (["applied", "needs_check"], 0),
        (["applied", "discarded"], 0),
        (["needs_check"], None),
        (["applied", "draft"], None),
        (["applied", "applying"], None),
        (["applied", "undoing"], None),
    ],
)
def test_can_undo(db: Engine, statuses: list[str], undoable: int | None) -> None:
    rows = [_row(db, status) for status in statuses]
    can = [change_id for change_id, can_undo in _listed(db) if can_undo]
    assert can == ([] if undoable is None else [rows[undoable]])


def test_pages(db: Engine) -> None:
    rows = [_row(db, "applied") for _ in range(PAGE_SIZE + 1)]
    _row(db, "discarded")
    with Session(db) as session:
        first = list_changes(session)
        assert [item.change.id for item in first.changes] == rows[:0:-1]
        assert first.next_before == rows[1]
        last = list_changes(session, before=first.next_before)
    assert PAGE_SIZE == 50
    assert [item.change.id for item in last.changes] == rows[:1]
    assert last.next_before is None
    # The newest change is on the first page, so no later page offers undo.
    assert [item.can_undo for item in first.changes] == [True] + [False] * 49
    assert [item.can_undo for item in last.changes] == [False]


def test_a_full_page_has_no_next(db: Engine) -> None:
    for _ in range(PAGE_SIZE):
        _row(db, "applied")
    with Session(db) as session:
        assert list_changes(session).next_before is None


@pytest.mark.parametrize("before", [0, -1, 2**63])
def test_list_refuses_a_before_that_is_no_id(db: Engine, before: int) -> None:
    with Session(db) as session, pytest.raises(ValueError):
        list_changes(session, before=before)


def _assert_holds_no_text(error: BaseException) -> None:
    shown = "".join(traceback.format_exception(error)) + repr(vars(error))
    assert SECRET not in shown
    assert error.__context__ is None
    assert error.__cause__ is None


@pytest.mark.parametrize(
    "bad",
    [
        # Refused by the database: a foreign key and a check.
        {"message_id": 999},
        {"start_line": -1},
        # Refused while the values are bound.
        {"after_text": f"{SECRET}\ud800"},
        {"conflicts": [{"found": SECRET, "line": object()}]},
    ],
    ids=["foreign-key", "check", "surrogate", "not-json"],
)
def test_a_failed_add_shows_none_of_the_text(
    db: Engine, bad: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with Session(db) as session, pytest.raises(ChangeStoreFailed) as caught:
        add_draft(session, replace(DRAFT, **bad))
    _assert_holds_no_text(caught.value)
    assert SECRET not in caplog.text


@pytest.mark.parametrize(
    "operation",
    [
        lambda session: add_draft(session, DRAFT),
        read_open,
        lambda session: discard(session, 1),
        list_changes,
    ],
    ids=["add", "read", "discard", "list"],
)
def test_every_operation_wraps_a_database_error(db: Engine, operation: Any) -> None:
    with db.begin() as connection:
        connection.execute(text("DROP TABLE system_change"))
    with Session(db) as session, pytest.raises(ChangeStoreFailed) as caught:
        operation(session)
    assert caught.value.error_type == "OperationalError"
    _assert_holds_no_text(caught.value)


def test_no_repr_or_refusal_shows_the_text(db: Engine) -> None:
    assert SECRET not in repr(DRAFT)
    change_id = _row(db, "applied")
    with Session(db) as session:
        assert SECRET not in repr(changes.list_changes(session))
        with pytest.raises(StaleChange) as stale:
            discard(session, change_id)
    _add(db)
    with Session(db) as session, pytest.raises(DraftAlreadyOpen) as open_already:
        add_draft(session, DRAFT)
    for error in (stale.value, open_already.value):
        _assert_holds_no_text(error)
