"""The ``feedback_note`` table: what the owner wrote about MILES (#329).

One row per note. ``created_at`` is when it was saved. It links to no other
table. ``text`` is the owner's own words and becomes public only when a send
succeeds, so it must never be logged or put in an error. A ``FeedbackNote``'s
own ``repr`` shows it, so never log or format one.

This is a table model only; the logic is in :mod:`miles.feedback.notes`.
"""

from datetime import date, datetime

from sqlalchemy import CheckConstraint
from sqlmodel import Field

from miles.db.base import MilesModel, UTCDateTime


class FeedbackNote(MilesModel, table=True):
    """One note, and the issue it became once it was sent."""

    __tablename__ = "feedback_note"
    __table_args__ = (
        CheckConstraint("text <> ''", name="text_not_empty"),
        CheckConstraint(
            "(issue_number IS NULL) = (sent_at IS NULL)", name="sent_with_number"
        ),
        {"sqlite_autoincrement": True},
    )

    text: str
    # The frontend's section id, or null when no section was open.
    section: str | None = None
    # The owner's local day when the note was saved.
    day: date
    # Given by the dialog, so that saving twice stores one note.
    client_token: str = Field(unique=True)

    # Committed before the first call that can create the issue. From then on
    # an issue may exist that MILES never heard about.
    attempted_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    # A fixed code from miles.feedback.github, or null.
    failure_code: str | None = None
    issue_number: int | None = Field(default=None, unique=True)
    sent_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
