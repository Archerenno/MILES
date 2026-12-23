"""The Google Calendar provider and sign-in: the only importer of ``google*``.

It reads and never writes: the one scope is read-only, and
:class:`ReadOnlySession` offers ``GET`` to the Calendar API and nothing else.

No library error leaves this module or is logged: it can hold addresses,
headers or a token. A failure is a category and a class name.
"""

import json
import logging
from collections.abc import Callable, Mapping
from datetime import datetime, time, tzinfo
from functools import partial
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import requests
from google.auth import exceptions
from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib import flow as oauth_flow

from miles.calendar.google.mapping import (
    CalendarEntry,
    UnreadableItem,
    map_calendar,
    map_event,
)
from miles.calendar.localtime import to_instant
from miles.calendar.model import (
    Category,
    ProviderError,
    PulledCalendar,
    PulledEvent,
    Source,
    Window,
)
from miles.calendar.sources import (
    READONLY_SCOPE,
    TOKEN_LOCK,
    client_file_path,
    is_desktop_client,
    is_safe_path,
    token_file_path,
)
from miles.privatefiles import write_bytes_atomic

API_ROOT = "https://www.googleapis.com/calendar/v3"
TIMEOUT_SECONDS = 30.0
SIGN_IN_SECONDS = 300
"""How long the owner has to finish the consent."""

_CALENDAR_FIELDS = "kind,nextPageToken,items(id,summary,summaryOverride)"
# Only what the mapping reads.
_EVENT_FIELDS = (
    "kind,nextPageToken,items(id,status,eventType,summary,location,description,"
    "start,end,transparency,recurringEventId,iCalUID,"
    "attendees(self,responseStatus))"
)
_RATE_LIMITS = ("rateLimitExceeded", "userRateLimitExceeded")
# The sign-in library logs the callback's address, which holds the consent code.
_LIBRARY_LOGGERS = (
    "google",
    "google_auth_oauthlib",
    "urllib3",
    "requests",
    "oauthlib",
    "requests_oauthlib",
)

_LOG = logging.getLogger(__name__)


class HttpSession(Protocol):
    """What is used of the library's authorised session."""

    def request(self, method: str, url: str, **kwargs: object) -> object: ...

    def close(self) -> None: ...


SessionFactory = Callable[[Credentials, Callable], HttpSession]


def authorised_session(credentials: Credentials, auth_request: Callable) -> HttpSession:
    """The library's session, which refreshes through ``auth_request``."""
    return AuthorizedSession(credentials, auth_request=auth_request)


class ReadOnlySession:
    """``GET`` to a path of the Calendar API: no other method or host."""

    def __init__(self, session: HttpSession) -> None:
        self._session = session

    def get(self, path: str, params: Mapping[str, str]) -> object:
        if not path.startswith("/"):
            raise ValueError("a path starts with a slash")
        return self._session.request(
            "GET",
            API_ROOT + path,
            params=dict(params),
            timeout=TIMEOUT_SECONDS,
            allow_redirects=False,
        )


class _TokenRequest:
    """The library's request for a refresh, noting the status of the answer."""

    def __init__(self, session: requests.Session) -> None:
        self._request = Request(session)
        self.status: int | None = None

    def __call__(
        self,
        url: str,
        method: str = "GET",
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        timeout: float | None = None,
        **kwargs: object,
    ) -> object:
        self.status = None
        response = self._request(
            url,
            method=method,
            body=body,
            headers=headers,
            timeout=min(timeout or TIMEOUT_SECONDS, TIMEOUT_SECONDS),
            **kwargs,
        )
        self.status = response.status
        return response


def _quieten_libraries() -> None:
    for name in _LIBRARY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


class SignInRefused(Exception):
    """A consent or a client file that MILES won't use. It holds nothing."""


def run_sign_in_flow(private_dir: Path) -> bytes:
    """Ask the owner's consent in the default browser and return the token file.

    Waits on a temporary loopback listener of the library's for at most
    :data:`SIGN_IN_SECONDS`, and prints nothing.
    """
    _quieten_libraries()
    path = client_file_path(private_dir)
    if not is_safe_path(private_dir, path):
        raise SignInRefused
    # Checked again: the file may have changed since MILES started.
    client = json.loads(path.read_bytes())
    if not is_desktop_client(client):
        raise SignInRefused
    flow = oauth_flow.InstalledAppFlow.from_client_config(
        client, scopes=[READONLY_SCOPE]
    )
    # The library puts no limit on trading the code for the token, nor on a
    # connection to its listener that never sends anything.
    flow.fetch_token = partial(flow.fetch_token, timeout=TIMEOUT_SECONDS)
    oauth_flow._WSGIRequestHandler.timeout = TIMEOUT_SECONDS
    credentials = flow.run_local_server(
        host="127.0.0.1",
        port=0,
        open_browser=True,
        authorization_prompt_message=None,
        timeout_seconds=SIGN_IN_SECONDS,
        access_type="offline",
        prompt="consent",
    )
    granted = credentials.granted_scopes
    if isinstance(granted, str):
        granted = granted.split()
    if granted is not None and list(granted) != [READONLY_SCOPE]:
        raise SignInRefused
    if not credentials.refresh_token:
        raise SignInRefused
    return credentials.to_json().encode()


class _Failed(Exception):
    """One call or answer that failed."""

    def __init__(self, category: Category, error_class: str) -> None:
        super().__init__(category, error_class)
        self.category: Category = category
        self.error_class = error_class


class GoogleProvider:
    """Reads every calendar of the account whose token is in the private folder."""

    source: Source = "google"

    def __init__(
        self,
        private_dir: Path,
        *,
        session_factory: SessionFactory = authorised_session,
        zone: tzinfo | None = None,
    ) -> None:
        """``zone`` is the owner's zone (``None`` means the computer's)."""
        _quieten_libraries()
        self._private_dir = private_dir
        self._session_factory = session_factory
        self._zone = zone

    def pull(self, window: Window) -> list[PulledCalendar]:
        failure: _Failed | None = None
        try:
            return self._pull(window)
        except _Failed as error:
            failure = error
        except Exception as error:
            failure = _Failed("rejected", type(error).__name__)
        # Raised outside the handler, so no library error is kept.
        raise ProviderError(failure.category, failure.error_class)

    def _pull(self, window: Window) -> list[PulledCalendar]:
        credentials, loaded = self._load_token()
        before = (credentials.token, credentials.refresh_token)
        with requests.Session() as token_session:
            auth_request = _TokenRequest(token_session)
            session = self._session_factory(credentials, auth_request)
            try:
                return self._read(ReadOnlySession(session), auth_request, window)
            finally:
                session.close()
                if (credentials.token, credentials.refresh_token) != before:
                    self._save_token(credentials, loaded)

    def _token_path(self) -> Path | None:
        """The token file, or ``None`` if it may not be opened."""
        path = token_file_path(self._private_dir)
        return path if is_safe_path(self._private_dir, path) else None

    def _load_token(self) -> tuple[Credentials, bytes]:
        """The credentials, and the bytes of the file they came from."""
        path = self._token_path()
        if path is None:
            raise _Failed("needs_sign_in", "UnsafePrivateDir")
        try:
            with TOKEN_LOCK:
                data = path.read_bytes()
            token = json.loads(data)
            if token["scopes"] != [READONLY_SCOPE]:
                raise _Failed("needs_sign_in", "WrongScopes")
            credentials = Credentials.from_authorized_user_info(
                token, scopes=[READONLY_SCOPE]
            )
            return credentials, data
        except _Failed:
            raise
        except Exception as error:  # Anything unreadable is no token.
            raise _Failed("needs_sign_in", type(error).__name__) from None

    def _save_token(self, credentials: Credentials, loaded: bytes) -> None:
        """Keep a refreshed token. A failure costs only another refresh.

        Nothing is written unless the file still holds ``loaded``: a sign-in
        since then has a newer token.
        """
        try:
            with TOKEN_LOCK:
                path = self._token_path()
                if path is not None and path.read_bytes() == loaded:
                    write_bytes_atomic(path, credentials.to_json().encode())
        except Exception as error:
            _LOG.warning("saving the google token failed: %s", type(error).__name__)

    def _read(
        self, session: ReadOnlySession, auth_request: _TokenRequest, window: Window
    ) -> list[PulledCalendar]:
        entries = self._pages(
            session,
            auth_request,
            "/users/me/calendarList",
            {"fields": _CALENDAR_FIELDS},
            "calendar#calendarList",
            map_calendar,
        )
        return [self._calendar(session, auth_request, e, window) for e in entries]

    def _calendar(
        self,
        session: ReadOnlySession,
        auth_request: _TokenRequest,
        entry: CalendarEntry,
        window: Window,
    ) -> PulledCalendar:
        params = {
            "singleEvents": "true",
            "showDeleted": "false",
            "maxAttendees": "1",
            "timeMin": self._midnight(window.start),
            "timeMax": self._midnight(window.end),
            "fields": _EVENT_FIELDS,
        }
        try:
            events: list[PulledEvent | None] = self._pages(
                session,
                auth_request,
                f"/calendars/{quote(entry.external_id, safe='')}/events",
                params,
                "calendar#events",
                lambda item: map_event(item, zone=self._zone),
            )
        except _Failed as error:
            if error.category == "needs_sign_in":
                raise
            # No id or name: both are the owner's private text.
            _LOG.warning(
                "a google calendar failed: %s (%s)", error.category, error.error_class
            )
            return PulledCalendar(
                external_id=entry.external_id, name=entry.name, complete=False
            )
        return PulledCalendar(
            external_id=entry.external_id,
            name=entry.name,
            complete=True,
            events=tuple(event for event in events if event is not None),
        )

    def _midnight(self, day) -> str:
        return to_instant(datetime.combine(day, time()), zone=self._zone).isoformat()

    def _pages(
        self,
        session: ReadOnlySession,
        auth_request: _TokenRequest,
        path: str,
        params: Mapping[str, str],
        kind: str,
        convert: Callable[[object], object],
    ) -> list:
        """Every item of every page, converted. Raises only :class:`_Failed`."""
        results: list = []
        seen: set[str] = set()
        page: dict[str, str] = {}
        while True:
            body = _get(session, auth_request, path, {**params, **page})
            items = body.get("items", [])
            if body.get("kind") != kind or not isinstance(items, list):
                raise _Failed("rejected", "UnexpectedAnswer")
            try:
                results.extend(convert(item) for item in items)
            except UnreadableItem as error:
                raise _Failed("rejected", type(error).__name__) from None
            # A short or empty page isn't the end: only a missing token is.
            if "nextPageToken" not in body:
                return results
            token = body["nextPageToken"]
            if not isinstance(token, str) or token in seen:
                raise _Failed("rejected", "UnexpectedAnswer")
            seen.add(token)
            page = {"pageToken": token}


def _get(
    session: ReadOnlySession,
    auth_request: _TokenRequest,
    path: str,
    params: Mapping[str, str],
) -> dict:
    """One ``GET``'s JSON object. Raises only :class:`_Failed`."""
    try:
        response = session.get(path, params)
        status = response.status_code
        if status == 200:
            body = response.json()
            if isinstance(body, dict):
                return body
            raise _Failed("rejected", "UnexpectedAnswer")
        if status == 401:
            category: Category = "needs_sign_in"
        elif status in (408, 429) or status >= 500 or _is_rate_limit(response):
            category = "unreachable"
        else:
            category = "rejected"
        raise _Failed(category, "HTTPError")
    except _Failed:
        raise
    except exceptions.RefreshError as error:
        raise _Failed(
            _refresh_category(error, auth_request.status), type(error).__name__
        ) from None
    except (
        requests.ConnectionError,
        requests.Timeout,
        requests.exceptions.ChunkedEncodingError,
        exceptions.TransportError,
        exceptions.TimeoutError,
    ) as error:
        raise _Failed("unreachable", type(error).__name__) from None
    except Exception as error:
        raise _Failed("rejected", type(error).__name__) from None


def _refresh_category(error: exceptions.RefreshError, status: int | None) -> Category:
    """``status`` is the token address's answer, ``None`` if nothing was asked."""
    if error.retryable:
        return "unreachable"
    if status is None:
        return "needs_sign_in"
    if status in (408, 429) or status >= 500:
        return "unreachable"
    return "needs_sign_in" if status >= 400 else "rejected"


def _is_rate_limit(response: object) -> bool:
    """Google says "rate limit" with a 403 as well as with a 429."""
    if response.status_code != 403:
        return False
    try:
        errors = response.json()["error"]["errors"]
        return any(error["reason"] in _RATE_LIMITS for error in errors)
    except Exception:  # A body of another shape is an ordinary refusal.
        return False
