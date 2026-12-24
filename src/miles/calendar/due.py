"""When a source's stored times allow an automatic pull."""

from datetime import datetime, timedelta

SUCCESS_AGE = timedelta(hours=1)
"""A source is pulled again once its last success is this old."""
ATTEMPT_GAP = timedelta(minutes=15)
"""And not sooner than this after its last attempt."""


def is_due(
    now: datetime, last_attempt_at: datetime | None, last_success_at: datetime | None
) -> bool:
    """Whether the times alone allow an automatic pull.

    A time later than ``now`` can't be right (the clock was set back since), so
    it holds nothing back.
    """
    return not (
        _within(now, last_success_at, SUCCESS_AGE)
        or _within(now, last_attempt_at, ATTEMPT_GAP)
    )


def _within(now: datetime, then: datetime | None, limit: timedelta) -> bool:
    return then is not None and timedelta(0) <= now - then < limit
