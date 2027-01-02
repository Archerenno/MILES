"""The Garmin session, over a replaced transport adapter. Every answer is invented.

The real ``requests`` session runs: only ``HTTPAdapter.send`` is replaced.
"""

import base64
import json
import logging
import traceback
from datetime import UTC, date, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from pydantic import SecretStr

from miles.db import base
from miles.garmin.model import GarminError, Window
from miles.garmin.provider import HOST, GarminSession

NOW = datetime(2031, 6, 3, 12, 0, tzinfo=UTC)
WINDOW = Window(date(2031, 3, 5), date(2031, 6, 4))
KEY = "MARKER-KEY"
NAME = "MARKER-NAME"
LATITUDE = -12.345678
LOCATION = "MARKER-PLACE"
MARKERS = (KEY, "MARKER-TOKEN", NAME, LOCATION, str(LATITUDE))
TOKEN_URL = f"{HOST}/personalapitoken-service/personal-api/personal-api-key/token"
LIST_URL = f"{HOST}/activitylist-service/activities/search/activities"
ACTIVITY_URL = f"{HOST}/activity-service/activity/"


def jwt(claims: object, mark: str = "MARKER-TOKEN") -> str:
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode()
    return f"head.{payload.rstrip('=')}.{mark}"


def lasting(seconds: float, mark: str = "MARKER-TOKEN") -> str:
    return jwt({"exp": NOW.timestamp() + seconds}, mark)


def run(activity_id: object) -> dict:
    return {
        "activityId": activity_id,
        "activityName": NAME,
        "locationName": LOCATION,
        "startLatitude": LATITUDE,
    }


def page(first: int, count: int) -> list[dict]:
    return [run(n) for n in range(first, first + count)]


class Garmin:
    """Queued answers for the token address and for the reads.

    An answer is a body, a ``(status, body)`` or ``(status, body, headers)``
    tuple, or an error to raise. Text and bytes are sent as they are; anything
    else as JSON. The last answer of a queue repeats.
    """

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tokens: list = [lasting(86400)]
        self.reads: list = [[]]
        self.sent: list[requests.PreparedRequest] = []
        self.options: list[dict] = []
        self.clock = 1000.0
        self.takes = 0.0
        monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", self._send)
        monkeypatch.setattr(base, "utc_now", lambda: NOW)

    def session(self) -> GarminSession:
        return GarminSession(SecretStr(KEY), monotonic=lambda: self.clock)

    def _send(self, request, **kwargs):
        self.sent.append(request)
        self.options.append(kwargs)
        self.clock += self.takes
        url = request.url.split("?")[0]
        if url == TOKEN_URL:
            assert request.method == "POST"
            queue = self.tokens
        else:
            assert request.method == "GET"
            assert url == LIST_URL or url.startswith(ACTIVITY_URL)
            queue = self.reads
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(answer, BaseException):
            raise answer
        status, body, headers = 200, answer, {}
        if isinstance(answer, tuple):
            status, body, *rest = answer
            headers = rest[0] if rest else {}
        response = requests.Response()
        response.status_code = status
        if isinstance(body, str):
            body = body.encode()
        elif not isinstance(body, bytes):
            body = json.dumps(body).encode()
        response._content = body
        response._content_consumed = True
        response.headers.update(headers)
        # As the real adapter does: a declared charset decides the decoding.
        declared = requests.utils.get_encoding_from_headers(response.headers)
        response.encoding = declared or "utf-8"
        response.url = request.url
        response.request = request
        return response

    def methods(self) -> list[str]:
        return [request.method for request in self.sent]


@pytest.fixture
def garmin(monkeypatch: pytest.MonkeyPatch) -> Garmin:
    return Garmin(monkeypatch)


def failure(call) -> GarminError:
    with pytest.raises(GarminError) as raised:
        call()
    error = raised.value
    shown = "".join(traceback.format_exception(error))
    for text in (str(error), repr(error), repr(error.args), shown):
        for marker in MARKERS:
            assert marker not in text
    # GarminError's own properties always read None, so ask the base class: these
    # are only empty if it was raised outside the except block.
    assert BaseException.__cause__.__get__(error) is None
    assert BaseException.__context__.__get__(error) is None
    return error


def list_failure(session: GarminSession) -> GarminError:
    return failure(lambda: session.list_runs(WINDOW))


def test_a_pull_asks_for_a_token_then_the_runs(garmin: Garmin) -> None:
    garmin.reads = [[run(1)]]

    listed = garmin.session().list_runs(WINDOW)

    assert listed.items == (run(1),)
    assert listed.complete
    token, listing = garmin.sent
    assert (token.method, token.url, token.body) == ("POST", TOKEN_URL, None)
    assert token.headers["Authorization"] == f"ApiKey {KEY}"
    assert listing.url.split("?")[0] == LIST_URL
    assert listing.headers["Authorization"] == f"Bearer {lasting(86400)}"
    assert parse_qs(urlsplit(listing.url).query) == {
        "activityType": ["running"],
        "startDate": ["2031-03-05"],
        "endDate": ["2031-06-04"],
        "sortOrder": ["asc"],
        "limit": ["50"],
        "start": ["0"],
    }
    for options in garmin.options:
        assert options["timeout"] == (10, 30)
        assert options["verify"] is True


def test_one_activity(garmin: Garmin) -> None:
    garmin.reads = [run(9_000_000_000)]
    session = garmin.session()

    assert session.activity(9_000_000_000) == run(9_000_000_000)
    assert garmin.sent[-1].url == f"{ACTIVITY_URL}9000000000"


def test_a_404_for_one_activity_is_none(garmin: Garmin) -> None:
    garmin.reads = [(404, {})]
    assert garmin.session().activity(5) is None


@pytest.mark.parametrize("bad", ["5", "5/../x", 5.0, True, -1, None])
def test_only_a_whole_number_id_is_sent(garmin: Garmin, bad: object) -> None:
    with pytest.raises(ValueError):
        garmin.session().activity(bad)
    assert garmin.sent == []


def test_the_session_offers_the_two_reads_and_nothing_else() -> None:
    public = [name for name in vars(GarminSession) if not name.startswith("_")]
    assert public == ["list_runs", "activity"]


def test_the_key_and_private_values_stay_out_of_sight(
    garmin: Garmin, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    garmin.reads = [[run(1)], run(1)]
    session = garmin.session()

    listed = session.list_runs(WINDOW)
    session.activity(1)

    for marker in MARKERS:
        assert marker not in repr(session) + repr(listed) + repr(vars(session))
        assert marker not in caplog.text
        assert all(marker not in request.url for request in garmin.sent)
    assert [KEY in str(request.headers) for request in garmin.sent] == [
        True,
        False,
        False,
    ]
    assert all(request.body is None for request in garmin.sent)


def test_the_library_loggers_are_held_at_warning() -> None:
    names = ("requests", "urllib3")
    before = {name: logging.getLogger(name).level for name in names}
    try:
        for name in names:
            logging.getLogger(name).setLevel(logging.DEBUG)
        GarminSession(SecretStr(KEY))
        assert [logging.getLogger(n).level for n in names] == [logging.WARNING] * 2
    finally:
        for name, level in before.items():
            logging.getLogger(name).setLevel(level)


def test_proxy_netrc_and_garmin_variables_have_no_effect(
    garmin: Garmin, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    netrc = tmp_path / "netrc"
    netrc.write_text(
        "machine personal.connectapi.garmin.com login invented password invented\n"
    )
    monkeypatch.setenv("NETRC", str(netrc))
    for name in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(tmp_path / "bundle"))
    monkeypatch.setenv("GARMIN_PERSONAL_API_KEY", "invented-other")
    monkeypatch.setenv("GARMIN_PERSONAL_API_BASE_URL", "http://127.0.0.1:9")

    garmin.session().list_runs(WINDOW)

    token, listing = garmin.sent
    assert token.url == TOKEN_URL
    assert token.headers["Authorization"] == f"ApiKey {KEY}"
    assert listing.headers["Authorization"].startswith("Bearer head.")
    for options in garmin.options:
        assert not options["proxies"]
        assert options["verify"] is True


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("where", ["tokens", "reads"])
def test_a_redirect_is_rejected_and_not_followed(
    garmin: Garmin, status: int, where: str
) -> None:
    moved = (status, "", {"Location": "https://elsewhere.invalid/x"})
    setattr(garmin, where, [moved])

    assert list_failure(garmin.session()).category == "rejected"
    assert len(garmin.sent) == (1 if where == "tokens" else 2)
    assert all(request.url.startswith(HOST) for request in garmin.sent)


NETWORK_ERRORS = [
    (requests.ConnectionError(KEY), "unreachable"),
    (requests.ConnectTimeout(KEY), "unreachable"),
    (requests.ReadTimeout(KEY), "unreachable"),
    (requests.exceptions.SSLError(KEY), "unreachable"),
    (requests.exceptions.ChunkedEncodingError(KEY), "unreachable"),
    (requests.exceptions.InvalidHeader(KEY), "rejected"),
    (RuntimeError(KEY), "rejected"),
]


@pytest.mark.parametrize(
    ("answer", "category"),
    NETWORK_ERRORS
    + [
        ((401, NAME), "key_refused"),
        ((403, NAME), "key_refused"),
        ((400, NAME), "rejected"),
        ((404, NAME), "rejected"),
        ((201, lasting(86400)), "rejected"),
        ((408, NAME), "unreachable"),
        ((429, NAME), "unreachable"),
        ((500, NAME), "unreachable"),
        ((503, NAME), "unreachable"),
        ("", "rejected"),
        (f"<html>{NAME}</html> <p>", "rejected"),
        ("two\nlines", "rejected"),
    ],
)
def test_a_failed_token_request(garmin: Garmin, answer: object, category: str) -> None:
    garmin.tokens = [answer]

    assert list_failure(garmin.session()).category == category
    assert garmin.methods() == ["POST"]


@pytest.mark.parametrize("charset", ["idna", "undefined", "\x00"])
def test_a_token_answer_that_cannot_be_decoded(garmin: Garmin, charset: str) -> None:
    headers = {"Content-Type": f"text/plain; charset={charset}"}
    garmin.tokens = [(200, b"\xff" + KEY.encode(), headers)]

    assert list_failure(garmin.session()).category == "rejected"
    assert garmin.methods() == ["POST"]


@pytest.mark.parametrize(
    ("answer", "category"),
    NETWORK_ERRORS
    + [
        ((400, NAME), "rejected"),
        ((403, NAME), "rejected"),
        ((204, ""), "rejected"),
        ((408, NAME), "unreachable"),
        ((429, NAME), "unreachable"),
        ((500, NAME), "unreachable"),
        ((599, NAME), "unreachable"),
        (f"<html>{NAME}", "rejected"),
        ({"activityName": NAME}, "rejected"),
    ],
)
@pytest.mark.parametrize("read", ["list", "activity"])
def test_a_failed_read(
    garmin: Garmin, answer: object, category: str, read: str
) -> None:
    if read == "activity" and isinstance(answer, dict):
        answer = [run(1)]  # For one activity, a list is the wrong shape.
    garmin.reads = [answer]
    session = garmin.session()

    if read == "list":
        assert list_failure(session).category == category
    else:
        assert failure(lambda: session.activity(1)).category == category
    assert garmin.methods() == ["POST", "GET"]


def test_a_404_on_the_list_is_rejected(garmin: Garmin) -> None:
    garmin.reads = [(404, NAME)]
    assert list_failure(garmin.session()).category == "rejected"


def test_the_error_names_the_class_of_the_original(garmin: Garmin) -> None:
    garmin.reads = [requests.ReadTimeout(KEY)]
    assert list_failure(garmin.session()).error_class == "ReadTimeout"


@pytest.mark.parametrize(
    ("header", "seconds"),
    [
        ("120", 120),
        (" 7 ", 7),
        (format_datetime(NOW + timedelta(seconds=90), usegmt=True), 90),
        (format_datetime(NOW - timedelta(seconds=90), usegmt=True), 0),
        ("soon", None),
        ("-5", None),
        ("1.5", None),
        ("9" * 5000, None),
        (None, None),
    ],
)
@pytest.mark.parametrize("where", ["tokens", "reads"])
def test_retry_after_is_kept(
    garmin: Garmin, header: str | None, seconds: int | None, where: str
) -> None:
    headers = {} if header is None else {"Retry-After": header}
    setattr(garmin, where, [(429, "", headers)])

    assert list_failure(garmin.session()).retry_after == seconds


def test_the_token_is_reused_until_near_its_end(
    garmin: Garmin, monkeypatch: pytest.MonkeyPatch
) -> None:
    garmin.tokens = [lasting(1000, "first"), lasting(86400, "second")]
    session = garmin.session()

    session.list_runs(WINDOW)
    monkeypatch.setattr(base, "utc_now", lambda: NOW + timedelta(seconds=699))
    session.list_runs(WINDOW)
    assert garmin.methods() == ["POST", "GET", "GET"]

    monkeypatch.setattr(base, "utc_now", lambda: NOW + timedelta(seconds=700))
    session.list_runs(WINDOW)
    assert garmin.methods()[3:] == ["POST", "GET"]
    assert garmin.sent[-1].headers["Authorization"].endswith(".second")


@pytest.mark.parametrize(
    "token",
    [
        "opaque-MARKER-TOKEN",
        "a.!!!.MARKER-TOKEN",
        jwt({}),
        jwt([1]),
        jwt({"exp": "2000000000"}),
        jwt({"exp": True}),
        jwt({"exp": float("nan")}),
        jwt({"exp": float("inf")}),
        jwt({"exp": 10**400}),
    ],
)
def test_a_token_with_no_readable_end_serves_one_pull(
    garmin: Garmin, token: str
) -> None:
    garmin.tokens = [token]
    garmin.reads = [page(0, 50), page(50, 1), run(1), []]
    session = garmin.session()

    session.list_runs(WINDOW)
    session.activity(1)
    assert garmin.methods() == ["POST", "GET", "GET", "GET"]

    session.list_runs(WINDOW)
    assert garmin.methods()[4:] == ["POST", "GET"]


def test_a_401_on_a_read_gets_one_new_token(garmin: Garmin) -> None:
    garmin.tokens = [lasting(86400, "first"), lasting(86400, "second")]
    garmin.reads = [(401, ""), [run(1)]]

    assert garmin.session().list_runs(WINDOW).items == (run(1),)
    assert garmin.methods() == ["POST", "GET", "POST", "GET"]
    assert garmin.sent[-1].headers["Authorization"].endswith(".second")


@pytest.mark.parametrize("read", ["list", "activity"])
def test_a_second_401_means_the_key_is_refused(garmin: Garmin, read: str) -> None:
    garmin.reads = [(401, NAME)]
    session = garmin.session()
    call = {
        "list": lambda: session.list_runs(WINDOW),
        "activity": lambda: session.activity(1),
    }[read]

    assert failure(call).category == "key_refused"
    assert garmin.methods() == ["POST", "GET", "POST", "GET"]

    # The refused token isn't kept.
    failure(call)
    assert garmin.methods()[4] == "POST"


def test_a_refused_new_token_after_a_401(garmin: Garmin) -> None:
    garmin.tokens = [lasting(86400), (403, "")]
    garmin.reads = [(401, "")]

    assert list_failure(garmin.session()).category == "key_refused"
    assert garmin.methods() == ["POST", "GET", "POST"]


def test_a_short_page_ends_the_list(garmin: Garmin) -> None:
    garmin.reads = [page(0, 50), page(50, 49)]

    listed = garmin.session().list_runs(WINDOW)

    assert listed.complete
    assert [item["activityId"] for item in listed.items] == list(range(99))
    starts = [parse_qs(urlsplit(r.url).query)["start"] for r in garmin.sent[1:]]
    assert starts == [["0"], ["50"]]


def test_an_empty_page_after_a_full_one_ends_the_list(garmin: Garmin) -> None:
    garmin.reads = [page(0, 50), []]
    listed = garmin.session().list_runs(WINDOW)
    assert (len(listed.items), listed.complete) == (50, True)


@pytest.mark.parametrize(("last", "complete"), [(49, True), (50, False)])
def test_at_most_ten_pages_are_read(garmin: Garmin, last: int, complete: bool) -> None:
    pages = [page(n * 50, 50) for n in range(9)] + [page(450, last)]
    garmin.reads = pages + [page(900, 1)]

    listed = garmin.session().list_runs(WINDOW)

    assert listed.complete is complete
    assert len(listed.items) == 450 + last
    assert garmin.methods() == ["POST"] + ["GET"] * 10


def test_a_repeated_id_is_kept_once(garmin: Garmin) -> None:
    unreadable = [{"activityName": "x"}, "text", {"activityId": [1]}]
    garmin.reads = [page(0, 50), [run(49), run(50), run(50), *unreadable]]

    listed = garmin.session().list_runs(WINDOW)

    assert list(listed.items) == page(0, 51) + unreadable


def test_the_time_limit_is_checked_before_each_request(garmin: Garmin) -> None:
    garmin.reads = [page(n * 50, 50) for n in range(10)]
    garmin.takes = 40.0
    session = garmin.session()

    error = list_failure(session)

    assert (error.category, error.error_class) == ("unreachable", "TimeLimit")
    # Sent at 0, 40 and 80 seconds; at 120 nothing more is.
    assert garmin.methods() == ["POST", "GET", "GET"]


def test_a_request_just_inside_the_time_limit_is_sent(garmin: Garmin) -> None:
    garmin.takes = 119.9
    assert garmin.session().list_runs(WINDOW).complete
    assert garmin.methods() == ["POST", "GET"]


def test_the_time_limit_covers_the_look_ups_of_the_pull(garmin: Garmin) -> None:
    garmin.reads = [[], run(1), []]
    session = garmin.session()
    session.list_runs(WINDOW)
    garmin.clock += 120

    assert failure(lambda: session.activity(1)).error_class == "TimeLimit"
    assert garmin.methods() == ["POST", "GET"]

    # The next pull has its own 120 seconds.
    garmin.reads = [[]]
    assert session.list_runs(WINDOW).complete
