"""The iCloud gateway and provider, against a stand-in under the real client."""

import ast
import io
import logging
import os
import subprocess
import sys
from datetime import UTC, date
from pathlib import Path

import niquests
import pytest
from caldav.elements import cdav
from caldav.lib import error as dav_error
from pydantic import SecretStr

from conftest import SRC
from fake_icloud import (
    HOME,
    PRINCIPAL,
    SHARD,
    Calendar,
    FakeICloud,
    event_response,
    event_text,
    multistatus,
    response,
)
from miles.calendar.icloud.provider import ICloudProvider
from miles.calendar.model import ProviderError, PulledCalendar, Window
from miles.calendar.providers import build_providers
from miles.calendar.sources import check_sources
from miles.config import Settings

WINDOW = Window(start=date(2031, 3, 1), end=date(2031, 6, 1))
USERNAME = "ZQmarker-user@example.invalid"
PASSWORD = "ZQmarker-password"
GATEWAY = SRC / "miles" / "calendar" / "icloud" / "gateway.py"


def _provider(server: FakeICloud | None = None) -> ICloudProvider:
    return ICloudProvider(
        SecretStr(USERNAME),
        SecretStr(PASSWORD),
        client_factory=server.client if server else None,
        zone=UTC,
    )


def _server(**answers) -> FakeICloud:
    return FakeICloud(
        calendars={
            "home": Calendar("Home", (event_response("home", "one"),)),
            "work": Calendar("Work", (event_response("work", "two"),)),
        },
        **answers,
    )


def _pull(server: FakeICloud) -> dict[str, PulledCalendar]:
    return {calendar.name: calendar for calendar in _provider(server).pull(WINDOW)}


def _failure(server: FakeICloud) -> ProviderError:
    with pytest.raises(ProviderError) as caught:
        _provider(server).pull(WINDOW)
    return caught.value


def test_a_pull_reads_every_event_calendar() -> None:
    server = _server()
    server.calendars["tasks"] = Calendar("Reminders", components=("VTODO",))

    calendars = _pull(server)

    assert sorted(calendars) == ["Home", "Work"]
    home = calendars["Home"]
    assert home.complete
    assert home.external_id == "/123/calendars/home"
    assert [event.external_key for event in home.events] == ["one"]
    # Discovery moved to the account's numbered host.
    assert server.requests[-1].url.startswith("https://p07-caldav.icloud.com")


def test_every_request_is_a_signed_in_read_with_a_timeout() -> None:
    server = _server()

    _pull(server)

    assert server.requests[0].url == "https://caldav.icloud.com"
    assert {request.method for request in server.requests} == {"PROPFIND", "REPORT"}
    for request in server.requests:
        assert request.headers["Authorization"].startswith("Basic ")
        assert request.timeout == 30


def test_the_report_asks_for_events_over_a_wider_window_and_no_uid() -> None:
    server = _server()

    _pull(server)

    body = next(r.body for r in server.requests if r.method == "REPORT")
    assert 'name="VEVENT"' in body
    assert 'start="20310227T000000Z"' in body
    assert 'end="20310603T000000Z"' in body
    assert "UID" not in body
    assert "expand" not in body


def test_an_empty_calendar_is_complete() -> None:
    server = _server()
    server.calendars["home"].events = ()

    home = _pull(server)["Home"]

    assert home.complete
    assert home.events == ()


def test_an_event_removed_while_reading_is_left_out() -> None:
    server = _server()
    gone = (
        f"<response><href>{HOME}home/gone.ics</href>"
        "<status>HTTP/1.1 404 Not Found</status></response>"
    )
    server.calendars["home"].events += (gone,)

    home = _pull(server)["Home"]

    assert home.complete
    assert len(home.events) == 1


# A file name that starts with ``#`` or ``?``, as it is sent.
_ODD_NAMES = ["%23odd.ics", "%3Fodd.ics"]


def _with_data(href: str, uid: str) -> str:
    data = f"<C:calendar-data>{event_text(uid)}</C:calendar-data>"
    return response(href, data)


@pytest.mark.parametrize("name", _ODD_NAMES)
def test_an_event_with_an_odd_file_name_is_read(name: str) -> None:
    server = _server()
    server.calendars["home"].events += (_with_data(f"{HOME}home/{name}", "odd"),)

    home = _pull(server)["Home"]

    assert home.complete
    assert [event.external_key for event in home.events] == ["one", "odd"]


@pytest.mark.parametrize("name", _ODD_NAMES)
def test_an_odd_file_name_without_data_is_not_the_calendar(name: str) -> None:
    server = _server()
    bare = response(f"{HOME}home/{name}", "<getetag>1</getetag>")
    server.calendars["home"].events += (bare,)

    calendars = _pull(server)

    assert not calendars["Home"].complete
    assert calendars["Work"].complete


@pytest.mark.parametrize(
    "href",
    [f"{HOME}home/", f"{HOME}home", f"{SHARD}{HOME}home/", f"{SHARD}{HOME}home"],
)
def test_the_calendars_own_entry_is_skipped(href: str) -> None:
    server = _server()
    itself = response(href, "<getetag>1</getetag>")
    event = event_response("home", "one")
    server.calendars["home"].report = (207, multistatus(itself, event))

    home = _pull(server)["Home"]

    assert home.complete
    assert [event.external_key for event in home.events] == ["one"]


def test_an_entry_with_data_is_kept_whatever_its_address() -> None:
    server = _server()
    server.calendars["home"].events = (_with_data(f"{HOME}home/", "here"),)

    home = _pull(server)["Home"]

    assert [event.external_key for event in home.events] == ["here"]


def test_the_owners_declined_invite_is_dropped() -> None:
    server = _server()
    server.calendars["home"].events = (
        event_response(
            "home",
            "no",
            "DTSTART:20310310T090000Z",
            f"ATTENDEE;PARTSTAT=DECLINED:mailto:{USERNAME.upper()}",
        ),
    )

    assert _pull(server)["Home"].events == ()


_TRUNCATED = (
    f"<response><href>{HOME}home/</href>"
    "<status>HTTP/1.1 507 Insufficient Storage</status></response>"
)


@pytest.mark.parametrize(
    "report",
    [
        (500, ""),
        (200, multistatus()),
        (403, ""),
        (404, ""),
        (200, "<html><body>portal</body></html>"),
        (207, ""),
        (207, "<html/>"),
        (207, multistatus(_TRUNCATED)),
        (207, multistatus(response(f"{HOME}home/x.ics", "<getetag>1</getetag>"))),
        (207, multistatus(event_response("home", "bad", "DTSTART:nonsense"))),
        (302, "", {"Location": "https://other.invalid/"}),
        niquests.ConnectionError("lost"),
    ],
)
def test_one_failing_calendar_is_incomplete_and_the_rest_are_read(report) -> None:
    server = _server()
    server.calendars["home"].report = report

    calendars = _pull(server)

    assert not calendars["Home"].complete
    assert calendars["Home"].events == ()
    assert calendars["Work"].complete
    assert len(calendars["Work"].events) == 1


@pytest.mark.parametrize(
    ("answer", "category", "error_class"),
    [
        ((401, ""), "auth_failed", "AuthorizationError"),
        ((403, ""), "rejected", "AuthorizationError"),
        ((500, ""), "unreachable", "PropfindError"),
        ((400, ""), "rejected", "PropfindError"),
        ((429, ""), "unreachable", "RateLimitError"),
        (niquests.ConnectionError("x"), "unreachable", "ConnectionError"),
        (niquests.ReadTimeout("x"), "unreachable", "ReadTimeout"),
        (ValueError("x"), "rejected", "ValueError"),
    ],
)
def test_a_source_failure_has_a_category_and_a_class_name(
    answer, category: str, error_class: str
) -> None:
    server = _server(answers={("PROPFIND", HOME): answer})

    error = _failure(server)

    assert (error.category, error.error_class) == (category, error_class)


@pytest.mark.parametrize(
    ("status", "category", "error"),
    [(500, "unreachable", "HTTPError"), (403, "rejected", "AuthorizationError")],
)
def test_a_failing_calendar_is_logged_by_category(
    status, category, error, caplog
) -> None:
    server = _server()
    server.calendars["home"].report = (status, "")

    _pull(server)

    assert (
        "an icloud calendar failed: calendar=1 name='Home' stage=request_events "
        f"category={category} error={error} status={status}"
    ) in caplog.text
    assert "/123/" not in caplog.text


def test_a_refused_sign_in_is_tried_once() -> None:
    refused = (401, "")
    server = _server(answers={("PROPFIND", ""): refused, ("PROPFIND", "/"): refused})

    error = _failure(server)

    assert error.category == "auth_failed"
    assert len(server.requests) == 1


def test_a_refused_sign_in_at_one_calendar_fails_the_source() -> None:
    server = _server()
    server.calendars["home"].report = (401, "")

    assert _failure(server).category == "auth_failed"


def test_an_account_that_lists_nothing_is_not_believed() -> None:
    server = _server(answers={("PROPFIND", HOME): (207, multistatus())})

    error = _failure(server)

    assert (error.category, error.error_class) == ("rejected", "NoCalendars")


@pytest.mark.parametrize(
    "home",
    [
        "https://other.invalid/123/calendars/",
        "https://evilicloud.com/123/calendars/",
        "https://icloud.com.other.invalid/123/calendars/",
        "https://someone@p07-caldav.icloud.com/123/calendars/",
        "http://p07-caldav.icloud.com/123/calendars/",
    ],
)
def test_nothing_is_sent_to_another_host_or_over_plain_http(home: str) -> None:
    server = _server(home=home)

    error = _failure(server)

    assert error.category == "rejected"
    assert {r.url for r in server.requests} <= {
        "https://caldav.icloud.com",
        f"https://caldav.icloud.com{PRINCIPAL}",
    }


@pytest.mark.parametrize(
    "location", ["https://other.invalid/x", "http://caldav.icloud.com/x"]
)
def test_a_redirected_get_is_held_to_the_same_rule(location: str) -> None:
    """The library follows a ``GET``'s redirect by itself, past the gateway."""
    from miles.calendar.icloud.gateway import GatewayError, ICloudGateway

    class Redirecting(FakeICloud):
        def send(self, request, **kwargs):
            self.requests.append(request.url)
            result = niquests.Response()
            result.status_code = 302
            result.headers["Location"] = location
            result._content = b""
            result._content_consumed = True
            result.raw = io.BytesIO()
            result.url = request.url
            result.request = request
            return result

    server = Redirecting()
    sessions = []

    def factory(**kwargs):
        client = server.client(**kwargs)
        sessions.append(client.session)
        return client

    ICloudGateway(USERNAME, PASSWORD, client_factory=factory)

    with pytest.raises(GatewayError):
        sessions[0].get("https://caldav.icloud.com/start")
    assert server.requests == ["https://caldav.icloud.com/start"]


def test_the_communication_dump_is_switched_off(monkeypatch) -> None:
    monkeypatch.setenv("PYTHON_CALDAV_COMMDUMP", "1")
    monkeypatch.setattr(dav_error, "debug_dump_communication", "1")
    server = _server()
    seen = []

    class Spy(FakeICloud):
        def send(self, request, **kwargs):
            seen.append(
                (
                    "PYTHON_CALDAV_COMMDUMP" in os.environ,
                    bool(dav_error.debug_dump_communication),
                )
            )
            return super().send(request, **kwargs)

    _pull(Spy(calendars=server.calendars))

    assert seen
    assert set(seen) == {(False, False)}


def test_the_library_loggers_are_held_at_warning() -> None:
    for name in ("caldav", "niquests"):
        logging.getLogger(name).setLevel(logging.DEBUG)

    _provider(_server())

    for name in (
        "caldav",
        "niquests",
        "urllib3",
        "urllib3_future",
        "jh2",
        "quic",
        "http3",
        "charset_normalizer",
        "icalendar_searcher",
    ):
        assert logging.getLogger(name).level == logging.WARNING
        assert logging.getLogger(name).propagate


class _Collect(logging.Handler):
    """Every record, formatted in full and with all it carries."""

    def __init__(self) -> None:
        super().__init__(logging.NOTSET)
        self.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
        self.lines: list[str] = []
        self.records: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))
        self.records.append(repr(record.__dict__))

    @property
    def text(self) -> str:
        return "\n".join(self.lines + self.records)


@pytest.fixture
def root_log():
    handler = _Collect()
    logging.getLogger().addHandler(handler)
    yield handler
    logging.getLogger().removeHandler(handler)


_SECRET = f"ZQmarker-body {USERNAME} {PASSWORD} ZQmarker-title"
# As an error page is served: the library reads a body typed as XML as XML.
_PAGE = {"Content-Type": "text/html"}
_CALENDAR = "ZQmarker-address"
_REDIRECT = (302, "", {"Location": "https://other.invalid/ZQmarker-redirect"})
_EVENT = ("REPORT", f"{HOME}{_CALENDAR}/")
_COMPONENTS = ("PROPFIND", f"{HOME}{_CALENDAR}/")
_SIGN_IN = (("PROPFIND", ""), ("PROPFIND", "/"))


def _marked(answers: dict, *events: str) -> FakeICloud:
    return FakeICloud(
        calendars={_CALENDAR: Calendar("Home", events)}, answers=dict(answers)
    )


def _line(stage: str, category: str, error: str, status, *, one=True) -> str:
    what = "an icloud calendar failed" if one else "the icloud pull failed"
    which = "calendar=1 name='Home' " if one else ""
    return (
        f"{what}: {which}stage={stage} category={category} "
        f"error={error} status={status}"
    )


def _sign_in(answer) -> dict:
    return dict.fromkeys(_SIGN_IN, answer)


_ELEMENT = response(f"{HOME}{_CALENDAR}/x.ics", "").replace(
    "</response>", "<ZQmarker-element/></response>"
)
_NO_DATA = response(f"{HOME}{_CALENDAR}/x.ics", "<getetag>ZQmarker-tag</getetag>")
_BAD_EVENT = event_response(
    _CALENDAR,
    "ZQmarker-uid",
    "SUMMARY:ZQmarker-title",
    "DESCRIPTION:ZQmarker-text",
    "DTSTART:ZQmarker-start",
)
_LOST = niquests.ConnectionError(_SECRET)

# Name: (answers, the line MILES logs)
_FAILURES = {
    "sign-in refused": (
        _sign_in((401, _SECRET, _PAGE)),
        _line("find_account", "auth_failed", "AuthorizationError", 401, one=False),
    ),
    "sign-in error": (
        _sign_in((500, _SECRET, _PAGE)),
        _line("find_account", "unreachable", "PropfindError", 500, one=False),
    ),
    "unreachable": (
        _sign_in(_LOST),
        _line("find_account", "unreachable", "ConnectionError", "none", one=False),
    ),
    "listing error": (
        {("PROPFIND", HOME): (503, _SECRET, _PAGE)},
        _line("list_calendars", "unreachable", "PropfindError", 503, one=False),
    ),
    "no calendars": (
        {("PROPFIND", HOME): (207, multistatus())},
        _line("list_calendars", "rejected", "NoCalendars", 207, one=False),
    ),
    "listing redirected": (
        {("PROPFIND", HOME): _REDIRECT},
        _line("list_calendars", "rejected", "PropfindError", 302, one=False),
    ),
    "components error": (
        {_COMPONENTS: (500, _SECRET, _PAGE)},
        _line("read_components", "unreachable", "PropfindError", 500),
    ),
    "components lost": (
        {_COMPONENTS: _LOST},
        _line("read_components", "unreachable", "ConnectionError", "none"),
    ),
    "events error": (
        {_EVENT: (500, _SECRET, _PAGE)},
        _line("request_events", "unreachable", "HTTPError", 500),
    ),
    "events lost": (
        {_EVENT: _LOST},
        _line("request_events", "unreachable", "ConnectionError", "none"),
    ),
    "events library error": (
        {_EVENT: ValueError(_SECRET)},
        _line("request_events", "rejected", "ValueError", "none"),
    ),
    "events redirected": (
        {_EVENT: _REDIRECT},
        _line("request_events", "rejected", "HTTPError", 302),
    ),
    "answer not XML": (
        {_EVENT: (207, "ZQmarker-body <not xml")},
        _line("read_answer", "rejected", "XMLSyntaxError", 207),
    ),
    "answer not a multistatus": (
        {_EVENT: (207, "<ZQmarker-body/>")},
        _line("read_answer", "rejected", "UnexpectedAnswer", 207),
    ),
    "answer without data": (
        {_EVENT: (207, multistatus(_NO_DATA))},
        _line("read_answer", "rejected", "MissingCalendarData", 207),
    ),
    "answer with an extra element": (
        {_EVENT: (207, multistatus(_ELEMENT))},
        _line("read_answer", "rejected", "MissingCalendarData", 207),
    ),
    "event text": (
        {_EVENT: (207, multistatus(_BAD_EVENT))},
        _line(
            "parse_events",
            "rejected",
            "UnreadableCalendarText cause=BrokenCalendarProperty",
            "none",
        ),
    ),
    "refused at a calendar": (
        {_EVENT: (401, _SECRET, _PAGE)},
        "the icloud pull failed: calendar=1 name='Home' stage=request_events "
        "category=auth_failed error=AuthorizationError status=401",
    ),
}


@pytest.mark.parametrize("level", [logging.WARNING, logging.DEBUG])
@pytest.mark.parametrize("case", _FAILURES)
def test_a_failure_is_logged_once_with_safe_facts(
    case: str, level: int, root_log, caplog
) -> None:
    answers, line = _FAILURES[case]
    caplog.set_level(level)
    provider = _provider(_marked(answers))
    for name in ("caldav", "niquests", "urllib3_future"):
        caplog.set_level(level, logger=name)  # As if a developer lowered them.

    shown = ""  # What a status is made from.
    try:
        provider.pull(WINDOW)
    except ProviderError as error:
        assert error.__context__ is None
        shown = f"{error!r} {error} {error.args} {vars(error)}"

    ours = [r for r in caplog.records if r.name.startswith("miles.")]
    assert [r.getMessage() for r in ours] == [line]
    assert "ZQmarker" not in root_log.text + caplog.text
    assert "other.invalid" not in root_log.text
    assert "ZQmarker" not in shown
    assert "stage" not in shown


@pytest.mark.parametrize(
    ("case", "source"),
    [
        ("events redirected", "logger=caldav level=WARNING at=base_client."),
        ("answer with an extra element", "logger=caldav level=WARNING at=error."),
    ],
)
def test_the_librarys_own_warnings_arrive_without_their_text(
    case: str, source: str, root_log
) -> None:
    _pull(_marked(_FAILURES[case][0]))

    assert any(
        f"icloud library message, text withheld: {source}" in line
        for line in root_log.lines
    )


def _raise_and_log(name: str) -> None:
    logger = logging.getLogger(name)
    try:
        raise dav_error.ReportError(url=_SECRET, reason=_SECRET, status=507)
    except dav_error.ReportError as error:
        logger.warning("ZQmarker %s", _SECRET, exc_info=True, stack_info=True)
        logger.warning("Retrying (%r): %s", error, _SECRET)
        logger.warning(error)
        logger.warning("%(path)s", {"path": _SECRET})


@pytest.mark.parametrize(
    "name",
    [
        "caldav",
        "caldav.response",
        "niquests",
        "urllib3_future.connectionpool",
        "urllib3_future._async.connectionpool",
        "jh2.hpack.table",
        "quic",
        "http3",
    ],
)
def test_a_library_record_keeps_only_safe_facts(name: str, root_log, caplog) -> None:
    _provider(_server())
    _provider(_server())  # Installed again.
    own = _Collect()
    logging.getLogger(name).addHandler(own)

    _raise_and_log(name)

    logging.getLogger(name).removeHandler(own)
    start = (
        f"WARNING {name} icloud library message, text withheld: logger={name} "
        "level=WARNING at=test_calendar_icloud_provider._raise_and_log:"
    )
    ends = [line.rpartition(" error=")[2] for line in own.lines]
    assert ends == ["ReportError status=507"] * 3 + ["none status=none"]
    assert own.lines == root_log.lines
    assert all(line.startswith(start) for line in own.lines)
    assert "ZQmarker" not in own.text + root_log.text + caplog.text
    assert all("\n" not in line for line in own.lines)


def test_caldavs_writes_to_the_root_logger_are_made_safe(root_log) -> None:
    _provider(_server())
    # As several of its modules do: the module-level call, from a caldav file.
    source = "def write(value):\n    logging.error('object %s', value)\n"
    names = {"logging": logging}
    exec(compile(source, cdav.__file__, "exec"), names)

    names["write"](_SECRET)

    (line,) = root_log.lines
    assert line == (
        "ERROR root icloud library message, text withheld: logger=root "
        "level=ERROR at=cdav.write:2 error=none status=none"
    )


def test_other_records_are_left_alone(root_log) -> None:
    _provider(_server())

    logging.getLogger("urllib3.connectionpool").warning("Retrying: %s", "/google/")
    logging.getLogger("caldavish").warning("kept %s", "as is")
    logging.warning("from elsewhere")
    assert logging.makeLogRecord({"msg": "rebuilt"}).msg == "rebuilt"

    assert root_log.lines == [
        "WARNING urllib3.connectionpool Retrying: /google/",
        "WARNING caldavish kept as is",
        "WARNING root from elsewhere",
    ]


def test_icloud_uses_the_fork_of_urllib3_under_its_own_name() -> None:
    """So ``urllib3``'s records are never iCloud's, and are left readable."""
    from niquests import adapters

    assert adapters.PoolManager.__module__.startswith("urllib3_future.")


def test_a_library_warning_that_is_handled_isnt_printed_again(
    root_log, monkeypatch
) -> None:
    spare = _Collect()
    spare.setLevel(logging.WARNING)
    monkeypatch.setattr(logging, "lastResort", spare)
    _provider(_server())

    logging.getLogger("niquests").warning("once")

    assert len(root_log.lines) == 1
    assert spare.lines == []


_APP = """
import logging, sys
from datetime import UTC, date

sys.path.insert(0, "tests")
import qh3  # Gives its loggers handlers that do nothing, as in the app.
from fake_icloud import HOME, Calendar, FakeICloud
from pydantic import SecretStr

from miles.calendar.icloud.provider import ICloudProvider
from miles.calendar.model import Window

server = FakeICloud(
    calendars={"gym": Calendar("Gym")},
    answers={("REPORT", HOME + "gym/"): (
        302, "", {"Location": "https://other.invalid/ZQmarker-redirect"}
    )},
)
provider = ICloudProvider(
    SecretStr("made-up-user"), SecretStr("made-up-pass"),
    client_factory=server.client, zone=UTC,
)
provider.pull(Window(start=date(2031, 3, 1), end=date(2031, 6, 1)))
for name in ("urllib3_future.pool", "jh2.hpack.table", "quic", "http3"):
    logging.getLogger(name).warning("ZQmarker-path")
assert not logging.getLogger().handlers
"""


def test_library_warnings_are_printed_when_no_log_is_set_up() -> None:
    """As in the app, which configures no handler."""
    done = subprocess.run(
        [sys.executable, "-c", _APP],
        cwd=SRC.parent,
        capture_output=True,
        text=True,
        check=True,
    )

    assert "logger=caldav level=WARNING at=base_client." in done.stderr
    for name in ("urllib3_future.pool", "jh2.hpack.table", "quic", "http3"):
        assert f"logger={name} level=WARNING" in done.stderr
    assert "stage=request_events" in done.stderr
    assert "ZQmarker" not in done.stderr


# The pull runs on a thread of its own, as the scheduler's does.
_INVITE = """
import sys, threading, warnings
from datetime import UTC, date

sys.path.insert(0, "tests")
from fake_icloud import Calendar, FakeICloud, event_response
from pydantic import SecretStr

from miles.calendar.icloud.provider import ICloudProvider
from miles.calendar.model import Window

start = "DTSTART;TZID=/ZQmarker-zone/Europe/Berlin:20310401T090000"
server = FakeICloud(
    calendars={"home": Calendar("Home", (event_response("home", "one", start),))}
)
provider = ICloudProvider(
    SecretStr("made-up-user"), SecretStr("made-up-pass"),
    client_factory=server.client, zone=UTC,
)


def pull():
    [calendar] = provider.pull(Window(start=date(2031, 3, 1), end=date(2031, 6, 1)))
    print(calendar.complete, [str(e.starts_at) for e in calendar.events])


thread = threading.Thread(target=pull)
thread.start()
thread.join()
warnings.warn("another module's warning")
"""


def test_an_invites_zone_name_is_not_printed() -> None:
    """``icalendar`` warns with the name, which whoever sent the invite wrote."""
    done = subprocess.run(
        [sys.executable, "-c", _INVITE],
        cwd=SRC.parent,
        capture_output=True,
        text=True,
        check=True,
    )

    assert done.stdout == "True ['2031-04-01 07:00:00+00:00']\n"
    assert "ZQmarker" not in done.stderr
    assert "another module's warning" in done.stderr


@pytest.mark.parametrize(
    ("name", "logged"),
    [
        ("Gym", "name='Gym'"),
        ("Bo's 2031 plans", 'name="Bo\'s 2031 plans"'),
        ("Two\n\nlines\u2028here\u202e", "name='Two lines here\\u202e'"),
        ("x" * 80, f"name='{'x' * 60}'"),
        ("", ""),
        ("   ", ""),
        ("someone@example.invalid", ""),
        ("mailto:someone", ""),
        ("/123/calendars/home", ""),
        ("someone%40example.invalid", ""),
        ("+64 21 000 0000", ""),
        ("Zqmarker-User's", ""),
        ("old zqmarker-password", ""),
    ],
)
def test_a_calendar_name_is_logged_only_if_it_cant_be_private(
    name: str, logged: str, caplog
) -> None:
    server = FakeICloud(calendars={"one": Calendar(name, report=(500, ""))})

    _pull(server)

    which = f"calendar=1 {logged}".rstrip()
    assert f"an icloud calendar failed: {which} stage=" in caplog.text


def test_the_index_is_the_calendars_place_in_the_accounts_list(caplog) -> None:
    server = _server()
    server.calendars["work"].report = (500, "")

    _pull(server)

    assert "calendar=2 name='Work' " in caplog.text


def test_a_refused_address_is_logged_by_stage(caplog) -> None:
    _failure(_server(home="https://other.invalid/ZQmarker-home/"))

    line = _line("list_calendars", "rejected", "RefusedAddress", "none", one=False)
    assert line in caplog.text
    assert "other.invalid" not in caplog.text


def test_a_failure_outside_the_gateways_calls_is_logged(caplog) -> None:
    def factory(**kwargs):
        client = _server().client(**kwargs)

        def fail():
            raise KeyError(_SECRET)

        client.close = fail
        return client

    provider = ICloudProvider(
        SecretStr(USERNAME), SecretStr(PASSWORD), client_factory=factory, zone=UTC
    )

    with pytest.raises(ProviderError):
        provider.pull(WINDOW)

    assert _line("unknown", "rejected", "KeyError", "none", one=False) in caplog.text
    assert "ZQmarker" not in caplog.text


def test_a_client_that_cant_be_built_is_logged_at_set_up(caplog) -> None:
    def factory(**kwargs):
        raise TypeError(_SECRET)

    provider = ICloudProvider(
        SecretStr(USERNAME), SecretStr(PASSWORD), client_factory=factory, zone=UTC
    )

    with pytest.raises(ProviderError):
        provider.pull(WINDOW)

    assert _line("set_up", "rejected", "TypeError", "none", one=False) in caplog.text
    assert "ZQmarker" not in caplog.text


def test_without_the_stand_in_the_suite_guard_stops_the_real_client() -> None:
    with pytest.raises(ProviderError) as caught:
        _provider().pull(WINDOW)

    assert caught.value.error_class == "OutsideConnectionRefused"


def test_the_factory_builds_icloud_only_when_configured() -> None:
    bare = Settings()
    assert build_providers(bare, check_sources(bare)) == []

    settings = Settings(icloud_username=USERNAME, icloud_app_password=PASSWORD)
    (provider,) = build_providers(settings, check_sources(settings))

    assert isinstance(provider, ICloudProvider)
    assert provider.source == "icloud"


_WRITES = {
    "save",
    "save_event",
    "save_todo",
    "save_with_invites",
    "add_event",
    "add_todo",
    "delete",
    "put",
    "post",
    "set_properties",
    "proppatch",
    "make_calendar",
    "mkcalendar",
    "mkcol",
    "request",
}


def _writes(source: str) -> set[str]:
    """The writing names a module refers to, however it reaches them."""
    found = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute):
            found.add(node.attr)
        elif isinstance(node, ast.Name):
            found.add(node.id)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.add(node.value)
    return found & _WRITES


def test_the_gateway_refers_to_no_writing_method() -> None:
    assert _writes(Path(GATEWAY).read_text(encoding="utf-8")) == set()


@pytest.mark.parametrize("name", sorted(_WRITES))
def test_the_write_guard_reports_each_method(name: str) -> None:
    assert _writes(f"calendar.{name}()") == {name}
    assert _writes(f"getattr(calendar, '{name}')()") == {name}
