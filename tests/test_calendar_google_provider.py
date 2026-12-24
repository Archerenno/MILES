"""The Google Calendar provider. Every answer is invented; nothing is sent."""

import json
import logging
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import pytest
import requests
from google.auth import exceptions
from sqlmodel import Session, select

from conftest import SRC
from miles.calendar.google import provider as google_provider
from miles.calendar.google.provider import API_ROOT, GoogleProvider, ReadOnlySession
from miles.calendar.model import ProviderError, Window
from miles.calendar.providers import build_providers
from miles.calendar.service import build_calendar_service
from miles.calendar.sources import (
    READONLY_SCOPE,
    check_sources,
    client_file_path,
    token_file_path,
)
from miles.calendar.text import repair_title
from miles.config import Settings
from miles.db.calendar import CalendarSource
from miles.db.migrate import migrate_to_head

ZONE = ZoneInfo("Pacific/Auckland")
WINDOW = Window(date(2031, 3, 1), date(2031, 10, 1))
ACCESS = "MARKER-ACCESS-TOKEN"
NEW_ACCESS = "MARKER-NEW-ACCESS-TOKEN"
REFRESH = "MARKER-REFRESH-TOKEN"
CLIENT_SECRET = "MARKER-CLIENT-SECRET"
PRIVATE_TEXT = "MARKER-PRIVATE-TEXT"
MARKERS = (ACCESS, NEW_ACCESS, REFRESH, CLIENT_SECRET, PRIVATE_TEXT)
LIST = "/users/me/calendarList"
TOKEN_URL = "https://oauth2.googleapis.com/token"


def events_path(calendar: str) -> str:
    return f"/calendars/{calendar}/events"


def calendars(*ids: str, token: str | None = None) -> dict:
    body = {
        "kind": "calendar#calendarList",
        "items": [{"id": i, "summary": f"name of {i}"} for i in ids],
    }
    return body if token is None else body | {"nextPageToken": token}


def event(key: str, **changes: object) -> dict:
    return {
        "id": key,
        "summary": "invented",
        "start": {"date": "2031-04-01"},
        "end": {"date": "2031-04-02"},
    } | changes


def events(*keys: str, token: str | None = None) -> dict:
    body = {"kind": "calendar#events", "items": [event(k) for k in keys]}
    return body if token is None else body | {"nextPageToken": token}


class Response:
    def __init__(self, status: int, body: object) -> None:
        self.status_code = status
        self._body = body

    def json(self) -> object:
        if isinstance(self._body, str):
            return json.loads(self._body)
        return self._body


class FakeSession:
    """Answers ``GET`` under the Calendar API, per path, in order. Nothing else.

    An answer is a JSON body, a ``(status, body)`` pair or an error to raise.
    """

    def __init__(self, answers: dict[str, list]) -> None:
        self.answers = {path: list(queue) for path, queue in answers.items()}
        self.calls: list[tuple[str, dict]] = []
        self.closed = False

    def __call__(self, credentials: object, auth_request: object) -> FakeSession:
        self.credentials = credentials
        return self

    def request(self, method: str, url: str, **kwargs: object) -> Response:
        assert method == "GET", method
        assert url.startswith(API_ROOT + "/"), url
        assert 0 < kwargs["timeout"] <= 30
        assert kwargs["allow_redirects"] is False
        path = url.removeprefix(API_ROOT)
        self.calls.append((path, kwargs["params"]))
        answer = self.answers[path].pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return Response(*answer) if isinstance(answer, tuple) else Response(200, answer)

    def close(self) -> None:
        self.closed = True


def token(**changes: object) -> dict:
    return {
        "token": ACCESS,
        "refresh_token": REFRESH,
        "client_id": "invented-id",
        "client_secret": CLIENT_SECRET,
        "scopes": [READONLY_SCOPE],
        "expiry": "2099-01-01T00:00:00Z",
    } | changes


def write_token(private_dir: Path, content: object) -> Path:
    path = token_file_path(private_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")
    return path


def make(settings: Settings, answers: dict) -> tuple[GoogleProvider, FakeSession]:
    write_token(settings.private_dir, token())
    session = FakeSession(answers)
    provider = GoogleProvider(settings.private_dir, session_factory=session, zone=ZONE)
    return provider, session


def failure(provider: GoogleProvider) -> ProviderError:
    with pytest.raises(ProviderError) as raised:
        provider.pull(WINDOW)
    return raised.value


def test_short_and_empty_pages_with_a_token_continue(settings: Settings) -> None:
    provider, session = make(
        settings,
        {
            LIST: [calendars("a", token="c1"), calendars("b")],
            events_path("a"): [
                events("1", token="p1"),
                events(token="p2"),
                events("2"),
            ],
            events_path("b"): [events()],
        },
    )

    pulled = provider.pull(WINDOW)

    assert [(c.external_id, c.name, c.complete) for c in pulled] == [
        ("a", "name of a", True),
        ("b", "name of b", True),
    ]
    assert [e.external_key for e in pulled[0].events] == ["1", "2"]
    assert [p.get("pageToken") for path, p in session.calls] == [
        None,
        "c1",
        None,
        "p1",
        "p2",
        None,
    ]
    assert session.closed


def test_the_request_parameters(settings: Settings) -> None:
    provider, session = make(
        settings, {LIST: [calendars("a")], events_path("a"): [events()]}
    )

    provider.pull(WINDOW)

    listing, reading = (params for _, params in session.calls)
    assert "summaryOverride" in listing["fields"]
    assert "nextPageToken" in listing["fields"]
    fields = reading.pop("fields")
    for name in (
        "nextPageToken",
        "eventType",
        "status",
        "transparency",
        "recurringEventId",
        "iCalUID",
        "attendees(self,responseStatus)",
    ):
        assert name in fields
    assert reading == {
        "singleEvents": "true",
        "showDeleted": "false",
        "maxAttendees": "1",
        # Local midnight: NZDT in March, NZST at the end of September.
        "timeMin": "2031-02-28T11:00:00+00:00",
        "timeMax": "2031-09-30T11:00:00+00:00",
    }


def test_a_calendar_id_is_quoted_into_the_path(settings: Settings) -> None:
    provider, _ = make(
        settings,
        {
            LIST: [calendars("a/b#c@example.invalid")],
            events_path("a%2Fb%23c%40example.invalid"): [events()],
        },
    )
    assert provider.pull(WINDOW)[0].complete


def test_dropped_events_are_not_returned(settings: Settings) -> None:
    body = events("kept")
    body["items"].append(event("gone", status="cancelled"))
    provider, _ = make(settings, {LIST: [calendars("a")], events_path("a"): [body]})
    assert [e.external_key for e in provider.pull(WINDOW)[0].events] == ["kept"]


@pytest.mark.parametrize(
    "bad",
    [
        (500, {}),
        (403, {}),
        requests.Timeout(PRIVATE_TEXT),
        (200, "not json " + PRIVATE_TEXT),
        (200, []),
        {},
        {"kind": "calendar#events", "items": None},
        {"kind": "calendar#events", "items": [{"id": PRIVATE_TEXT}]},
        events("9", token="p1"),
        events("9") | {"nextPageToken": 5},
    ],
)
def test_a_failure_on_a_later_page_marks_only_that_calendar(
    settings: Settings, bad: object, caplog: pytest.LogCaptureFixture
) -> None:
    provider, _ = make(
        settings,
        {
            LIST: [calendars("a", "b")],
            events_path("a"): [events("1", token="p1"), bad],
            events_path("b"): [events("2")],
        },
    )

    first, second = provider.pull(WINDOW)

    assert (first.complete, first.events) == (False, ())
    assert second.complete
    assert [e.external_key for e in second.events] == ["2"]
    assert "a google calendar failed" in caplog.text
    assert PRIVATE_TEXT not in caplog.text


def rate_limit(reason: str) -> tuple:
    return (403, {"error": {"errors": [{"reason": reason}]}})


@pytest.mark.parametrize(
    ("answer", "category"),
    [
        ((401, {}), "needs_sign_in"),
        (requests.Timeout(PRIVATE_TEXT), "unreachable"),
        (requests.ConnectionError(PRIVATE_TEXT), "unreachable"),
        (requests.exceptions.ChunkedEncodingError(PRIVATE_TEXT), "unreachable"),
        (exceptions.TransportError(PRIVATE_TEXT), "unreachable"),
        (exceptions.TimeoutError(PRIVATE_TEXT), "unreachable"),
        ((500, {}), "unreachable"),
        ((502, "<html>"), "unreachable"),
        ((408, {}), "unreachable"),
        ((429, {}), "unreachable"),
        (rate_limit("rateLimitExceeded"), "unreachable"),
        (rate_limit("userRateLimitExceeded"), "unreachable"),
        (rate_limit("forbidden"), "rejected"),
        ((403, "not json"), "rejected"),
        ((400, {}), "rejected"),
        ((404, {}), "rejected"),
        ((302, {}), "rejected"),
        ((200, "not json " + PRIVATE_TEXT), "rejected"),
        (calendars("a") | {"kind": "other"}, "rejected"),
        (calendars("a") | {"items": [{"summary": PRIVATE_TEXT}]}, "rejected"),
        (RuntimeError(PRIVATE_TEXT), "rejected"),
    ],
)
def test_a_failed_calendar_list_raises(
    settings: Settings, answer: object, category: str
) -> None:
    provider, session = make(settings, {LIST: [calendars(token="c1"), answer]})

    error = failure(provider)

    assert error.category == category
    assert PRIVATE_TEXT not in f"{error} {error!r} {error.args}"
    assert error.__context__ is None
    assert session.closed


def test_a_401_on_a_calendar_fails_the_whole_source(settings: Settings) -> None:
    provider, _ = make(
        settings, {LIST: [calendars("a", "b")], events_path("a"): [(401, {})]}
    )
    assert failure(provider).category == "needs_sign_in"


@pytest.mark.parametrize(
    "content",
    [
        None,
        [],
        {},
        token(scopes=[]),
        token(scopes=[READONLY_SCOPE, "https://www.googleapis.com/auth/calendar"]),
        {k: v for k, v in token().items() if k != "refresh_token"},
        token(expiry=PRIVATE_TEXT),
    ],
)
def test_an_unusable_token_needs_sign_in(settings: Settings, content: object) -> None:
    provider, session = make(settings, {})
    write_token(settings.private_dir, content)
    assert failure(provider).category == "needs_sign_in"
    assert session.calls == []


def test_no_token_file_needs_sign_in(settings: Settings) -> None:
    provider = GoogleProvider(settings.private_dir, session_factory=FakeSession({}))
    assert failure(provider).category == "needs_sign_in"


def test_a_token_in_an_unsafe_folder_is_not_read(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider, session = make(settings, {})
    monkeypatch.setattr(google_provider, "is_safe_path", lambda *args: False)

    reads: list[Path] = []
    monkeypatch.setattr(Path, "read_bytes", reads.append)
    assert failure(provider).category == "needs_sign_in"
    assert reads == []
    assert session.calls == []


def test_a_repeated_page_token_stops_the_paging(settings: Settings) -> None:
    again = calendars(token="c1")
    provider, session = make(settings, {LIST: [again, again, again]})
    assert failure(provider).category == "rejected"
    assert len(session.calls) == 2


def test_a_folder_that_turned_unsafe_is_not_written(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    network = Google(monkeypatch)
    network.token_answers = [granted()]
    network.api_answers = [(200, calendars())]
    path = expired(settings)
    before = path.read_bytes()
    answers = iter([True, False])
    monkeypatch.setattr(google_provider, "is_safe_path", lambda *args: next(answers))

    assert GoogleProvider(settings.private_dir).pull(WINDOW) == []
    assert path.read_bytes() == before


def test_the_read_only_session_takes_only_a_path() -> None:
    session = FakeSession({})
    with pytest.raises(ValueError):
        ReadOnlySession(session).get("@evil.example/x", {})
    assert session.calls == []
    assert [n for n in vars(ReadOnlySession) if not n.startswith("_")] == ["get"]


class Google:
    """Stands in for the network, below the real library's sessions."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.token_answers: list = []
        self.api_answers: list = []
        self.sent: list[requests.PreparedRequest] = []
        self.timeouts: list[float] = []
        monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", self._send)
        monkeypatch.setattr("time.sleep", lambda seconds: None)

    def _send(self, request, **kwargs):
        self.sent.append(request)
        self.timeouts.append(kwargs["timeout"])
        url = request.url.split("?")[0]
        if url == TOKEN_URL:
            assert request.method == "POST"
            queue = self.token_answers
        else:
            assert request.method == "GET" and url.startswith(API_ROOT + "/")
            queue = self.api_answers
        # The last answer repeats, as the library retries.
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(answer, BaseException):
            raise answer
        status, body = answer
        response = requests.Response()
        response.status_code = status
        response._content = json.dumps(body).encode()
        response.url = request.url
        response.request = request
        return response


def granted() -> tuple:
    return (200, {"access_token": NEW_ACCESS, "expires_in": 3600})


def expired(settings: Settings) -> Path:
    return write_token(settings.private_dir, token(expiry="2001-01-01T00:00:00Z"))


def test_an_expired_token_is_refreshed_and_rewritten(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    network = Google(monkeypatch)
    network.token_answers = [granted()]
    network.api_answers = [(200, calendars())]
    path = expired(settings)

    assert GoogleProvider(settings.private_dir).pull(WINDOW) == []

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["token"] == NEW_ACCESS
    assert saved["refresh_token"] == REFRESH
    assert saved["scopes"] == [READONLY_SCOPE]
    refresh, listing = network.sent
    assert parse_qs(refresh.body.decode())["scope"] == [READONLY_SCOPE]
    assert listing.headers["authorization"] == f"Bearer {NEW_ACCESS}"
    assert urlsplit(listing.url).hostname == "www.googleapis.com"
    assert all(0 < timeout <= 30 for timeout in network.timeouts)
    assert [p.name for p in path.parent.iterdir()] == [path.name]


def test_an_unchanged_token_is_not_rewritten(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    network = Google(monkeypatch)
    network.api_answers = [(200, calendars())]
    path = write_token(settings.private_dir, token())
    before = path.read_bytes()

    GoogleProvider(settings.private_dir).pull(WINDOW)

    assert path.read_bytes() == before


def test_a_failed_replace_is_reported_and_the_pull_goes_on(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    network = Google(monkeypatch)
    network.token_answers = [granted()]
    network.api_answers = [(200, calendars())]
    path = expired(settings)
    before = path.read_bytes()

    def fail(source: object, target: object) -> None:
        raise PermissionError(PRIVATE_TEXT)

    monkeypatch.setattr(os, "replace", fail)

    assert GoogleProvider(settings.private_dir).pull(WINDOW) == []
    assert path.read_bytes() == before
    assert "saving the google token failed: PermissionError" in caplog.text
    assert PRIVATE_TEXT not in caplog.text


@pytest.mark.parametrize(
    ("answer", "category"),
    [
        ((400, {"error": "invalid_grant"}), "needs_sign_in"),
        ((401, {"error": "invalid_client"}), "needs_sign_in"),
        ((400, {"error": "temporarily_unavailable"}), "unreachable"),
        ((408, {}), "unreachable"),
        ((429, {}), "unreachable"),
        ((500, {}), "unreachable"),
        ((502, {}), "unreachable"),
        ((503, {}), "unreachable"),
        ((200, {}), "rejected"),
        (requests.Timeout(PRIVATE_TEXT), "unreachable"),
        (requests.ConnectionError(PRIVATE_TEXT), "unreachable"),
    ],
)
def test_a_failed_refresh(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    answer: object,
    category: str,
) -> None:
    network = Google(monkeypatch)
    network.token_answers = [answer]
    expired(settings)

    error = failure(GoogleProvider(settings.private_dir))

    assert error.category == category
    assert all(request.url == TOKEN_URL for request in network.sent)


def test_a_401_the_refresh_does_not_cure_needs_sign_in(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    network = Google(monkeypatch)
    network.token_answers = [granted()]
    network.api_answers = [(401, {})]
    path = write_token(settings.private_dir, token())

    assert failure(GoogleProvider(settings.private_dir)).category == "needs_sign_in"
    # The token the library refreshed on the way is kept.
    assert NEW_ACCESS in path.read_text(encoding="utf-8")


def configure(settings: Settings) -> None:
    path = client_file_path(settings.private_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    client = {
        "installed": {
            "client_id": "invented-id",
            "client_secret": CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": TOKEN_URL,
        }
    }
    path.write_text(json.dumps(client), encoding="utf-8")


def test_the_factory_builds_it_only_when_google_is_configured(
    settings: Settings,
) -> None:
    assert build_providers(settings, check_sources(settings)) == []
    configure(settings)
    (built,) = build_providers(settings, check_sources(settings))
    assert isinstance(built, GoogleProvider)


@pytest.mark.parametrize(
    "answer",
    [
        (400, {"error": "invalid_grant", "error_description": PRIVATE_TEXT}),
        (500, {"error": PRIVATE_TEXT}),
        (200, {"access_token": NEW_ACCESS, "scope": PRIVATE_TEXT}),
        requests.ConnectionError(f"{REFRESH} {CLIENT_SECRET}"),
    ],
)
def test_no_token_or_secret_reaches_a_log_error_or_status(
    settings: Settings,
    engine,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
    answer: object,
) -> None:
    caplog.set_level(logging.DEBUG)
    for name in google_provider._LIBRARY_LOGGERS:
        monkeypatch.setattr(logging.getLogger(name), "level", logging.NOTSET)
    network = Google(monkeypatch)
    network.token_answers = [answer]
    network.api_answers = [(403, {"error": {"message": PRIVATE_TEXT}})]
    configure(settings)
    expired(settings)
    migrate_to_head(settings)

    service = build_calendar_service(settings, engine)
    assert service.refresh()
    assert service.wait(10)
    with Session(engine) as session:
        status = service.status(session, zone=ZONE)
        rows = session.exec(select(CalendarSource)).all()

    assert rows[0].last_outcome in ("needs_sign_in", "unreachable", "rejected")
    output = capsys.readouterr()
    seen = f"{status!r}{rows!r}{caplog.text}{output.out}{output.err}"
    for marker in MARKERS:
        assert marker not in seen


def test_library_loggers_are_held_at_warning(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    names = ("google", "urllib3", "requests", "oauthlib", "requests_oauthlib")
    for name in names:
        monkeypatch.setattr(logging.getLogger(name), "level", logging.DEBUG)
    GoogleProvider(settings.private_dir)
    assert [logging.getLogger(n).level for n in names] == [logging.WARNING] * 5


def test_an_unconfigured_google_loads_no_google_module() -> None:
    code = (
        "import sys\n"
        "from miles.calendar.providers import build_providers\n"
        "from miles.calendar.sources import check_sources\n"
        "from miles.config import Settings\n"
        "settings = Settings()\n"
        "assert build_providers(settings, check_sources(settings)) == []\n"
        "loaded = [m for m in sys.modules if m.split('.')[0].startswith('google')]\n"
        "assert not loaded, loaded\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


_SCOPE = re.compile(r"https://(?:www\.googleapis\.com/auth/|mail\.google\.com)[\w./-]*")


def _other_scopes(folder: Path) -> list[str]:
    return [
        f"{path.name}: {scope}"
        for path in sorted(folder.rglob("*.py"))
        for scope in _SCOPE.findall(path.read_text(encoding="utf-8"))
        if scope != READONLY_SCOPE
    ]


def test_no_other_scope_appears_under_calendar() -> None:
    package = SRC / "miles" / "calendar"
    assert _SCOPE.findall((package / "sources.py").read_text(encoding="utf-8"))
    assert _other_scopes(package) == []


@pytest.mark.parametrize(
    "scope",
    [
        "https://www.googleapis.com/auth/calendar",
        "https://www.googleapis.com/auth/calendar.events",
        READONLY_SCOPE + ".more",
        "https://mail.google.com/",
    ],
)
def test_the_scope_guard_reports_another_scope(tmp_path: Path, scope: str) -> None:
    (tmp_path / "_tmp.py").write_text(f'SCOPE = "{scope}"\n', encoding="utf-8")
    assert _other_scopes(tmp_path) == [f"_tmp.py: {scope}"]


def test_a_lone_surrogate_is_removed_from_text() -> None:
    assert repair_title("a\ud83db\U0001f600") == "ab\U0001f600"
