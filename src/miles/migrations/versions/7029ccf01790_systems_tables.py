"""systems tables

Revision ID: 7029ccf01790
Revises: 0ce10d6767db
Create Date: 2026-12-17 20:47:36.179434

"""

from collections.abc import Sequence

import sqlalchemy as sa  # noqa: F401
import sqlmodel  # noqa: F401
from alembic import op  # noqa: F401

import miles.db.base  # noqa: F401

# revision identifiers, used by Alembic.
revision: str = "7029ccf01790"
down_revision: str | Sequence[str] | None = "0ce10d6767db"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "system",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("updated_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("uid", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("description", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("archived_at", miles.db.base.UTCDateTime(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["system.id"], name=op.f("fk_system_parent_id_system")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_system")),
        sa.UniqueConstraint("uid", name=op.f("uq_system_uid")),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "active_system",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("updated_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("system_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("id = 1", name=op.f("ck_active_system_single_row")),
        sa.ForeignKeyConstraint(
            ["system_id"], ["system.id"], name=op.f("fk_active_system_system_id_system")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_active_system")),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "system_primitive",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("updated_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("uid", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("system_id", sa.Integer(), nullable=False),
        sa.Column("kind", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("notes", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("definition", sa.JSON(none_as_null=True), nullable=False),
        sa.Column("state", sa.JSON(none_as_null=True), nullable=False),
        sa.Column("definition_version", sa.Integer(), nullable=False),
        sa.Column("state_version", sa.Integer(), nullable=False),
        sa.Column("archived_at", miles.db.base.UTCDateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["system_id"],
            ["system.id"],
            name=op.f("fk_system_primitive_system_id_system"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_system_primitive")),
        sa.UniqueConstraint("uid", name=op.f("uq_system_primitive_uid")),
        sqlite_autoincrement=True,
    )
    op.create_index(
        op.f("ix_system_primitive_system_id"),
        "system_primitive",
        ["system_id"],
        unique=False,
    )

    op.create_table(
        "ledger_entry",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("updated_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.Column("uid", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("primitive_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("reason", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("rule_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("occurred_at", miles.db.base.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["primitive_id"],
            ["system_primitive.id"],
            name=op.f("fk_ledger_entry_primitive_id_system_primitive"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ledger_entry")),
        sa.UniqueConstraint("uid", name=op.f("uq_ledger_entry_uid")),
        sqlite_autoincrement=True,
    )
    op.create_index(
        op.f("ix_ledger_entry_primitive_id"),
        "ledger_entry",
        ["primitive_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_ledger_entry_primitive_id"), table_name="ledger_entry")
    op.drop_table("ledger_entry")
    op.drop_index(op.f("ix_system_primitive_system_id"), table_name="system_primitive")
    op.drop_table("system_primitive")
    op.drop_table("active_system")
    op.drop_table("system")
