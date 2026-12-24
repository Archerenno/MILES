"""The iCloud gateway and provider, against a stand-in under the real client."""

import ast
import io
import logging
import os
from datetime import UTC, date
from pathlib import Path

import niquests
import pytest
from caldav.lib import error as dav_error
from pydantic import SecretStr

from conftest import SRC
from fake_icloud import (
    HOME,
    PRINCIPAL,
    Calendar,
    FakeICloud,
    event_response,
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
    ("status", "category"), [(500, "unreachable"), (403, "rejected")]
)
def test_a_failing_calendar_is_logged_by_category(status, category, caplog) -> None:
    server = _server()
    server.calendars["home"].report = (status, "")

    _pull(server)

    assert f"an icloud calendar failed: {category}" in caplog.text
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

    for name in ("caldav", "niquests", "urllib3", "urllib3_future"):
        assert logging.getLogger(name).level == logging.WARNING


@pytest.mark.parametrize(
    "answers",
    [
        {("PROPFIND", HOME): (401, f"{USERNAME} {PASSWORD}")},
        {("PROPFIND", HOME): niquests.ConnectionError(f"{USERNAME} {PASSWORD}")},
        {("REPORT", f"{HOME}home/"): (500, f"{USERNAME} {PASSWORD}")},
        {("REPORT", f"{HOME}home/"): ValueError(f"{USERNAME} {PASSWORD}")},
    ],
)
def test_no_credential_or_library_error_is_logged_or_kept(answers, caplog) -> None:
    # At the levels MILES runs with: nothing configures the root logger.
    server = _server(answers=answers)

    try:
        shown = repr(_pull(server))
    except ProviderError as error:
        assert error.__context__ is None
        shown = f"{error!r} {error} {error.args}"

    assert "ZQmarker" not in shown
    assert "ZQmarker" not in caplog.text


_ELEMENT = response(f"{HOME}ZQmarker-cal/x.ics", "").replace(
    "</response>", "<ZQmarker-element/></response>"
)
_WARNED = {
    "redirect": (302, "", {"Location": "https://other.invalid/ZQmarker-redirect"}),
    "element": (207, multistatus(_ELEMENT)),
    "not-xml": (207, "ZQmarker-body <not xml"),
}


class _Collect(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.NOTSET)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(self.format(record))


@pytest.fixture
def root_log():
    handler = _Collect()
    logging.getLogger().addHandler(handler)
    yield handler.messages
    logging.getLogger().removeHandler(handler)


@pytest.mark.parametrize("level", [logging.WARNING, logging.DEBUG])
@pytest.mark.parametrize(
    "order",
    [("redirect", "element", "not-xml"), ("not-xml", "redirect", "element")],
)
def test_nothing_a_server_sends_is_logged(order, level, root_log, caplog) -> None:
    caplog.set_level(level)

    for name in order:
        server = FakeICloud(
            calendars={"ZQmarker-cal": Calendar("Home", report=_WARNED[name])}
        )
        assert not _pull(server)["Home"].complete

    logged = "\n".join(root_log)
    assert "an icloud calendar failed" in logged
    assert "ZQmarker" not in logged


@pytest.mark.parametrize(
    "name",
    [
        "niquests",
        "urllib3.connectionpool",
        "urllib3_future.connectionpool",
    ],
)
def test_an_http_library_warning_is_not_passed_on(name: str, root_log) -> None:
    _provider(_server())

    logging.getLogger(name).warning("Retrying: %s", "/ZQmarker-cal/")
    logging.warning("from elsewhere")

    assert root_log == ["from elsewhere"]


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
