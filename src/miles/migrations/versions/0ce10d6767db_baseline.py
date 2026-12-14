"""baseline

Revision ID: 0ce10d6767db
Revises:
Create Date: 2026-12-14 15:05:26.243701

"""

from collections.abc import Sequence

import sqlalchemy as sa  # noqa: F401
import sqlmodel  # noqa: F401
from alembic import op  # noqa: F401

import miles.db.base  # noqa: F401

# revision identifiers, used by Alembic.
revision: str = "0ce10d6767db"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # The baseline creates no tables on purpose; it only stamps the database.
    pass


def downgrade() -> None:
    """Downgrade schema."""
    # The baseline creates no tables on purpose; it only stamps the database.
    pass
