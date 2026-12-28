"""A stand-in for iCloud, mounted under the real ``caldav`` client.

It answers at the HTTP transport with invented data, records every request and
fails on anything but ``PROPFIND`` and ``REPORT``.
"""

from dataclasses import dataclass, field
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

import niquests
from caldav import DAVClient
from niquests.adapters import BaseAdapter

PRINCIPAL = "/123/principal/"
HOME = "/123/calendars/"
SHARD = "https://p07-caldav.icloud.com"
_NAMESPACES = 'xmlns="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav"'


def multistatus(*responses: str) -> str:
    body = "".join(responses)
    return f'<?xml version="1.0"?><multistatus {_NAMESPACES}>{body}</multistatus>'


def response(href: str, prop: str, status: str = "200 OK") -> str:
    return (
        f"<response><href>{href}</href><propstat><prop>{prop}</prop>"
        f"<status>HTTP/1.1 {status}</status></propstat></response>"
    )


def event_text(uid: str, *lines: str) -> str:
    body = lines or ("DTSTART:20310310T090000Z", "DTEND:20310310T100000Z")
    return "\r\n".join(
        ["BEGIN:VCALENDAR", "VERSION:2.0", "BEGIN:VEVENT", f"UID:{uid}"]
        + [*body, "END:VEVENT", "END:VCALENDAR", ""]
    )


def event_response(calendar: str, uid: str, *lines: str) -> str:
    data = escape(event_text(uid, *lines))
    return response(
        f"{HOME}{calendar}/{uid}.ics", f"<C:calendar-data>{data}</C:calendar-data>"
    )


@dataclass
class Calendar:
    name: str
    events: tuple[str, ...] = ()
    """``<response>`` elements of the ``REPORT`` answer."""

    components: tuple[str, ...] = ("VEVENT",)
    report: tuple[int, str] | Exception | None = None
    """Answers the ``REPORT`` instead of ``events``."""


@dataclass
class Request:
    method: str
    url: str
    headers: dict
    body: str
    timeout: object


@dataclass
class FakeICloud(BaseAdapter):
    calendars: dict[str, Calendar] = field(default_factory=dict)
    home: str = f"{SHARD}{HOME}"
    answers: dict[tuple[str, str], tuple | Exception] = field(default_factory=dict)
    """``(method, path)`` to ``(status, body[, headers])`` or an error."""

    requests: list[Request] = field(default_factory=list)

    def __post_init__(self) -> None:
        super().__init__()

    def client(self, **kwargs) -> DAVClient:
        """A real client that talks to this stand-in."""
        client = DAVClient(**kwargs)
        client.session.mount("https://", self)
        client.session.mount("http://", self)
        return client

    def close(self) -> None:
        pass

    def send(self, request, **kwargs) -> niquests.Response:
        body = request.body
        if isinstance(body, bytes):
            body = body.decode()
        self.requests.append(
            Request(
                request.method,
                request.url,
                dict(request.headers),
                body or "",
                kwargs.get("timeout"),
            )
        )
        if request.method not in ("PROPFIND", "REPORT"):
            raise AssertionError(f"not a read: {request.method}")
        answer = self.answers.get((request.method, urlsplit(request.url).path))
        if answer is None:
            answer = self._answer(request.method, urlsplit(request.url).path)
        if isinstance(answer, Exception):
            raise answer
        status, text, *headers = answer
        result = niquests.Response()
        result.status_code = status
        result.headers.update({"Content-Type": "text/xml"})
        for extra in headers:
            result.headers.update(extra)
        result._content = text.encode()
        result._content_consumed = True
        result.raw = object()  # Read for cookies, of which there are none.
        result.url = request.url
        result.request = request
        result.reason = "Invented"
        return result

    def _answer(self, method: str, path: str) -> tuple[int, str]:
        if method == "PROPFIND" and path in ("", "/"):
            prop = (
                "<current-user-principal>"
                f"<href>{PRINCIPAL}</href></current-user-principal>"
            )
            return 207, multistatus(response("/", prop))
        if method == "PROPFIND" and path == PRINCIPAL:
            prop = (
                f"<C:calendar-home-set><href>{self.home}</href></C:calendar-home-set>"
            )
            return 207, multistatus(response(PRINCIPAL, prop))
        if method == "PROPFIND" and path == HOME:
            found = [response(HOME, "<resourcetype><collection/></resourcetype>")]
            for key, calendar in self.calendars.items():
                found.append(
                    response(
                        f"{HOME}{key}/",
                        "<resourcetype><collection/><C:calendar/></resourcetype>"
                        f"<displayname>{escape(calendar.name)}</displayname>",
                    )
                )
            return 207, multistatus(*found)
        key = path.removeprefix(HOME).strip("/")
        calendar = self.calendars[key]
        if method == "PROPFIND":
            comps = "".join(f'<C:comp name="{c}"/>' for c in calendar.components)
            prop = (
                "<C:supported-calendar-component-set>"
                f"{comps}</C:supported-calendar-component-set>"
            )
            return 207, multistatus(response(path, prop))
        if calendar.report is not None:
            return calendar.report
        # As iCloud does, the calendar itself is listed with its events.
        itself = response(path, "<getetag>1</getetag>")
        return 207, multistatus(itself, *calendar.events)
