"""Keeping a work block's entry true after the owner corrects the block.

This and ``set_reason`` are the only changes to a stored entry. Like them, this
module logs nothing.
"""

from datetime import datetime, tzinfo

from sqlmodel import Session, col, update

from miles.activity.entries import add_entry
from miles.activity.localday import local_day, to_utc
from miles.db.activity import ActivityEntry


def correct_work_run(
    session: Session,
    run_id: int,
    *,
    occurred_at: datetime,
    duration_seconds: int,
    zone: tzinfo | None = None,
) -> None:
    """Give the run's ``work_run`` entry its new start, day and length.

    A run with no entry (``record`` can lose one) gets it now. The caller commits.
    """
    instant = to_utc(occurred_at)
    changed = session.exec(
        update(ActivityEntry)
        .where(
            col(ActivityEntry.kind) == "work_run",
            col(ActivityEntry.item_type) == "work_run",
            col(ActivityEntry.item_id) == str(run_id),
        )
        .values(
            day=local_day(instant, zone=zone),
            occurred_at=instant,
            duration_seconds=duration_seconds,
        )
    )
    if changed.rowcount == 0:
        add_entry(
            session,
            "work_run",
            occurred_at=instant,
            item=("work_run", str(run_id)),
            duration_seconds=duration_seconds,
            zone=zone,
        )
