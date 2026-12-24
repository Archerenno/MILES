"""The only importer of ``caldav``: reads an iCloud account's calendars.

An app-specific password isn't limited to reading, so this module is what keeps
iCloud read-only: it sends ``PROPFIND`` and ``REPORT`` and nothing else. It
parses no iCalendar text.

No library error leaves this module or is logged: it can hold addresses, the
password or calendar text. A failure is a category and a class name. What the
libraries log themselves is stopped by :func:`quiet_library_logs`.
"""

import logging
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from urllib.parse import unquote, urlsplit

import caldav
from caldav import DAVClient
from caldav.elements import cdav, dav
from caldav.lib import error as dav_error
from caldav.lib.http_sync import requests

from miles.calendar.model import Category

ADDRESS = "https://caldav.icloud.com"
TIMEOUT_SECONDS = 30
_HOST = "icloud.com"
# No user name, no odd characters: parsers can't disagree on what the host is.
_NETLOC = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)*(:[0-9]+)?", re.IGNORECASE)
_DUMP_VARIABLE = "PYTHON_CALDAV_COMMDUMP"
# Without multiplexing, a redirect is sent through the session like any request.
_FEATURES = {"base": "icloud", "http.multiplexing": {"support": "unsupported"}}
_MULTISTATUS = "{DAV:}multistatus"
# The window's dates are local, so this covers any time zone.
_PADDING = timedelta(days=2)
# Their warnings can quote an address or part of an answer.
_LIBRARY_LOGGERS = ("caldav", "niquests", "urllib3", "urllib3_future")
_CALDAV_SOURCE = os.path.dirname(caldav.__file__) + os.sep


class GatewayError(Exception):
    """A call or an answer failed."""

    def __init__(self, category: Category, error_class: str) -> None:
        super().__init__(category, error_class)
        self.category: Category = category
        self.error_class = error_class


@dataclass(frozen=True)
class RemoteCalendar:
    external_id: str
    name: str
    handle: object = field(repr=False)


def quiet_library_logs() -> None:
    """Keep what the libraries log out of every other handler."""
    for name in _LIBRARY_LOGGERS:
        logger = logging.getLogger(name)
        logger.setLevel(logging.WARNING)
        # Each library has its own ``NullHandler``, so nothing is printed.
        logger.propagate = False
    # ``caldav`` also logs straight to the root logger, at ``INFO`` the whole
    # answer. Adding the same filter twice does nothing.
    logging.getLogger().addFilter(_not_from_caldav)


def _not_from_caldav(record: logging.LogRecord) -> bool:
    return not record.pathname.startswith(_CALDAV_SOURCE)


class ICloudGateway:
    """One signed-in connection. Close it after use."""

    def __init__(
        self,
        username: str,
        password: str,
        *,
        client_factory: Callable = DAVClient,
    ) -> None:
        # Both, because the library reads the variable once, at import.
        os.environ.pop(_DUMP_VARIABLE, None)
        dav_error.debug_dump_communication = False
        self._client = client_factory(
            url=ADDRESS,
            username=username,
            password=password,
            # Sent at once, so no ``.netrc`` entry is used in its place.
            auth_type="basic",
            timeout=TIMEOUT_SECONDS,
            features=_FEATURES,
            # Discovery sends requests that don't pass the session below.
            enable_rfc6764=False,
        )
        _guard(self._client.session)

    def close(self) -> None:
        self._client.close()

    def calendars(self) -> list[RemoteCalendar]:
        """Every calendar of the account. Raises only :class:`GatewayError`."""
        return _call(self._calendars)

    def event_texts(
        self, calendar: RemoteCalendar, start: date, end: date
    ) -> list[str] | None:
        """The iCalendar texts of the events that overlap ``start`` to ``end``.

        ``None`` if the calendar doesn't hold events. Raises only
        :class:`GatewayError`.
        """
        return _call(lambda: self._event_texts(calendar.handle, start, end))

    def _calendars(self) -> list[RemoteCalendar]:
        found = self._client.principal().get_calendars()
        # A real account lists something, and believing nothing deletes it all.
        if not found:
            raise GatewayError("rejected", "NoCalendars")
        return [
            RemoteCalendar(
                external_id=_path(str(calendar.url)),
                name=str(calendar.name or ""),
                handle=calendar,
            )
            for calendar in found
        ]

    def _event_texts(self, calendar, start: date, end: date) -> list[str] | None:
        if "VEVENT" not in calendar.get_supported_components():
            return None
        response = self._client.report(
            str(calendar.url), _query(start - _PADDING, end + _PADDING), depth=1
        )
        if response.status != 207:
            raise GatewayError(_status_category(response.status), "HTTPError")
        if response.tree is None or response.tree.tag != _MULTISTATUS:
            raise GatewayError("rejected", "UnexpectedAnswer")
        texts = []
        for result in response.parse_calendar_query():
            # iCloud also lists the calendar itself; a 404 was just removed.
            if result.status == 404 or _path(result.href) == _path(str(calendar.url)):
                continue
            if not result.calendar_data:
                raise GatewayError("rejected", "MissingCalendarData")
            texts.append(result.calendar_data)
        return texts


def _query(start: date, end: date) -> str:
    """A ``calendar-query`` for the events that overlap the two dates."""
    between = cdav.TimeRange(
        datetime.combine(start, time(), UTC), datetime.combine(end, time(), UTC)
    )
    events = cdav.CompFilter("VEVENT") + between
    query = cdav.CalendarQuery() + [
        dav.Prop() + cdav.CalendarData(),
        cdav.Filter() + (cdav.CompFilter("VCALENDAR") + events),
    ]
    return str(query)


def _path(url: str) -> str:
    """A URL's or href's path, which stays the same if the account moves host."""
    return unquote(urlsplit(url).path).rstrip("/")


def _guard(session) -> None:
    """Check the address of everything the session sends, redirects included."""
    send = session.send

    def guarded_send(prepared, **kwargs):
        _check_address(prepared.url)
        return send(prepared, **kwargs)

    session.send = guarded_send


def _check_address(url: str) -> None:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if (
        parts.scheme != "https"
        or not _NETLOC.fullmatch(parts.netloc)
        or not (host == _HOST or host.endswith(f".{_HOST}"))
    ):
        raise GatewayError("rejected", "RefusedAddress")


def _call(action: Callable):
    """Run ``action``, turning any failure into a :class:`GatewayError`."""
    try:
        return action()
    except GatewayError:
        raise
    except Exception as error:
        failure = GatewayError(_category(error), type(error).__name__)
    # Raised outside the handler, so the library's error isn't kept on it.
    raise failure


def _category(error: Exception) -> Category:
    if isinstance(error, dav_error.AuthorizationError):
        return "rejected" if error.status == 403 else "auth_failed"
    if isinstance(
        error,
        (
            dav_error.RateLimitError,
            requests.ConnectionError,
            requests.Timeout,
            requests.exceptions.ChunkedEncodingError,
        ),
    ):
        return "unreachable"
    if isinstance(error, dav_error.DAVError) and error.status is not None:
        return _status_category(error.status)
    return "rejected"


def _status_category(status: int) -> Category:
    if status == 401:
        return "auth_failed"
    if status in (408, 429) or status >= 500:
        return "unreachable"
    return "rejected"
