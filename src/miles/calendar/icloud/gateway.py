"""The only importer of ``caldav``: reads an iCloud account's calendars.

An app-specific password isn't limited to reading, so this module is what keeps
iCloud read-only: it sends ``PROPFIND`` and ``REPORT`` and nothing else. It
parses no iCalendar text.

No library error leaves this module or is logged: it can hold addresses, the
password or calendar text. A failure is a category, a class name, the stage that
failed and the HTTP status. What the libraries log themselves can hold the same
private text, so :func:`make_library_logs_safe` replaces it.
"""

import logging
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from functools import cache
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
# What only iCloud uses: their messages can quote addresses or part of an answer.
# ``quic`` and ``http3`` are the names ``qh3`` (HTTP/3) logs under.
_LIBRARIES = ("caldav", "niquests", "urllib3_future", "jh2", "quic", "http3")
# Held at the level, and their records are left alone. ``urllib3`` is Google's,
# and ``charset_normalizer`` is shared with it. Its ``TRACE`` records and the
# ``DEBUG`` ones of ``icalendar_searcher`` can hold part of what they read.
_HELD_AT_WARNING = (
    *_LIBRARIES,
    "urllib3",
    "charset_normalizer",
    "icalendar_searcher",
)
_CALDAV_SOURCE = os.path.dirname(caldav.__file__) + os.sep


class GatewayError(Exception):
    """A call or an answer failed.

    Every field is safe to log. ``calendar`` says which one, if one did.
    """

    def __init__(self, category: Category, error_class: str) -> None:
        super().__init__(category, error_class)
        self.category: Category = category
        self.error_class = error_class
        self.stage = ""
        self.status: int | None = None
        self.calendar = ""


@dataclass(frozen=True)
class RemoteCalendar:
    external_id: str
    name: str
    handle: object = field(repr=False)


def make_library_logs_safe() -> None:
    """Keep the libraries' warnings in the log, without their text.

    Safe to call again.
    """
    for name in _HELD_AT_WARNING:
        logging.getLogger(name).setLevel(logging.WARNING)
    for name in _LIBRARIES:
        # Adding the same handler twice does nothing.
        logging.getLogger(name).addHandler(_PRINTER)
    _replace_library_records()


@cache  # Once for the process.
def _replace_library_records() -> None:
    """Replace a library record's text as the record is made.

    A logger's filter is not run for its children's records, and a handler's only
    for its own. Every record is made here, ``caldav``'s writes to the root
    logger included.
    """
    make = logging.getLogRecordFactory()

    def safe_record(*args, **kwargs) -> logging.LogRecord:
        record = make(*args, **kwargs)
        # ``logging.makeLogRecord`` passes no name.
        library = (record.name or "").partition(".")[0] in _LIBRARIES
        if library or record.pathname.startswith(_CALDAV_SOURCE):
            _withhold(record)
        return record

    logging.setLogRecordFactory(safe_record)


def _withhold(record: logging.LogRecord) -> None:
    """Keep only what can't hold private text."""
    values = record.args.values() if isinstance(record.args, dict) else record.args
    raised = record.exc_info[1] if record.exc_info else None
    for value in (record.msg, *(values or ())):
        if raised is None and isinstance(value, BaseException):
            raised = value
    record.msg = (
        "icloud library message, text withheld: "
        "logger=%s level=%s at=%s.%s:%d error=%s status=%s"
    )
    record.args = (
        record.name,
        record.levelname,
        record.module,
        record.funcName,
        record.lineno,
        "none" if raised is None else type(raised).__name__,
        _status_of(raised) or "none",
    )
    record.exc_info = record.exc_text = record.stack_info = None


class _Printer(logging.Handler):
    """Print a library warning as MILES's own are when no log is set up.

    The libraries have handlers that do nothing, which would swallow it.
    """

    def emit(self, record: logging.LogRecord) -> None:
        last = logging.lastResort
        if last and record.levelno >= last.level and not logging.getLogger().handlers:
            last.handle(record)


_PRINTER = _Printer()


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
        self._stage = ""
        # Of the last answer in this stage.
        self._status: int | None = None
        self._client = self._call(
            "set_up",
            lambda: client_factory(
                url=ADDRESS,
                username=username,
                password=password,
                # Sent at once, so no ``.netrc`` entry is used in its place.
                auth_type="basic",
                timeout=TIMEOUT_SECONDS,
                features=_FEATURES,
                # Discovery sends requests that don't pass the session below.
                enable_rfc6764=False,
            ),
        )
        self._guard(self._client.session)

    def close(self) -> None:
        self._client.close()

    def calendars(self) -> list[RemoteCalendar]:
        """Every calendar of the account. Raises only :class:`GatewayError`."""
        return self._call("find_account", self._calendars)

    def event_texts(
        self, calendar: RemoteCalendar, start: date, end: date
    ) -> list[str] | None:
        """The iCalendar texts of the events that overlap ``start`` to ``end``.

        ``None`` if the calendar doesn't hold events. Raises only
        :class:`GatewayError`.
        """
        return self._call(
            "read_components",
            lambda: self._event_texts(calendar.handle, start, end),
        )

    def _begin(self, stage: str) -> None:
        self._stage, self._status = stage, None

    def _guard(self, session) -> None:
        """Check the address of everything the session sends, redirects included."""
        send = session.send

        def guarded_send(prepared, **kwargs):
            self._status = None
            _check_address(prepared.url)
            response = send(prepared, **kwargs)
            self._status = response.status_code
            return response

        session.send = guarded_send

    def _call(self, stage: str, action: Callable):
        """Run ``action``, turning any failure into a :class:`GatewayError`."""
        self._begin(stage)
        try:
            return action()
        except GatewayError as error:
            error.stage = error.stage or self._stage
            error.status = error.status or self._status
            raise
        except Exception as error:
            failure = GatewayError(_category(error), type(error).__name__)
            # The events were answered, so it is the reading that failed.
            answered = self._stage == "request_events" and self._status == 207
            failure.stage = "read_answer" if answered else self._stage
            failure.status = self._status
        # Raised outside the handler, so the library's error isn't kept on it.
        raise failure

    def _calendars(self) -> list[RemoteCalendar]:
        principal = self._client.principal()
        self._begin("list_calendars")
        found = principal.get_calendars()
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
        self._begin("request_events")
        response = self._client.report(
            str(calendar.url), _query(start - _PADDING, end + _PADDING), depth=1
        )
        if response.status != 207:
            raise GatewayError(_status_category(response.status), "HTTPError")
        self._stage = "read_answer"
        if response.tree is None or response.tree.tag != _MULTISTATUS:
            raise GatewayError("rejected", "UnexpectedAnswer")
        texts = []
        itself = _path(str(calendar.url))
        for result in response.parse_calendar_query():
            if result.status == 404:  # Just removed.
                continue
            if not result.calendar_data:
                # iCloud also lists the calendar itself. The ``href`` is a
                # decoded path: read as a URL, a ``#`` or ``?`` would cut it.
                if result.href.rstrip("/") == itself:
                    continue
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


def _check_address(url: str) -> None:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if (
        parts.scheme != "https"
        or not _NETLOC.fullmatch(parts.netloc)
        or not (host == _HOST or host.endswith(f".{_HOST}"))
    ):
        raise GatewayError("rejected", "RefusedAddress")


def _status_of(error: BaseException | None) -> int | None:
    """The HTTP status a library error carries, if it carries one."""
    status = getattr(error, "status", None)
    return status if isinstance(status, int) else None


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
