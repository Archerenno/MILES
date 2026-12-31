"""The conversation tables: what the owner and MILES say in chat.

``conversation`` has one row per conversation, and ``message`` one per message in
it. Deleting a conversation deletes its messages. ``Message.text`` holds the
owner's private words, so it must never be logged or put in an error.

These are table models only; reading and deleting live in
:mod:`miles.ai.conversation`. Ids come from SQLite ``AUTOINCREMENT``, so a
deleted row's id is never given to a new row.
"""

from sqlalchemy import JSON, CheckConstraint
from sqlmodel import Field

from miles.db.base import MilesModel

ROLES = ("owner", "miles")
REPLY_STATUSES = ("pending", "answered", "failed")
OUTCOMES = ("ok", "truncated", "refused")


def _one_of(column: str, values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({listed})"


class Conversation(MilesModel, table=True):
    """One conversation. The current one is the row with the highest id."""

    __tablename__ = "conversation"
    __table_args__ = {"sqlite_autoincrement": True}


class Message(MilesModel, table=True):
    """One message, from the owner or from MILES."""

    __tablename__ = "message"
    __table_args__ = (
        CheckConstraint(_one_of("role", ROLES), name="role_valid"),
        CheckConstraint(
            f"reply_status IS NULL OR {_one_of('reply_status', REPLY_STATUSES)}",
            name="reply_status_valid",
        ),
        CheckConstraint(
            f"outcome IS NULL OR {_one_of('outcome', OUTCOMES)}",
            name="outcome_valid",
        ),
        CheckConstraint(
            "role <> 'owner' OR (reply_status IS NOT NULL AND reply_to_id IS NULL"
            " AND advisory IS NULL AND outcome IS NULL"
            " AND context_headings IS NULL)",
            name="owner_columns",
        ),
        CheckConstraint(
            "role <> 'miles' OR (client_token IS NULL AND reply_status IS NULL"
            " AND failure_code IS NULL AND reply_to_id IS NOT NULL"
            " AND advisory IS NOT NULL AND outcome IS NOT NULL"
            " AND context_headings IS NOT NULL)",
            name="miles_columns",
        ),
        CheckConstraint(
            "(failure_code IS NOT NULL)"
            " = (reply_status IS NOT NULL AND reply_status = 'failed')",
            name="failure_code_when_failed",
        ),
        {"sqlite_autoincrement": True},
    )

    conversation_id: int = Field(
        foreign_key="conversation.id", ondelete="CASCADE", index=True
    )
    role: str
    text: str

    # Owner messages only.
    client_token: str | None = Field(default=None, unique=True)
    reply_status: str | None = None
    # Set exactly when reply_status is "failed".
    failure_code: str | None = None

    # MILES messages only, and all required there.
    reply_to_id: int | None = Field(
        default=None, foreign_key="message.id", ondelete="CASCADE", index=True
    )
    advisory: bool | None = None
    outcome: str | None = None
    # Assign a new list; a change made in place is not saved.
    context_headings: list[str] | None = Field(
        default=None, sa_type=JSON(none_as_null=True)
    )
    # The local dates, as YYYY-MM-DD, of the older messages sent for this reply.
    # NULL on replies stored before these were looked up.
    recalled_dates: list[str] | None = Field(
        default=None, sa_type=JSON(none_as_null=True)
    )
    # Names of the files left out of the reply. Null on replies stored without it.
    skipped_files: list[str] | None = Field(
        default=None, sa_type=JSON(none_as_null=True)
    )
