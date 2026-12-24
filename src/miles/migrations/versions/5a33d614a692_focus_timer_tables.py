"""focus timer tables

Revision ID: 5a33d614a692
Revises: e21617475b99
Create Date: 2026-12-24 12:53:41.354704

"""

from collections.abc import Sequence

import sqlalchemy as sa  # noqa: F401
import sqlmodel  # noqa: F401
from alembic import op  # noqa: F401

import miles.db.base  # noqa: F401

# revision identifiers, used by Alembic.
revision: str = "5a33d614a692"
down_revision: str | Sequence[str] | None = "e21617475b99"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "day_off",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("updated_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_day_off")),
        sa.UniqueConstraint("day", name=op.f("uq_day_off_day")),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "presession_item",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("updated_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("text", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "length(text) BETWEEN 1 AND 200"
            " AND text = trim(text, ' ' || char(9, 10, 11, 12, 13))",
            name=op.f("ck_presession_item_text_length"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_presession_item")),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "work_run",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("updated_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("started_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("ended_at", miles.db.base.UTCDateTime(), nullable=True),
        sa.Column("end_kind", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.CheckConstraint(
            "end_kind IS NULL OR end_kind IN ('stopped', 'fixed')",
            name=op.f("ck_work_run_end_kind_valid"),
        ),
        sa.CheckConstraint(
            "(ended_at IS NULL) = (end_kind IS NULL)",
            name=op.f("ck_work_run_end_together"),
        ),
        sa.CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name=op.f("ck_work_run_end_after_start"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_work_run")),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_work_run_started_at"), "work_run", ["started_at"])
    # Written by hand: autogenerate can't see an index on an expression. At most
    # one open run; see miles.db.timer.
    op.create_index(
        "uq_work_run_open",
        "work_run",
        [sa.text("(ended_at IS NULL)")],
        unique=True,
        sqlite_where=sa.text("ended_at IS NULL"),
    )
    op.create_table(
        "work_pause",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("updated_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("kind", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("started_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("ended_at", miles.db.base.UTCDateTime(), nullable=True),
        sa.CheckConstraint(
            "kind IN ('needs', 'off_task')", name=op.f("ck_work_pause_kind_valid")
        ),
        sa.CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name=op.f("ck_work_pause_end_after_start"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["work_run.id"], name=op.f("fk_work_pause_run_id_work_run")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_work_pause")),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_work_pause_run_id"), "work_pause", ["run_id"])
    op.create_index(
        "uq_work_pause_open_run",
        "work_pause",
        ["run_id"],
        unique=True,
        sqlite_where=sa.text("ended_at IS NULL"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Dropping a table drops its indexes.
    op.drop_table("work_pause")
    op.drop_table("work_run")
    op.drop_table("presession_item")
    op.drop_table("day_off")
