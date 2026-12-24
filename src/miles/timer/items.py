"""The owner's own checklist items, shown before a work block starts.

Every function takes the caller's session. A change sends its statements but never
commits, and holds SQLite's write lock from before it reads until the caller does.

Item text is the owner's private words: no error raised here holds it.
"""

from sqlalchemy import update
from sqlmodel import Session, col, select

from miles.db.timer import ITEM_TEXT_MAX, PresessionItem

BLANK = "blank"
TOO_LONG = "too_long"
BROKEN_CHARACTER = "broken_character"


class InvalidItemText(ValueError):
    """Text that can't be an item. ``reason`` says why; the text isn't held."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"the item text was refused: {reason}")
        self.reason = reason


class ItemNotFound(LookupError):
    """No item has the id."""


class ItemsChanged(Exception):
    """The ids of a reorder aren't exactly those of the stored items."""


def list_items(session: Session) -> list[PresessionItem]:
    """Every item, in the order of display."""
    query = select(PresessionItem).order_by(
        col(PresessionItem.position), col(PresessionItem.id)
    )
    return list(session.exec(query.execution_options(populate_existing=True)))


def add_item(session: Session, text: str) -> PresessionItem:
    """Add an item after all the others."""
    text = _clean(text)
    _lock(session)
    items = list_items(session)
    position = items[-1].position + 1 if items else 1
    item = PresessionItem(text=text, position=position)
    session.add(item)
    session.flush()
    return item


def change_item(session: Session, item_id: int, text: str) -> PresessionItem:
    """Replace an item's text. Its place stays."""
    text = _clean(text)
    item = _locked_item(session, item_id)
    item.text = text
    session.flush()
    return item


def delete_item(session: Session, item_id: int) -> None:
    """Remove an item."""
    session.delete(_locked_item(session, item_id))
    session.flush()


def reorder_items(session: Session, ids: list[int]) -> list[PresessionItem]:
    """Put the items in the order of ``ids``, which names each exactly once."""
    _lock(session)
    stored = {item.id: item for item in list_items(session)}
    if len(ids) != len(stored) or set(ids) != set(stored):
        raise ItemsChanged
    for position, item_id in enumerate(ids, start=1):
        stored[item_id].position = position
    session.flush()
    return [stored[item_id] for item_id in ids]


def _clean(text: str) -> str:
    """``text`` without the blanks at its ends, if it can be an item."""
    # str.strip takes off every Unicode blank; the table's check only the ASCII.
    text = text.strip()
    if not text:
        raise InvalidItemText(BLANK)
    if len(text) > ITEM_TEXT_MAX:
        raise InvalidItemText(TOO_LONG)
    # SQLite's length() stops at NUL, and half a surrogate pair can't be stored.
    if any(char == "\0" or "\ud800" <= char <= "\udfff" for char in text):
        raise InvalidItemText(BROKEN_CHARACTER)
    return text


def _lock(session: Session) -> None:
    # Changes nothing. SQLite takes the write lock even when no row matches.
    session.exec(
        update(PresessionItem)
        .values(updated_at=col(PresessionItem.updated_at))
        .execution_options(synchronize_session=False)
    )


def _locked_item(session: Session, item_id: int) -> PresessionItem:
    _lock(session)
    item = session.get(PresessionItem, item_id, populate_existing=True)
    if item is None:
        raise ItemNotFound
    return item
