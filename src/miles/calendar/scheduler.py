"""Pulls the calendar sources that are due, for as long as the app runs.

One asyncio task wakes about once a minute and compares the wall clock with the
stored times. Sleeps are never counted, so a computer that was asleep catches up
at the next wake. The check reads the database, so it runs in a worker thread.
"""

import asyncio
import logging

from sqlalchemy import Engine
from sqlmodel import Session

from miles.calendar.service import CalendarService

INTERVAL = 60.0
"""Seconds between checks."""
STOP_TIMEOUT = 0.5
"""Seconds a check under way gets when the task is cancelled."""

_LOG = logging.getLogger(__name__)


async def run(service: CalendarService, engine: Engine) -> None:
    """Check at once, then every :data:`INTERVAL`, until cancelled.

    An error is logged by its class name and the next check still runs.
    """
    while True:
        check = asyncio.create_task(asyncio.to_thread(_check, service, engine))
        try:
            await asyncio.shield(check)
        except asyncio.CancelledError:
            # The engine is disposed next, so don't leave the check using it.
            await asyncio.wait([check], timeout=STOP_TIMEOUT)
            raise
        await asyncio.sleep(INTERVAL)


def _check(service: CalendarService, engine: Engine) -> None:
    try:
        with Session(engine) as session:
            service.pull_due(session)
    except Exception as error:
        # The class name only: a message can hold stored values.
        _LOG.warning("the calendar check failed: %s", type(error).__name__)
