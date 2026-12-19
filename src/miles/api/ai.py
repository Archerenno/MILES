"""``GET /api/ai/budget``: this month's Claude spend against the cap.

A pure read that can't cause a Claude call: this module never takes the AI
service or a client (a test enforces it).
"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from miles.ai.budget import budget_status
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


@router.get("/budget")
def get_budget(settings: SettingsDep, engine: EngineDep) -> BudgetResponse:
    status = budget_status(settings, engine)
    return BudgetResponse(
        month=status.month,
        # Not str(), which writes Decimal("0e-6") as "0E-6".
        spend_nzd=format(status.spend_nzd, "f"),
        cap_nzd=format(status.cap_nzd, "f"),
        percent_used=status.percent_used,
        state=status.state,
        hard_stop=status.hard_stop,
    )
