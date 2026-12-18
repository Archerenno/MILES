"""The ``ai_call`` table: one row for every Claude call MILES makes.

Each row holds what the call was for, who started it, the model, how it ended,
its token counts and its cost. It never holds prompt or reply text, and it
links to no other table. Ids come from SQLite ``AUTOINCREMENT``, so a deleted
row's id is never given to a new row.
"""

from decimal import Decimal

from sqlalchemy import CheckConstraint
from sqlmodel import Field

from miles.db.base import DecimalText, MilesModel

ORIGINS = ("owner", "scheduled")
OUTCOMES = ("started", "ok", "truncated", "refused", "error", "unknown")

TOKEN_COLUMNS = (
    "input_tokens",
    "cache_write_5m_tokens",
    "cache_write_1h_tokens",
    "cache_read_tokens",
    "output_tokens",
)


def _one_of(column: str, values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({listed})"


class AICall(MilesModel, table=True):
    """A logged Claude call and its cost."""

    __tablename__ = "ai_call"
    __table_args__ = (
        CheckConstraint(
            "request_type <> '' AND request_type NOT GLOB '*[^a-z_]*'",
            name="request_type_format",
        ),
        CheckConstraint(_one_of("origin", ORIGINS), name="origin_valid"),
        CheckConstraint(
            "origin <> 'owner' OR essential = 1", name="owner_is_essential"
        ),
        CheckConstraint(_one_of("outcome", OUTCOMES), name="outcome_valid"),
        CheckConstraint(
            " AND ".join(f"({c} IS NULL OR {c} >= 0)" for c in TOKEN_COLUMNS),
            name="tokens_not_negative",
        ),
        CheckConstraint(
            "cost_usd_micros >= 0 AND cost_nzd_micros >= 0", name="costs_not_negative"
        ),
        CheckConstraint("CAST(nzd_per_usd AS REAL) > 0", name="nzd_per_usd_positive"),
        {"sqlite_autoincrement": True},
    )

    request_type: str
    origin: str
    essential: bool
    model: str
    outcome: str
    error_type: str | None = None
    input_tokens: int | None = None
    cache_write_5m_tokens: int | None = None
    cache_write_1h_tokens: int | None = None
    cache_read_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd_micros: int
    cost_nzd_micros: int
    cost_is_estimate: bool
    nzd_per_usd: Decimal = Field(sa_type=DecimalText, nullable=False)
