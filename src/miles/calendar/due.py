"""When a source's stored times allow an automatic pull."""

from datetime import datetime, timedelta

SUCCESS_AGE = timedelta(hours=1)
"""A source is pulled again once its last success is this old."""
ATTEMPT_GAP = timedelta(minutes=15)
"""And not sooner than this after its last attempt."""


def is_due(
    now: datetime, last_attempt_at: datetime | None, last_success_at: datetime | None
) -> bool:
    """Whether the times alone allow an automatic pull."""
    if last_success_at is not None and now - last_success_at < SUCCESS_AGE:
        return False
    return last_attempt_at is None or now - last_attempt_at >= ATTEMPT_GAP
