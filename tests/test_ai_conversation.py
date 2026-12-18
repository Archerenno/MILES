"""Tests for ``miles.ai.conversation`` (synthetic data only)."""

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlmodel import Session, col, select

from miles.ai.conversation import (
    PAGE_SIZE,
    ConversationNotFound,
    MessagePage,
    current_conversation_id,
    delete_conversation,
    read_messages,
)
from miles.config import Settings
from miles.db.ai_call import AICall
from miles.db.conversation import Conversation, Message
from miles.db.migrate import migrate_to_head

UNKNOWN_ID = 9999


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


def _new_conversation(engine: Engine) -> int:
    with Session(engine) as session:
        row = Conversation()
        session.add(row)
        session.commit()
        assert row.id is not None
        return row.id


def _owner(conversation_id: int, **overrides: Any) -> Message:
    values: dict[str, Any] = {
        "conversation_id": conversation_id,
        "role": "owner",
        "text": "Synthetic question",
        "reply_status": "answered",
    }
    return Message(**(values | overrides))


def _add(engine: Engine, row: Message) -> int:
    with Session(engine) as session:
        session.add(row)
        session.commit()
        assert row.id is not None
        return row.id


def _add_exchange(engine: Engine, conversation_id: int) -> list[int]:
    question = _add(engine, _owner(conversation_id))
    reply = Message(
        conversation_id=conversation_id,
        role="miles",
        text="Synthetic answer",
        reply_to_id=question,
        advisory=False,
        outcome="ok",
        context_headings=["Synthetic heading"],
    )
    return [question, _add(engine, reply)]


def _fill(engine: Engine, conversation_id: int, other_id: int, count: int) -> list[int]:
    """Add messages, each followed by one in the other conversation."""
    mine = [_owner(conversation_id) for _ in range(count)]
    with Session(engine) as session:
        for message in mine:
            session.add(message)
            session.flush()
            session.add(_owner(other_id))
            session.flush()
        ids = [message.id for message in mine]
        session.commit()
    return [row_id for row_id in ids if row_id is not None]


def _ids(page: MessagePage) -> list[int | None]:
    return [message.id for message in page.messages]


def _read_back(
    engine: Engine, conversation_id: int, page: MessagePage, **options: int
) -> list[MessagePage]:
    """This page and every older one, newest page first."""
    pages = [page]
    while (before := pages[-1].older_before) is not None:
        assert len(pages) < 200, "paging never ended"
        pages.append(read_messages(engine, conversation_id, before=before, **options))
    return pages


def _in_order(pages: Sequence[MessagePage]) -> list[int | None]:
    return [row_id for page in reversed(pages) for row_id in _ids(page)]


def test_current_conversation_is_the_highest_id(db: Engine) -> None:
    assert current_conversation_id(db) is None
    first = _new_conversation(db)
    assert current_conversation_id(db) == first
    second = _new_conversation(db)
    assert current_conversation_id(db) == second > first


@pytest.mark.parametrize("count", [0, 1, 49, 50, 51, 100, 120])
def test_paging_returns_every_message_once(db: Engine, count: int) -> None:
    other_id, conversation_id = _new_conversation(db), _new_conversation(db)
    ids = _fill(db, conversation_id, other_id, count)
    assert len(ids) == count

    pages = _read_back(db, conversation_id, read_messages(db, conversation_id))
    # Ascending ids overall: each page is in order and older than the one before.
    assert _in_order(pages) == ids == sorted(ids)
    assert all(len(page.messages) == PAGE_SIZE for page in pages[:-1])
    assert len(pages) == max(1, -(-count // PAGE_SIZE))


def test_page_size_is_fifty() -> None:
    assert PAGE_SIZE == 50


def test_new_messages_do_not_change_older_pages(db: Engine) -> None:
    other_id, conversation_id = _new_conversation(db), _new_conversation(db)
    ids = _fill(db, conversation_id, other_id, 12)

    pages = [read_messages(db, conversation_id, limit=5)]
    added = []
    while (before := pages[-1].older_before) is not None:
        added += _add_exchange(db, conversation_id)
        pages.append(read_messages(db, conversation_id, before=before, limit=5))
    assert added
    assert _in_order(pages) == ids

    newest = read_messages(db, conversation_id, limit=5)
    assert _in_order(_read_back(db, conversation_id, newest, limit=5)) == ids + added


def test_every_kind_of_message_is_returned(db: Engine) -> None:
    conversation_id = _new_conversation(db)
    ids = _add_exchange(db, conversation_id)
    ids.append(_add(db, _owner(conversation_id, reply_status="pending")))
    ids.append(
        _add(
            db,
            _owner(
                conversation_id, reply_status="failed", failure_code="synthetic_code"
            ),
        )
    )
    page = read_messages(db, conversation_id)
    assert _ids(page) == ids
    # Every column is still readable now the session has closed.
    assert [(m.role, m.text, m.reply_status) for m in page.messages] == [
        ("owner", "Synthetic question", "answered"),
        ("miles", "Synthetic answer", None),
        ("owner", "Synthetic question", "pending"),
        ("owner", "Synthetic question", "failed"),
    ]
    assert page.messages[1].context_headings == ["Synthetic heading"]
    assert page.messages[0].created_at.tzinfo is not None


@pytest.mark.parametrize("limit", [1, 2, 3, PAGE_SIZE])
def test_smaller_limit(db: Engine, limit: int) -> None:
    other_id, conversation_id = _new_conversation(db), _new_conversation(db)
    ids = _fill(db, conversation_id, other_id, 6)
    page = read_messages(db, conversation_id, limit=limit)
    assert _ids(page) == ids[-limit:]
    pages = _read_back(db, conversation_id, page, limit=limit)
    assert _in_order(pages) == ids


def test_before_the_first_message_is_an_empty_page(db: Engine) -> None:
    conversation_id = _new_conversation(db)
    first = _add(db, _owner(conversation_id))
    page = read_messages(db, conversation_id, before=first)
    assert page == MessagePage([], None)


@pytest.mark.parametrize(
    "options",
    [{"limit": 0}, {"limit": -1}, {"limit": PAGE_SIZE + 1}, {"before": 0}],
    ids=str,
)
def test_bad_page_options_are_refused(db: Engine, options: dict[str, int]) -> None:
    conversation_id = _new_conversation(db)
    with pytest.raises(ValueError, match="must be"):
        read_messages(db, conversation_id, **options)


@pytest.mark.parametrize("operation", [read_messages, delete_conversation])
def test_unknown_conversation(db: Engine, operation: Any) -> None:
    conversation_id = _new_conversation(db)
    _add(db, _owner(conversation_id))
    with pytest.raises(ConversationNotFound) as caught:
        operation(db, UNKNOWN_ID)
    assert isinstance(caught.value, LookupError)
    assert caught.value.conversation_id == UNKNOWN_ID
    assert str(caught.value) == f"no conversation with id {UNKNOWN_ID}"
    assert len(read_messages(db, conversation_id).messages) == 1


def test_delete_removes_the_conversation_and_its_messages(db: Engine) -> None:
    kept_id, deleted_id = _new_conversation(db), _new_conversation(db)
    kept = []
    for _ in range(3):
        _add_exchange(db, deleted_id)
        kept += _add_exchange(db, kept_id)
    with Session(db) as session:
        session.add(
            AICall(
                request_type="chat",
                origin="owner",
                essential=True,
                model="synthetic-model",
                outcome="ok",
                cost_usd_micros=1,
                cost_nzd_micros=2,
                cost_is_estimate=False,
                nzd_per_usd=Decimal("1.80"),
            )
        )
        session.commit()

    def calls() -> list[Any]:
        with db.connect() as connection:
            return list(connection.execute(text("SELECT * FROM ai_call ORDER BY id")))

    calls_before = calls()
    assert len(calls_before) == 1
    delete_conversation(db, deleted_id)

    with Session(db) as session:
        assert list(session.exec(select(Conversation.id))) == [kept_id]
        remaining = session.exec(select(Message.id).order_by(col(Message.id)))
        assert list(remaining) == kept
    assert calls() == calls_before
    with pytest.raises(ConversationNotFound):
        read_messages(db, deleted_id)


def test_deleted_id_is_not_given_to_the_next_conversation(db: Engine) -> None:
    deleted_id = _new_conversation(db)
    _add_exchange(db, deleted_id)
    delete_conversation(db, deleted_id)
    assert current_conversation_id(db) is None

    next_id = _new_conversation(db)
    assert next_id > deleted_id
    assert read_messages(db, next_id) == MessagePage([], None)
