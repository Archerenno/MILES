"""The stored side of system changes: add a draft, read the open one, discard it,
and list past changes. No function here touches a file or calls Claude.

Every function takes the caller's session and only :func:`move` commits. After
an error, roll back or close the session before any other work, because it may
hold SQLite's write lock.

A change's text is private: never log it or put it in an error. A database error
holds the bound values, so none leaves this module: it becomes
:class:`ChangeStoreFailed`, which holds a class name only.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import and_, exists, func, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import aliased
from sqlmodel import Session, col, select

from miles.db import base
from miles.db.system_change import OPEN_STATUSES, SystemChange

PAGE_SIZE = 50
"""Changes in a page of the list."""

LISTED_STATUSES = ("applied", "undone", "needs_check")
"""What the list shows. A discarded draft is never listed."""

_MAX_ID = 2**63 - 1
"""The largest integer SQLite can store."""


class DraftAlreadyOpen(Exception):
    """A change is already open, so no draft was added."""

    code = "change_draft_open"

    def __init__(self) -> None:
        super().__init__("a system change draft is already open")


class ChangeNotFound(LookupError):
    """No change has this id. Holds the id only."""

    code = "not_found"

    def __init__(self, change_id: int) -> None:
        super().__init__(f"no system change with id {change_id}")
        self.change_id = change_id


class StaleChange(Exception):
    """The change is no longer in the state the caller expected."""

    code = "stale_write"

    def __init__(self, change_id: int) -> None:
        super().__init__(f"system change {change_id} has already moved on")
        self.change_id = change_id


class ChangeStoreFailed(Exception):
    """The database failed. ``error_type`` is the class name of its error."""

    def __init__(self, error_type: str) -> None:
        super().__init__(f"the system change store failed: {error_type}")
        self.error_type = error_type


@dataclass(frozen=True)
class Draft:
    """What a new draft holds. The columns of the same names describe each one."""

    request_text: str = field(repr=False)
    message_id: int | None
    document_key: str = field(repr=False)
    document_title: str = field(repr=False)
    heading_path: list[str] = field(repr=False)
    start_line: int
    before_line_count: int
    before_text: str = field(repr=False)
    after_text: str = field(repr=False)
    conflicts: list[dict[str, Any]] = field(repr=False)
    checked_headings: list[list[str]] = field(repr=False)
    downgraded: bool
    base_sha256: str


@dataclass(frozen=True)
class ListedChange:
    """One row of the list."""

    change: SystemChange = field(repr=False)
    can_undo: bool


@dataclass(frozen=True)
class ChangePage:
    """One page of the list, newest first."""

    changes: list[ListedChange]

    next_before: int | None
    """Pass as ``before`` to read the next, older page; ``None`` when there is
    none."""


def _stored[T](work: Callable[[], T]) -> T:
    """Run ``work``, turning any failure into :class:`ChangeStoreFailed`."""
    try:
        return work()
    except Exception as error:
        failed = type(error).__name__
    # Raised out here, so the error and its values aren't attached to this one.
    raise ChangeStoreFailed(failed)


def add_draft(session: Session, draft: Draft) -> SystemChange:
    """Store ``draft`` as the open change and return it.

    Raises :class:`DraftAlreadyOpen`, having added nothing, and
    :class:`ChangeStoreFailed`.
    """
    now = base.utc_now()
    values = {
        **vars(draft),
        "status": "draft",
        "owner_edited": False,
        "created_at": now,
        "updated_at": now,
    }

    def insert_unless_open() -> SystemChange | None:
        # No read first: of two adds that race, the second waits for the first
        # to commit and then inserts nothing.
        added = session.exec(
            insert(SystemChange)
            .values(values)
            .on_conflict_do_nothing()
            .returning(col(SystemChange.id))
        ).scalar_one_or_none()
        return None if added is None else session.get_one(SystemChange, added)

    row = _stored(insert_unless_open)
    if row is None:
        raise DraftAlreadyOpen
    return row


def read_open(session: Session) -> SystemChange | None:
    """The open change, whichever open status it has, or ``None``."""
    query = select(SystemChange).where(col(SystemChange.status).in_(OPEN_STATUSES))
    return _stored(lambda: session.exec(query).one_or_none())


def get_change(session: Session, change_id: int) -> SystemChange:
    """The change ``change_id``, whatever its status.

    Raises :class:`ChangeNotFound` and :class:`ChangeStoreFailed`.
    """
    if not 1 <= change_id <= _MAX_ID:
        raise ChangeNotFound(change_id)
    row = _stored(lambda: session.get(SystemChange, change_id))
    if row is None:
        raise ChangeNotFound(change_id)
    return row


def move(
    session: Session, change_id: int, expected: str, status: str, **values: Any
) -> bool:
    """Turn the change ``change_id`` from ``expected`` into ``status``, set
    ``values`` with it and commit. ``False`` if it was no longer ``expected``.

    The one function here that commits: approval writes a file between two
    changes of status. Raises :class:`ChangeStoreFailed`.
    """
    statement = (
        update(SystemChange)
        .where(col(SystemChange.id) == change_id, col(SystemChange.status) == expected)
        .values(status=status, updated_at=base.utc_now(), **values)
    )

    def run() -> bool:
        moved = session.exec(statement).rowcount == 1
        session.commit()
        return moved

    return _stored(run)


def discard(session: Session, change_id: int) -> SystemChange:
    """Turn the draft ``change_id`` into ``discarded`` and return it.

    Raises :class:`ChangeNotFound`, :class:`StaleChange` when the change is no
    longer a draft, and :class:`ChangeStoreFailed`.
    """
    if not 1 <= change_id <= _MAX_ID:
        raise ChangeNotFound(change_id)
    now = base.utc_now()

    def move() -> tuple[bool, SystemChange | None]:
        result = session.exec(
            update(SystemChange)
            .where(
                col(SystemChange.id) == change_id,
                col(SystemChange.status) == "draft",
            )
            .values(status="discarded", decided_at=now, updated_at=now)
        )
        row = session.get(SystemChange, change_id, populate_existing=True)
        return result.rowcount == 1, row

    discarded, row = _stored(move)
    if row is None:
        raise ChangeNotFound(change_id)
    if not discarded:
        raise StaleChange(change_id)
    return row


def list_changes(session: Session, *, before: int | None = None) -> ChangePage:
    """The newest listed changes, or the newest with an id below ``before``.

    ``can_undo`` is true only for the newest of the ``applied`` and ``undone``
    changes, if it is ``applied`` and no change is open. Raises ``ValueError``
    for a ``before`` that is no id, and :class:`ChangeStoreFailed`.
    """
    if before is not None and not 1 <= before <= _MAX_ID:
        raise ValueError(f"before must be 1 to {_MAX_ID}")

    other = aliased(SystemChange)
    newest_done = (
        select(func.max(other.id))
        .where(col(other.status).in_(("applied", "undone")))
        .scalar_subquery()
    )
    any_open = exists().where(col(other.status).in_(OPEN_STATUSES))
    can_undo = and_(
        col(SystemChange.status) == "applied",
        col(SystemChange.id) == newest_done,
        ~any_open,
    )
    # One statement, so the rows and can_undo show the same moment.
    query = (
        select(SystemChange, can_undo)
        .where(col(SystemChange.status).in_(LISTED_STATUSES))
        .order_by(col(SystemChange.id).desc())
        .limit(PAGE_SIZE + 1)
    )
    if before is not None:
        query = query.where(col(SystemChange.id) < before)

    rows = _stored(lambda: session.exec(query).all())

    # The extra row only shows that an older page exists.
    changes = [ListedChange(change, bool(undo)) for change, undo in rows[:PAGE_SIZE]]
    has_older = len(rows) > PAGE_SIZE
    return ChangePage(changes, changes[-1].change.id if has_older else None)
