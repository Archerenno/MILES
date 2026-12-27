"""The retention rule. All dates are invented."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from miles.backup.names import BackupName, backup_name, parse_name
from miles.backup.retention import names_to_delete

SET = "0a1b2c3d"


def name(year: int, month: int, day: int, hour: int = 3) -> str:
    return backup_name(SET, datetime(year, month, day, hour, tzinfo=UTC))


def kept(
    names: list[str],
    daily: int = 0,
    weekly: int = 0,
    monthly: int = 0,
    just_written: str | None = None,
) -> set[str]:
    deleted = names_to_delete(
        names,
        just_written=just_written or max(names),
        keep_daily=daily,
        keep_weekly=weekly,
        keep_monthly=monthly,
    )
    assert deleted <= set(names)
    return set(names) - deleted


def test_a_name_round_trips() -> None:
    made_at = datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC)
    made = backup_name(SET, made_at)
    assert made == "miles-0a1b2c3d-20300102T030405Z.milesbackup"
    assert parse_name(made) == BackupName(SET, made_at)


def test_a_name_holds_utc_to_the_second() -> None:
    local = datetime(2030, 1, 1, 1, 0, 0, 999999, tzinfo=timezone(timedelta(hours=2)))
    assert backup_name(SET, local) == "miles-0a1b2c3d-20291231T230000Z.milesbackup"


@pytest.mark.parametrize(
    ("set_id", "made_at"),
    [
        ("0A1B2C3D", datetime(2030, 1, 1, tzinfo=UTC)),
        ("0a1b2c3", datetime(2030, 1, 1, tzinfo=UTC)),
        (SET, datetime(2030, 1, 1)),
    ],
)
def test_no_name_is_made_from_bad_parts(set_id: str, made_at: datetime) -> None:
    with pytest.raises(ValueError):
        backup_name(set_id, made_at)


GOOD = "miles-0a1b2c3d-20300102T030405Z.milesbackup"


@pytest.mark.parametrize(
    "other",
    [
        GOOD + ".partial",
        GOOD + "\n",
        "x" + GOOD,
        "Copy of " + GOOD,
        GOOD.replace(".milesbackup", " (1).milesbackup"),
        GOOD.replace(".milesbackup", ".MILESBACKUP"),
        GOOD.replace(".milesbackup", "xmilesbackup"),
        GOOD.replace("0a1b2c3d", "0A1B2C3D"),
        GOOD.replace("0a1b2c3d", "0a1b2c3"),
        GOOD.replace("0a1b2c3d", "0a1b2c3d4"),
        GOOD.replace("0102T", "1302T"),
        GOOD.replace("0102T", "0230T"),
        GOOD.replace("T03", "T24"),
        GOOD.replace("Z.", "."),
        GOOD.replace("2030", "\u0662\u0660\u0663\u0660"),
        "notes.txt",
        "",
    ],
)
def test_anything_else_is_not_a_match(other: str) -> None:
    assert parse_name(other) is None


def test_gaps_use_no_slot() -> None:
    names = [name(2030, 1, 5), name(2030, 3, 9), name(2030, 6, 1), name(2030, 6, 20)]
    assert kept(names, daily=3) == set(names[1:])


def test_only_the_newest_of_a_day_is_kept() -> None:
    names = [name(2030, 5, 6, 1), name(2030, 5, 6, 23), name(2030, 5, 7, 2)]
    names.append(name(2030, 5, 7, 9))
    assert kept(names, daily=2) == {names[1], names[3]}


def test_days_turn_at_utc_midnight() -> None:
    names = [name(2030, 5, 6, 23), name(2030, 5, 7, 0)]
    assert kept(names, daily=2) == set(names)


def test_iso_week_that_spans_new_year() -> None:
    # Monday 29 December 2025 to Sunday 4 January 2026 is ISO week 2026-W01.
    names = [name(2025, 12, 28), name(2025, 12, 29), name(2026, 1, 4)]
    assert kept(names, weekly=2) == {names[0], names[2]}


def test_the_same_week_number_of_two_years_is_two_weeks() -> None:
    names = [name(2029, 6, 4), name(2030, 6, 3)]
    assert kept(names, weekly=2) == set(names)


def test_iso_week_53_is_not_split_by_new_year() -> None:
    # 2026-W53 runs from 28 December 2026 to 3 January 2027.
    names = [name(2026, 12, 27), name(2026, 12, 31), name(2027, 1, 3)]
    assert kept(names, weekly=2) == {names[0], names[2]}


def test_months_and_years() -> None:
    names = [name(2029, 1, 15), name(2029, 12, 31), name(2030, 1, 1)]
    names += [name(2030, 1, 31), name(2030, 2, 1)]
    assert kept(names, monthly=3) == {names[1], names[3], names[4]}


def test_the_three_counts_add_up() -> None:
    days = [datetime(2030, 1, 1, tzinfo=UTC) + timedelta(days=n) for n in range(120)]
    names = [backup_name(SET, day) for day in days]
    expected = {name(2030, 4, d, 0) for d in range(24, 31)}  # seven days
    expected |= {name(2030, 4, 21, 0), name(2030, 4, 14, 0)}  # weeks 16 and 15
    expected |= {name(2030, 3, 31, 0), name(2030, 2, 28, 0)}  # months
    expected |= {name(2030, 1, 31, 0)}
    assert kept(names, daily=7, weekly=4, monthly=4) == expected


@pytest.mark.parametrize(("weekly", "monthly"), [(0, 0), (0, 6), (4, 0)])
def test_a_zero_count_keeps_nothing_of_that_kind(weekly: int, monthly: int) -> None:
    names = [name(2030, 1, 7), name(2030, 2, 4), name(2030, 2, 12)]
    expected = {names[2]}
    if weekly:
        expected |= set(names)
    if monthly:
        expected |= {names[0]}
    assert kept(names, daily=1, weekly=weekly, monthly=monthly) == expected


def test_the_file_just_written_is_kept_when_the_clock_went_back() -> None:
    later = [name(2030, 5, day) for day in range(1, 5)]
    written = name(2029, 1, 1)
    assert kept([written, *later], daily=2, just_written=written) == {
        written,
        *later[-2:],
    }


def test_the_file_just_written_is_kept_beside_a_newer_one_of_its_day() -> None:
    names = [name(2030, 5, 1, 2), name(2030, 5, 1, 8)]
    assert kept(names, daily=1, just_written=names[0]) == set(names)


def test_names_it_cannot_read_are_never_returned() -> None:
    old = name(2029, 1, 1)
    deleted = names_to_delete(
        [old, "notes.txt", GOOD + ".partial"],
        just_written=name(2030, 1, 1),
        keep_daily=0,
        keep_weekly=0,
        keep_monthly=0,
    )
    assert deleted == {old}


@pytest.mark.parametrize("counts", [(-1, 0, 0), (1, -1, 0), (1, 0, -1)])
def test_a_negative_count_is_refused(counts: tuple[int, int, int]) -> None:
    daily, weekly, monthly = counts
    with pytest.raises(ValueError):
        names_to_delete(
            [GOOD],
            just_written=GOOD,
            keep_daily=daily,
            keep_weekly=weekly,
            keep_monthly=monthly,
        )


def test_the_same_month_of_two_years_is_two_months() -> None:
    names = [name(2029, 6, 4), name(2030, 6, 3)]
    assert kept(names, monthly=2) == set(names)
