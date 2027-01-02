"""Tests for the Garmin contract, window and running rule (invented data)."""

import pickle
import traceback
from dataclasses import fields
from datetime import date
from typing import get_args

import pytest

from miles.garmin import model
from miles.garmin.model import (
    GarminError,
    PulledRun,
    PulledRuns,
    Window,
    counts_as_run,
    pull_window,
)

MARKER = "marker-secret-value"


@pytest.mark.parametrize(
    ("today", "start", "end"),
    [
        (date(2031, 6, 15), date(2031, 3, 17), date(2031, 6, 16)),
        # A month end: tomorrow is in the next month.
        (date(2031, 4, 30), date(2031, 1, 30), date(2031, 5, 1)),
        # A leap day as tomorrow, as today, as the first day and in between.
        (date(2032, 2, 28), date(2031, 11, 30), date(2032, 2, 29)),
        (date(2032, 2, 29), date(2031, 12, 1), date(2032, 3, 1)),
        (date(2032, 5, 29), date(2032, 2, 29), date(2032, 5, 30)),
        (date(2032, 3, 31), date(2032, 1, 1), date(2032, 4, 1)),
        # A year change, on each side.
        (date(2031, 12, 31), date(2031, 10, 2), date(2032, 1, 1)),
        (date(2031, 1, 15), date(2030, 10, 17), date(2031, 1, 16)),
    ],
)
def test_pull_window(today: date, start: date, end: date) -> None:
    assert pull_window(today) == Window(start, end)


@pytest.mark.parametrize(
    "type_key",
    [
        "running",
        "trail_running",
        "treadmill_running",
        "track_running",
        "indoor_running",
        "ultra_run",
        "RUNNING",
    ],
)
def test_a_type_that_contains_run_is_a_run(type_key: str) -> None:
    assert counts_as_run(type_key)


@pytest.mark.parametrize("type_key", ["walking", "cycling", "lap_swimming", "other"])
def test_another_type_is_not_a_run(type_key: str) -> None:
    assert not counts_as_run(type_key)


@pytest.mark.parametrize("type_key", [None, "", "  ", 7, {}, ["walking"]])
def test_an_unreadable_type_counts_as_a_run(type_key: object) -> None:
    assert counts_as_run(type_key)


@pytest.mark.parametrize("category", ["key_refused", "unreachable", "rejected"])
def test_garmin_error_holds_the_category_class_and_wait_only(category: str) -> None:
    error = GarminError(category, "TimeoutError")
    assert str(error) == f"Garmin request failed ({category}: TimeoutError)"
    assert error.args == (category, "TimeoutError", None)
    assert (error.category, error.error_class) == (category, "TimeoutError")
    assert error.retry_after is None


@pytest.mark.parametrize("seconds", [0, 120])
def test_garmin_error_keeps_retry_after(seconds: int) -> None:
    error = GarminError("unreachable", "HTTPError", seconds)
    assert error.retry_after == seconds
    assert pickle.loads(pickle.dumps(error)).retry_after == seconds


@pytest.mark.parametrize(
    ("category", "error_class", "retry_after"),
    [
        (MARKER, "TimeoutError", None),
        ("needs_sign_in", "TimeoutError", None),
        ("rejected", f"401 for {MARKER}", None),
        ("rejected", "", None),
        ("unreachable", "HTTPError", MARKER),
        ("unreachable", "HTTPError", -1),
        ("unreachable", "HTTPError", 1.5),
    ],
)
def test_garmin_error_refuses_anything_else(
    category: str, error_class: str, retry_after: object
) -> None:
    with pytest.raises(ValueError) as caught:
        GarminError(category, error_class, retry_after)
    assert MARKER not in str(caught.value)


def _raised_inside_except() -> None:
    try:
        raise OSError(MARKER)
    except OSError:
        raise GarminError("unreachable", "OSError")  # noqa: B904


def _raised_from() -> None:
    try:
        raise OSError(MARKER)
    except OSError as error:
        raise GarminError("unreachable", "OSError") from error


@pytest.mark.parametrize("raiser", [_raised_inside_except, _raised_from])
def test_garmin_error_keeps_no_cause_or_context(raiser) -> None:
    with pytest.raises(GarminError) as caught:
        raiser()
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    shown = "".join(traceback.format_exception(caught.value))
    assert "Garmin request failed (unreachable: OSError)" in shown
    # The source line that raised the OSError is shown; its value isn't.
    assert MARKER not in shown


def test_pulled_types_hold_exactly_the_contract_fields() -> None:
    assert [field.name for field in fields(PulledRun)] == [
        "activity_id",
        "started_local",
        "started_at",
        "distance_m",
        "duration_s",
        "moving_duration_s",
        "average_speed_mps",
        "average_hr",
        "max_hr",
        "elevation_gain_m",
    ]
    assert [field.name for field in fields(PulledRuns)] == [
        "runs",
        "complete",
        "skipped",
    ]
    assert get_args(model.Category) == ("key_refused", "unreachable", "rejected")
    assert get_args(model.LookUp) == ("run", "not_a_run", "gone")
