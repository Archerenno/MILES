"""The only code that talks to Garmin and holds the key.

:class:`GarminSession` can send three requests to one fixed address: the token
``POST``, the list ``GET`` and the single-activity ``GET``. It writes nothing to
disk, reads no environment variable and logs nothing. The access token is held
in memory only.

No library error leaves this module: it can hold the key, a token or an answer
with locations in it. A failure is a :class:`~miles.garmin.model.GarminError`,
raised outside the ``except`` block.
"""

import base64
import json
import logging
import math
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime

import requests
from pydantic import SecretStr

from miles.db import base
from miles.garmin.model import Category, GarminError, Window

HOST = "https://personal.connectapi.garmin.com"
TOKEN_PATH = "/personalapitoken-service/personal-api/personal-api-key/token"
LIST_PATH = "/activitylist-service/activities/search/activities"
ACTIVITY_PATH = "/activity-service/activity/"

CONNECT_SECONDS = 10.0
READ_SECONDS = 30.0
PULL_SECONDS = 120.0
RENEW_SECONDS = 300.0
PAGE_SIZE = 50
PAGE_LIMIT = 10

_LIBRARY_LOGGERS = ("requests", "urllib3")
# One run of visible ASCII: anything else isn't a token.
_TOKEN = re.compile(r"[\x21-\x7e]+")


@dataclass(frozen=True)
class ListedRuns:
    """The activities listed for a window, as Garmin sent them.

    The items hold locations and names, so ``repr`` leaves them out. Copy only
    the fields of ``PulledRun`` from them and then drop them. ``complete`` is
    false when the page limit stopped the reading.
    """

    items: tuple[object, ...] = field(repr=False)
    complete: bool


class GarminSession:
    """The three requests MILES makes of Garmin, and the token they need.

    :meth:`list_runs` starts a pull. Its 120-second limit also covers the
    :meth:`activity` calls that follow it.
    """

    def __init__(
        self, key: SecretStr, *, monotonic: Callable[[], float] = time.monotonic
    ) -> None:
        for name in _LIBRARY_LOGGERS:
            logging.getLogger(name).setLevel(logging.WARNING)
        self._key = key
        self._monotonic = monotonic
        self._deadline: float | None = None
        self._token: SecretStr | None = None
        # The token's end in seconds since 1970; None if it couldn't be read.
        self._token_end: float | None = None
        self._http = requests.Session()
        # No proxy, .netrc or certificate variable applies.
        self._http.trust_env = False

    def list_runs(self, window: Window) -> ListedRuns:
        """Every page of running activities in ``window``, repeated ids once.

        Raises only :class:`GarminError`.
        """
        self._deadline = self._monotonic() + PULL_SECONDS
        if self._token_end is None:
            # A token with no readable end serves one pull only.
            self._token = None
        items: list[object] = []
        seen: set[int] = set()
        params = {
            "activityType": "running",
            "startDate": window.start.isoformat(),
            "endDate": window.end.isoformat(),
            "sortOrder": "asc",
            "limit": str(PAGE_SIZE),
        }
        for number in range(PAGE_LIMIT):
            response = self._read(LIST_PATH, {**params, "start": number * PAGE_SIZE})
            page = _json(response)
            if not isinstance(page, list):
                raise GarminError("rejected", "UnexpectedAnswer")
            for item in page:
                found = item.get("activityId") if isinstance(item, dict) else None
                if type(found) is int:
                    if found in seen:
                        continue
                    seen.add(found)
                items.append(item)
            if len(page) < PAGE_SIZE:
                return ListedRuns(tuple(items), complete=True)
        return ListedRuns(tuple(items), complete=False)

    def activity(self, activity_id: int) -> dict | None:
        """One activity as Garmin sent it, or ``None`` if it answers 404.

        The answer holds locations and names. Raises :class:`GarminError`, or
        ``ValueError`` for an id that isn't a whole number.
        """
        if type(activity_id) is not int or activity_id < 0:
            raise ValueError("an activity id is a whole number")
        response = self._read(f"{ACTIVITY_PATH}{activity_id}", missing_is_none=True)
        if response is None:
            return None
        body = _json(response)
        if not isinstance(body, dict):
            raise GarminError("rejected", "UnexpectedAnswer")
        return body

    def _read(
        self,
        path: str,
        params: Mapping[str, object] | None = None,
        *,
        missing_is_none: bool = False,
    ) -> requests.Response | None:
        """One ``GET``, with one new token if the first is answered 401."""
        for second in (False, True):
            token = self._current_token()
            response = self._send(
                "GET", path, f"Bearer {token.get_secret_value()}", params
            )
            if response.status_code == 200:
                return response
            if response.status_code == 404 and missing_is_none:
                return None
            if response.status_code != 401:
                raise _refused(response)
            self._token = None
            if second:
                raise _refused(response, "key_refused")

    def _current_token(self) -> SecretStr:
        if self._token is not None and (
            self._token_end is None
            or self._token_end - base.utc_now().timestamp() > RENEW_SECONDS
        ):
            return self._token
        self._token = None
        response = self._send(
            "POST", TOKEN_PATH, f"ApiKey {self._key.get_secret_value()}"
        )
        if response.status_code != 200:
            category = "key_refused" if response.status_code in (401, 403) else None
            raise _refused(response, category)
        text = _text(response).strip()
        if not _TOKEN.fullmatch(text):
            raise GarminError("rejected", "UnexpectedAnswer")
        self._token = SecretStr(text)
        self._token_end = _token_end(text)
        return self._token

    def _send(
        self,
        method: str,
        path: str,
        authorization: str,
        params: Mapping[str, object] | None = None,
    ) -> requests.Response:
        if self._deadline is not None and self._monotonic() >= self._deadline:
            raise GarminError("unreachable", "TimeLimit")
        failure: tuple[Category, str] | None = None
        try:
            return self._http.request(
                method,
                HOST + path,
                params=params,
                headers={"Authorization": authorization},
                timeout=(CONNECT_SECONDS, READ_SECONDS),
                allow_redirects=False,
            )
        except (
            requests.ConnectionError,
            requests.Timeout,
            requests.exceptions.ChunkedEncodingError,
        ) as error:
            failure = ("unreachable", type(error).__name__)
        except Exception as error:
            failure = ("rejected", type(error).__name__)
        raise GarminError(*failure)


def _refused(
    response: requests.Response, category: Category | None = None
) -> GarminError:
    """The error for an answer that isn't the one wanted."""
    status = response.status_code
    if category is None:
        busy = status in (408, 429) or status >= 500
        category = "unreachable" if busy else "rejected"
    return GarminError(category, "HTTPError", _retry_after(response))


def _retry_after(response: requests.Response) -> int | None:
    """``Retry-After`` in whole seconds, from a number or an HTTP date."""
    value = response.headers.get("Retry-After", "").strip()
    try:
        if value.isascii() and value.isdigit():
            return int(value)
        wait = parsedate_to_datetime(value) - base.utc_now()
        return max(0, math.ceil(wait.total_seconds()))
    except Exception:  # Missing or unreadable.
        return None


def _text(response: requests.Response) -> str:
    failure: str | None = None
    try:
        return response.text
    except Exception as error:  # The answer's charset can be unusable.
        failure = type(error).__name__
    raise GarminError("rejected", failure)


def _json(response: requests.Response) -> object:
    failure: str | None = None
    try:
        return response.json()
    except Exception as error:  # Its message can quote the answer.
        failure = type(error).__name__
    raise GarminError("rejected", failure)


def _token_end(token: str) -> float | None:
    """The token's ``exp``, without checking its signature, or ``None``.

    It is used only for timing, and the token came over TLS from the fixed host.
    """
    try:
        _, payload, _ = token.split(".")
        claims = json.loads(
            base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        )
        end = claims["exp"]
        if type(end) not in (int, float) or not math.isfinite(end):
            return None
        return float(end)
    except Exception:  # Any other shape has no readable end.
        return None
