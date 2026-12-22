"""Tests for the provider contract, the window and the text repair (invented data)."""

import traceback
from dataclasses import fields
from datetime import date
from typing import get_args

import pytest

from miles.calendar import model, text
from miles.calendar.model import (
    ProviderError,
    PulledCalendar,
    PulledEvent,
    Window,
    pull_window,
)
from miles.db import calendar as tables

MARKER = "marker-secret-value"


@pytest.mark.parametrize(
    ("today", "start", "end"),
    [
        (date(2031, 4, 15), date(2031, 3, 15), date(2031, 10, 15)),
        # Clamped at the end of a shorter month, on each side.
        (date(2031, 3, 31), date(2031, 2, 28), date(2031, 9, 30)),
        (date(2032, 3, 30), date(2032, 2, 29), date(2032, 9, 30)),
        (date(2031, 8, 31), date(2031, 7, 31), date(2032, 2, 29)),
        (date(2030, 8, 31), date(2030, 7, 31), date(2031, 2, 28)),
        # Across a year boundary, both ways.
        (date(2031, 1, 15), date(2030, 12, 15), date(2031, 7, 15)),
        (date(2031, 6, 30), date(2031, 5, 30), date(2031, 12, 30)),
        (date(2031, 7, 1), date(2031, 6, 1), date(2032, 1, 1)),
        (date(2031, 12, 31), date(2031, 11, 30), date(2032, 6, 30)),
    ],
)
def test_pull_window(today: date, start: date, end: date) -> None:
    assert pull_window(today) == Window(start, end)


@pytest.mark.parametrize(
    "category", ["needs_sign_in", "auth_failed", "unreachable", "rejected"]
)
def test_provider_error_text_holds_the_category_and_class_only(category: str) -> None:
    error = ProviderError(category, "TimeoutError")
    assert str(error) == f"calendar provider failed ({category}: TimeoutError)"
    assert error.args == (category, "TimeoutError")
    assert (error.category, error.error_class) == (category, "TimeoutError")


@pytest.mark.parametrize(
    ("category", "error_class"),
    [
        (MARKER, "TimeoutError"),
        ("rejected", f"401 for {MARKER}"),
        ("rejected", ""),
    ],
)
def test_provider_error_refuses_anything_else(category: str, error_class: str) -> None:
    with pytest.raises(ValueError) as caught:
        ProviderError(category, error_class)
    assert MARKER not in str(caught.value)


def _raised_inside_except() -> None:
    try:
        raise OSError(MARKER)
    except OSError:
        raise ProviderError("unreachable", "OSError")  # noqa: B904


def _raised_from() -> None:
    try:
        raise OSError(MARKER)
    except OSError as error:
        raise ProviderError("unreachable", "OSError") from error


@pytest.mark.parametrize("raiser", [_raised_inside_except, _raised_from])
def test_provider_error_keeps_no_cause_or_context(raiser) -> None:
    with pytest.raises(ProviderError) as caught:
        raiser()
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    shown = "".join(traceback.format_exception(caught.value))
    assert "calendar provider failed (unreachable: OSError)" in shown
    # The source line that raised the OSError is shown; its value isn't.
    assert MARKER not in shown


def test_value_types_match_what_the_tables_accept() -> None:
    assert get_args(model.Source) == tables.SOURCES
    assert get_args(model.ShowsAs) == tables.SHOWS_AS
    assert get_args(model.Response) == tables.RESPONSES
    assert set(get_args(model.Category)) <= set(tables.OUTCOMES)


def test_pulled_types_hold_the_stored_fields() -> None:
    stored = set(tables.CalendarEvent.model_fields)
    pulled = {field.name for field in fields(PulledEvent)}
    assert pulled == stored - {"id", "created_at", "updated_at", "calendar_id"}
    assert [field.name for field in fields(PulledCalendar)] == [
        "external_id",
        "name",
        "complete",
        "events",
    ]


@pytest.mark.parametrize(
    ("repair", "limit"),
    [
        (text.repair_title, 300),
        (text.repair_location, 300),
        (text.repair_description, 4000),
    ],
)
def test_text_is_cut_at_its_limit(repair, limit: int) -> None:
    assert repair("é" * limit) == "é" * limit
    assert repair("é" * (limit + 1)) == "é" * limit
    # Control characters go first, so they don't use up the limit.
    assert repair("\x00" * 5 + "x" * limit) == "x" * limit


@pytest.mark.parametrize(
    "repair",
    [text.repair_title, text.repair_location, text.repair_description],
)
def test_control_characters_are_removed_except_line_breaks_and_tabs(repair) -> None:
    removed = [chr(n) for n in (*range(32), *range(127, 160)) if chr(n) not in "\n\r\t"]
    assert repair("a" + "".join(removed) + "b") == "ab"
    kept = " Room 2\r\n\tnext <b>line</b> — ü 🙂 "
    assert repair(kept) == kept
