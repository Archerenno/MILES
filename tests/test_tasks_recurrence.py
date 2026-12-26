"""The recurrence arithmetic of ``miles.tasks.recurrence``. All dates synthetic."""

from datetime import date, timedelta

import pytest

from miles.tasks.recurrence import EARLIEST, LATEST, Rule, Unit

D = date.fromisoformat


def _dates(*values: str) -> list[date]:
    return [D(value) for value in values]


def _first(rule: Rule, count: int) -> list[date | None]:
    return [rule.occurrence(k) for k in range(count)]


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        (
            Rule("month", 1, D("2031-01-31")),
            _dates("2031-01-31", "2031-02-28", "2031-03-31", "2031-04-30"),
        ),
        (
            Rule("year", 1, D("2032-02-29")),
            _dates(
                "2032-02-29",
                "2033-02-28",
                "2034-02-28",
                "2035-02-28",
                "2036-02-29",
            ),
        ),
        (
            Rule("month", 3, D("2031-11-30")),
            _dates("2031-11-30", "2032-02-29", "2032-05-30"),
        ),
        (
            Rule("day", 7, D("2031-06-02")),
            _dates("2031-06-02", "2031-06-09", "2031-06-16", "2031-06-23"),
        ),
        (
            Rule("day", 14, D("2031-06-02")),
            _dates("2031-06-02", "2031-06-16", "2031-06-30", "2031-07-14"),
        ),
        (
            Rule("month", 1, D("2031-11-15")),
            _dates("2031-11-15", "2031-12-15", "2032-01-15"),
        ),
        (
            Rule("year", 4, D("2032-02-29")),
            _dates("2032-02-29", "2036-02-29", "2040-02-29"),
        ),
    ],
)
def test_schedule(rule: Rule, expected: list[date]) -> None:
    assert _first(rule, len(expected)) == expected
    assert rule.between(rule.anchor, expected[-1]) == expected


@pytest.mark.parametrize(
    ("unit", "interval", "anchor", "after", "expected"),
    [
        # The "next due" rows of the scope's table.
        ("day", 1, "2031-06-02", "2031-06-05", "2031-06-06"),
        ("day", 1, "2031-06-06", "2031-06-06", "2031-06-07"),
        ("day", 7, "2031-06-02", "2031-06-02", "2031-06-09"),
        ("month", 1, "2031-01-31", "2031-02-02", "2031-02-28"),
        # The date that follows a schedule date, past a short month.
        ("month", 1, "2031-01-31", "2031-01-31", "2031-02-28"),
        ("month", 1, "2031-01-31", "2031-02-28", "2031-03-31"),
        ("month", 1, "2031-01-31", "2031-02-27", "2031-02-28"),
        ("year", 1, "2032-02-29", "2035-02-28", "2036-02-29"),
        ("month", 3, "2031-11-30", "2032-03-01", "2032-05-30"),
        ("month", 3, "2031-11-30", "2032-01-31", "2032-02-29"),
        # Before the anchor, the anchor comes first.
        ("day", 7, "2031-06-02", "2031-05-01", "2031-06-02"),
        ("month", 1, "2031-06-15", "2031-06-14", "2031-06-15"),
        ("year", 1, "2031-06-15", "2020-01-01", "2031-06-15"),
    ],
)
def test_first_after(
    unit: Unit, interval: int, anchor: str, after: str, expected: str
) -> None:
    assert Rule(unit, interval, D(anchor)).first_after(D(after)) == D(expected)


@pytest.mark.parametrize(
    "rule",
    [
        Rule("day", 1, D("2031-01-31")),
        Rule("day", 10, D("2031-01-31")),
        Rule("month", 1, D("2031-01-31")),
        Rule("month", 5, D("2031-01-30")),
        Rule("year", 1, D("2032-02-29")),
    ],
)
def test_first_after_and_between_agree_with_the_schedule(rule: Rule) -> None:
    schedule = [d for d in _first(rule, 1500) if d is not None]
    for offset in range(-40, 800):
        day = rule.anchor + timedelta(days=offset)
        later = [d for d in schedule if d > day]
        assert rule.first_after(day) == later[0]
        end = day + timedelta(days=65)
        assert rule.between(day, end) == [d for d in schedule if day <= d <= end]


def test_between_includes_both_ends_and_only_them() -> None:
    rule = Rule("day", 7, D("2031-06-02"))
    assert rule.between(D("2031-06-09"), D("2031-06-23")) == _dates(
        "2031-06-09", "2031-06-16", "2031-06-23"
    )
    assert rule.between(D("2031-06-10"), D("2031-06-22")) == _dates("2031-06-16")
    assert rule.between(D("2031-06-16"), D("2031-06-16")) == _dates("2031-06-16")
    assert rule.between(D("2031-06-10"), D("2031-06-15")) == []
    assert rule.between(D("2031-06-23"), D("2031-06-09")) == []


@pytest.mark.parametrize("unit", ["day", "month", "year"])
def test_the_last_day_of_the_range_is_on_the_schedule(unit: Unit) -> None:
    rule = Rule(unit, 1, LATEST)
    assert rule.occurrence(0) == LATEST
    assert rule.occurrence(1) is None
    assert rule.first_after(LATEST - timedelta(days=1)) == LATEST
    assert rule.first_after(LATEST) is None


@pytest.mark.parametrize(
    ("rule", "last"),
    [
        (Rule("day", 1, D("2100-12-29")), "2100-12-31"),
        (Rule("day", 999, D("2100-01-01")), "2100-01-01"),
        (Rule("month", 1, D("2100-10-31")), "2100-12-31"),
        (Rule("month", 999, D("2031-01-31")), "2031-01-31"),
        (Rule("year", 1, D("2098-06-15")), "2100-06-15"),
        (Rule("year", 999, D("2031-01-31")), "2031-01-31"),
    ],
)
def test_the_schedule_stops_at_the_end_of_the_range(rule: Rule, last: str) -> None:
    dates = rule.between(date.min, date.max)
    assert dates[0] == rule.anchor
    assert dates[-1] == D(last)
    assert rule.occurrence(len(dates)) is None
    assert rule.occurrence(10**12) is None
    assert rule.first_after(D(last)) is None
    assert rule.first_after(date.max) is None
    assert rule.first_after(date.min) == rule.anchor


@pytest.mark.parametrize("interval", [1, 999])
def test_the_limits_of_the_interval_and_anchor_are_accepted(interval: int) -> None:
    assert Rule("day", interval, EARLIEST).occurrence(0) == D("2000-01-01")
    assert Rule("day", interval, LATEST).occurrence(0) == D("2100-12-31")


@pytest.mark.parametrize(
    ("unit", "interval", "anchor"),
    [
        ("week", 1, "2031-06-02"),
        ("day", 0, "2031-06-02"),
        ("day", -1, "2031-06-02"),
        ("day", 1000, "2031-06-02"),
        ("day", 1, "1999-12-31"),
        ("day", 1, "2101-01-01"),
    ],
)
def test_an_invalid_rule_is_rejected(unit: str, interval: int, anchor: str) -> None:
    with pytest.raises(ValueError):
        Rule(unit, interval, D(anchor))


def test_a_negative_occurrence_number_is_rejected() -> None:
    with pytest.raises(ValueError):
        Rule("day", 1, D("2031-06-02")).occurrence(-1)
