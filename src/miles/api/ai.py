"""``GET /api/ai/budget``: this month's Claude spend against the cap.

A pure read that can't cause a Claude call: this module never takes the AI
service or a client (a test enforces it).
"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from miles.ai.budget import BudgetStatus, budget_status
from miles.api.deps import EngineDep, SettingsDep

router = APIRouter(prefix="/ai")


class BudgetResponse(BaseModel):
    month: str
    """The local calendar month, as ``YYYY-MM``."""

    spend_nzd: str
    """NZ dollars as plain digits with six decimal places, never an exponent."""

    cap_nzd: str
    """NZ dollars as plain digits, with the decimal places it was set with."""

    percent_used: int
    """Rounded down, and over 100 once spend passes the cap."""

    state: Literal["normal", "warning", "degraded", "stopped"]
    hard_stop: bool


def budget_response(status: BudgetStatus) -> BudgetResponse:
    """The budget, as every route that reports it sends it."""
    return BudgetResponse(
        month=status.month,
        # Not str(), which writes a cap set as 1e2 as "1E+2".
        spend_nzd=format(status.spend_nzd, "f"),
        cap_nzd=format(status.cap_nzd, "f"),
        percent_used=status.percent_used,
        state=status.state,
        hard_stop=status.hard_stop,
    )


@router.get("/budget")
def get_budget(settings: SettingsDep, engine: EngineDep) -> BudgetResponse:
    return budget_response(budget_status(settings, engine))
