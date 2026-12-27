"""Which old backups to delete. Pure: it touches no file."""

from collections.abc import Callable, Iterable
from datetime import datetime

from miles.backup.names import parse_name


def names_to_delete(
    names: Iterable[str],
    *,
    just_written: str,
    keep_daily: int,
    keep_weekly: int,
    keep_monthly: int,
) -> set[str]:
    """Return the names, out of one set's backups, that are no longer needed.

    Kept are the newest backup of each of the latest ``keep_daily`` UTC days,
    ``keep_weekly`` ISO weeks and ``keep_monthly`` months **that have one**, and
    ``just_written`` even if the clock went back. A name that is not a backup
    name is never returned.
    """
    if min(keep_daily, keep_weekly, keep_monthly) < 0:
        raise ValueError("a keep count can't be negative")
    times: dict[str, datetime] = {}
    for name in names:
        parsed = parse_name(name)
        if parsed is not None:
            times[name] = parsed.made_at
    newest_first = sorted(times, key=times.__getitem__, reverse=True)
    periods: tuple[tuple[int, Callable[[datetime], object]], ...] = (
        (keep_daily, lambda time: time.date()),
        (keep_weekly, lambda time: time.isocalendar()[:2]),
        (keep_monthly, lambda time: (time.year, time.month)),
    )
    kept = {just_written}
    for count, period_of in periods:
        newest_of: dict[object, str] = {}
        for name in newest_first:
            newest_of.setdefault(period_of(times[name]), name)
        kept.update(list(newest_of.values())[:count])
    return set(times) - kept
