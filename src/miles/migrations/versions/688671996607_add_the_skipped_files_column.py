"""add the skipped files column

Revision ID: 688671996607
Revises: eefb818b2246
Create Date: 2026-12-28 20:08:10.721171

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401
from alembic import op

import miles.db.base  # noqa: F401

# revision identifiers, used by Alembic.
revision: str = "688671996607"
down_revision: str | Sequence[str] | None = "eefb818b2246"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # SQLite adds and drops this column in place. A batch drop would rebuild the
    # table and lose its AUTOINCREMENT.
    op.add_column(
        "message",
        sa.Column("skipped_files", sa.JSON(none_as_null=True), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("message", "skipped_files")
