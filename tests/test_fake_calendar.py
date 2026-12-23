"""Tests for the fake calendar provider (invented data only)."""

from datetime import date

import pytest

from fake_calendar import FakeCalendarProvider
from miles.calendar.model import (
    CalendarProvider,
    ProviderError,
    PulledCalendar,
    Window,
)

FIRST = Window(date(2031, 3, 1), date(2031, 10, 1))
SECOND = Window(date(2031, 3, 2), date(2031, 10, 2))


def test_the_fake_follows_the_protocol() -> None:
    fake = FakeCalendarProvider("icloud")
    assert isinstance(fake, CalendarProvider)
    assert fake.source == "icloud"
    assert not isinstance(object(), CalendarProvider)


def test_queued_answers_and_errors_come_in_order_and_windows_are_recorded() -> None:
    home = [PulledCalendar(external_id="home", name="Home", complete=True)]
    error = ProviderError("unreachable", "TimeoutError")
    fake = FakeCalendarProvider(answers=[home])
    fake.queue(error)

    assert fake.pull(FIRST) == home
    with pytest.raises(ProviderError) as caught:
        fake.pull(SECOND)
    assert caught.value is error
    assert fake.pull(FIRST) == []
    assert fake.windows == [FIRST, SECOND, FIRST]
