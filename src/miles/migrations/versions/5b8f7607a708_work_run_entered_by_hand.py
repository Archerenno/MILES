"""work run entered by hand

Revision ID: 5b8f7607a708
Revises: c67db60c36c0
Create Date: 2027-01-02 17:04:09.415111

"""

from collections.abc import Sequence

import sqlalchemy as sa  # noqa: F401
import sqlmodel  # noqa: F401
from alembic import op  # noqa: F401

import miles.db.base  # noqa: F401

# revision identifiers, used by Alembic.
revision: str = "5b8f7607a708"
down_revision: str | Sequence[str] | None = "c67db60c36c0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Not in batch mode: a rebuild of work_run would lose its index on an
    # expression, and SQLite adds and drops a plain column in place.
    op.add_column(
        "work_run",
        sa.Column("by_hand_at", miles.db.base.UTCDateTime(), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("work_run", "by_hand_at")
