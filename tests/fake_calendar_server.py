"""Run the real MILES app with two fake calendars, for checking Calendar by hand.

Set ``MILES_DB_PATH`` and ``MILES_PRIVATE_DIR`` to places in the computer's
temporary folder, then run ``npm run fake-calendar``. Every event is invented and
falls in the current week, and no calendar account is read or contacted.
"""

import argparse
import os
import sys
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from pathlib import Path

import uvicorn

from fake_calendar import FakeCalendarProvider
from fake_claude_server import UnsafeFolder, fake_gh_command, fake_settings
from miles.api import create_app
from miles.calendar.events import local_today
from miles.calendar.model import PulledCalendar, PulledEvent, Source, Window
from miles.server import HOST, SHUTDOWN_TIMEOUT, PortUnavailableError, bind_socket

VARIABLES = ("MILES_DB_PATH", "MILES_PRIVATE_DIR")

LONG_TITLE = (
    "Quarterly review of the lighthouse lamp polishing rota, the tide log "
    "backlog and who waters the three ferns on the stairs while the keeper is away"
)


def _timed(
    key: str,
    title: str,
    day: date,
    start: str,
    end: str,
    *,
    end_day: date | None = None,
    **fields: str,
) -> PulledEvent:
    """A timed event at local wall-clock times, such as ``"09:30"``."""
    values = {"shows_as": "busy", "response": "none"} | fields
    return PulledEvent(
        external_key=key,
        title=title,
        all_day=False,
        starts_at=datetime.combine(day, time.fromisoformat(start)).astimezone(),
        ends_at=datetime.combine(end_day or day, time.fromisoformat(end)).astimezone(),
        **values,
    )


def _all_day(key: str, title: str, first: date, days: int = 1) -> PulledEvent:
    return PulledEvent(
        external_key=key,
        title=title,
        all_day=True,
        start_date=first,
        end_date=first + timedelta(days=days),
        shows_as="busy",
        response="none",
    )


def invented_calendar(source: Source, today: date) -> PulledCalendar:
    """The one calendar of ``source``, all within ``today``'s Monday-to-Sunday week."""
    monday = today - timedelta(days=today.weekday())
    mon, tue, wed, thu, fri, sat, sun = (monday + timedelta(days=n) for n in range(7))
    if source == "google":
        name = "Invented work"
        events = (
            _timed("standup", "Lamp room stand-up", today, "09:00", "09:30"),
            _timed(
                "planning",
                "Tide table planning",
                today,
                "11:00",
                "12:30",
                response="tentative",
            ),
            _timed(
                "invite",
                "Fog signal drill (not answered)",
                tue,
                "14:00",
                "15:00",
                response="needs_action",
            ),
            _timed("review", LONG_TITLE, wed, "10:00", "11:30", response="accepted"),
            _timed(
                "hold",
                "Held for brass polishing",
                thu,
                "13:00",
                "16:00",
                shows_as="free",
            ),
            _timed(
                "watch", "Overnight storm watch", fri, "22:00", "01:30", end_day=sat
            ),
            _all_day("inspection", "Harbour inspection visit", tue, days=3),
        )
    else:
        name = "Invented personal"
        events = (
            _timed("walk", "Walk the headland", today, "17:30", "18:15"),
            _timed("untitled", "", thu, "08:00", "08:45"),
            _timed("supper", "Supper with the puffin club", sat, "18:00", "20:00"),
            _all_day("ferns", "Water the ferns", today),
            _all_day("trip", "Island camping trip", sat, days=2),
            _all_day("market", "Made-up market day", sun),
            _timed("kite", "Kite flying", mon, "16:00", "17:00"),
        )
    return PulledCalendar(
        external_id=f"invented-{source}", name=name, complete=True, events=events
    )


class InventedCalendarProvider(FakeCalendarProvider):
    """Answers every pull with the invented calendar of its source."""

    def pull(self, window: Window) -> list[PulledCalendar]:
        self.queue([invented_calendar(self.source, local_today(zone=None))])
        return super().pull(window)


def _paths() -> tuple[Path, Path]:
    """The database and private folder, both named by the environment.

    Raises :class:`UnsafeFolder` if either is unset or blank.
    """
    values = [os.environ.get(name, "").strip() for name in VARIABLES]
    if not all(values):
        missing = [n for n, value in zip(VARIABLES, values, strict=True) if not value]
        raise UnsafeFolder(
            f"set {' and '.join(missing)} to a place in the temporary folder first"
        )
    db_path, private_dir = (Path(value).resolve() for value in values)
    return db_path, private_dir


def main(argv: Sequence[str] | None = None) -> int:
    """Serve until interrupted, and return the exit code."""
    parser = argparse.ArgumentParser(
        prog="fake-calendar",
        description="Run MILES with invented calendars, on a temporary database.",
    )
    parser.add_argument("--port", type=int, default=8765, help="default: 8765")
    args = parser.parse_args(argv)
    try:
        db_path, private_dir = _paths()
        settings = fake_settings(db_path, private_dir, port=args.port)
        # The port comes before the database, as in "miles serve".
        with bind_socket(settings.port) as sock:
            app = create_app(
                settings,
                calendar_providers=[
                    InventedCalendarProvider("google"),
                    InventedCalendarProvider("icloud"),
                ],
                # A feedback note sent from here makes no real issue.
                gh_command=fake_gh_command(db_path.parent / "gh"),
            )
            config = uvicorn.Config(
                app,
                host=HOST,
                port=settings.port,
                timeout_graceful_shutdown=SHUTDOWN_TIMEOUT,
            )
            print(f"Invented calendars only. Database: {db_path}")
            print(f"MILES is at http://{HOST}:{settings.port} (Ctrl+C to stop)")
            sys.stdout.flush()
            uvicorn.Server(config).run(sockets=[sock])
    except (UnsafeFolder, PortUnavailableError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
