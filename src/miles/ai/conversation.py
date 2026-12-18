"""The stored conversation: find the current one, read its messages a page at a
time, and delete it.

Each function opens its own short session. Sending, retrying and the sweep for
interrupted replies are added here by T13 (#98). Message text is the owner's
private words: never log it or put it in an error.
"""

from dataclasses import dataclass

from sqlalchemy import Engine, delete, func
from sqlmodel import Session, col, select

from miles.db.conversation import Conversation, Message

PAGE_SIZE = 50
"""Messages in a page. A starting value."""


class ConversationNotFound(LookupError):
    """No conversation has this id. Holds the id only."""

    def __init__(self, conversation_id: int) -> None:
        super().__init__(f"no conversation with id {conversation_id}")
        self.conversation_id = conversation_id


@dataclass(frozen=True)
class MessagePage:
    """One page of a conversation."""

    messages: list[Message]
    """Oldest first."""

    older_before: int | None
    """Pass as ``before`` to read the page before this one; ``None`` when there is
    none."""


def current_conversation_id(engine: Engine) -> int | None:
    """The highest conversation id, or ``None`` when there is no conversation."""
    with Session(engine) as session:
        return session.exec(select(func.max(Conversation.id))).one()


def read_messages(
    engine: Engine,
    conversation_id: int,
    *,
    before: int | None = None,
    limit: int = PAGE_SIZE,
) -> MessagePage:
    """The newest messages, or the newest with an id below ``before``.

    Every stored message is returned, whatever its role, status or outcome.
    Raises ``ValueError`` for a ``limit`` outside 1 to ``PAGE_SIZE`` or a
    ``before`` below 1, and :class:`ConversationNotFound` for an unknown id.
    """
    if not 1 <= limit <= PAGE_SIZE:
        raise ValueError(f"limit must be 1 to {PAGE_SIZE}, not {limit}")
    if before is not None and before < 1:
        raise ValueError(f"before must be at least 1, not {before}")

    # By id, never by time: ids are unique and only grow, so a message added
    # between two reads can't move any other message to a different page.
    query = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(col(Message.id).desc())
        .limit(limit + 1)
    )
    if before is not None:
        query = query.where(col(Message.id) < before)

    with Session(engine) as session:
        if session.get(Conversation, conversation_id) is None:
            raise ConversationNotFound(conversation_id)
        newest_first = list(session.exec(query))

    # The extra row only shows that an older page exists.
    messages = newest_first[:limit][::-1]
    has_older = len(newest_first) > limit
    return MessagePage(messages, messages[0].id if has_older else None)


def delete_conversation(engine: Engine, conversation_id: int) -> None:
    """Delete the conversation and all its messages.

    Raises :class:`ConversationNotFound` for an unknown id.
    """
    with Session(engine) as session:
        # ON DELETE CASCADE removes the messages.
        result = session.exec(
            delete(Conversation).where(col(Conversation.id) == conversation_id)
        )
        if result.rowcount == 0:
            raise ConversationNotFound(conversation_id)
        session.commit()
