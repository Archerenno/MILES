"""add the announced_at column

Revision ID: 7ea6b1815d48
Revises: c67db60c36c0
Create Date: 2027-01-02 15:27:00.468627

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401
from alembic import op

import miles.db.base  # noqa: F401

# revision identifiers, used by Alembic.
revision: str = "7ea6b1815d48"
down_revision: str | Sequence[str] | None = "c67db60c36c0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Not batch mode: a column can be added and dropped in place, so the table's
    # checks and AUTOINCREMENT are never rebuilt.
    op.add_column(
        "question",
        sa.Column("announced_at", miles.db.base.UTCDateTime(), nullable=True),
    )
    # Questions from before the mark existed count as announced.
    op.execute("UPDATE question SET announced_at = created_at")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("question", "announced_at")
