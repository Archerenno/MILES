"""message recalled dates

Revision ID: b41c9e7d2a05
Revises: c67db60c36c0
Create Date: 2026-12-28 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b41c9e7d2a05"
down_revision: str | Sequence[str] | None = "c67db60c36c0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "message",
        sa.Column("recalled_dates", sa.JSON(none_as_null=True), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Not batch mode: rebuilding the table loses AUTOINCREMENT and the highest id
    # given out. SQLite can drop this column in place.
    op.drop_column("message", "recalled_dates")
