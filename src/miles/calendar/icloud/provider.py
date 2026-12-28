"""The iCloud Calendar provider: the read-only gateway plus the parser.

A failure is logged with the calendar's place in the account's list and its
name, the stage, the category, the error's class name and the HTTP status.
Nothing here logs an address, the Apple ID, the password or event text.
"""

import logging
import re
from collections.abc import Callable
from datetime import tzinfo

from pydantic import SecretStr

from miles.calendar.icloud.gateway import (
    GatewayError,
    ICloudGateway,
    RemoteCalendar,
    make_library_logs_safe,
)
from miles.calendar.icloud.parse import UnreadableCalendarText, parse_events
from miles.calendar.model import (
    ProviderError,
    PulledCalendar,
    Source,
    Window,
)
from miles.calendar.text import repair_title

_LOG = logging.getLogger(__name__)
_NAME_LIMIT = 60
# An address, a path or an encoded one.
_ADDRESS_CHARACTERS = frozenset("@/\\:%")
# A phone number can be an Apple ID.
_PHONE_NUMBER = re.compile(r"\d(?:[ ().+-]*\d){6,}")


class ICloudProvider:
    """Reads every event calendar of one Apple ID."""

    source: Source = "icloud"

    def __init__(
        self,
        username: SecretStr,
        password: SecretStr,
        *,
        client_factory: Callable | None = None,
        zone: tzinfo | None = None,
    ) -> None:
        """``zone`` is the owner's zone (``None`` means the computer's)."""
        make_library_logs_safe()
        self._username = username
        self._password = password
        self._client_factory = client_factory
        self._zone = zone

    def pull(self, window: Window) -> list[PulledCalendar]:
        try:
            return self._pull(window)
        except GatewayError as error:
            failure = (error.category, error.error_class)
            where = (error.calendar, error.stage, error.status)
        except Exception as error:
            failure = ("rejected", type(error).__name__)
            where = ("", "unknown", None)
        _log_failure("the icloud pull failed", *where, *failure)
        # Raised outside the handler, so no library error is kept.
        raise ProviderError(*failure)

    def _pull(self, window: Window) -> list[PulledCalendar]:
        options = {}
        if self._client_factory is not None:
            options["client_factory"] = self._client_factory
        gateway = ICloudGateway(
            self._username.get_secret_value(),
            self._password.get_secret_value(),
            **options,
        )
        try:
            pulled = [
                self._calendar(gateway, number, calendar, window)
                for number, calendar in enumerate(gateway.calendars(), start=1)
            ]
        finally:
            gateway.close()
        return [calendar for calendar in pulled if calendar is not None]

    def _calendar(
        self,
        gateway: ICloudGateway,
        number: int,
        calendar: RemoteCalendar,
        window: Window,
    ) -> PulledCalendar | None:
        """One calendar, or ``None`` if it doesn't hold events."""
        name = repair_title(calendar.name)
        try:
            texts = gateway.event_texts(calendar, window.start, window.end)
            if texts is None:
                return None
            events = tuple(
                event
                for text in texts
                for event in parse_events(
                    text,
                    window=window,
                    apple_id=self._username.get_secret_value(),
                    zone=self._zone,
                )
            )
        except GatewayError as error:
            if error.category == "auth_failed":
                error.calendar = self._label(number, name)
                raise
            _log_failure(
                "an icloud calendar failed",
                self._label(number, name),
                error.stage,
                error.status,
                error.category,
                error.error_class,
            )
        except UnreadableCalendarText as error:
            _log_failure(
                "an icloud calendar failed",
                self._label(number, name),
                "parse_events",
                None,
                "rejected",
                f"{type(error).__name__} cause={error.cause}",
            )
        else:
            return PulledCalendar(
                external_id=calendar.external_id,
                name=name,
                complete=True,
                events=events,
            )
        return PulledCalendar(
            external_id=calendar.external_id, name=name, complete=False
        )

    def _label(self, number: int, name: str) -> str:
        """Which calendar, for the log.

        The server chooses the name, so it is kept to one bounded line, and left
        out if it could be an address or the sign-in.
        """
        line = " ".join(name.split())
        folded = line.casefold()
        private = (
            self._username.get_secret_value().partition("@")[0],
            self._password.get_secret_value(),
        )
        if (
            not line
            or _ADDRESS_CHARACTERS & set(line)
            or _PHONE_NUMBER.search(line)
            or any(part and part.casefold() in folded for part in private)
        ):
            return f"calendar={number}"
        return f"calendar={number} name={line[:_NAME_LIMIT]!r}"


def _log_failure(
    what: str,
    calendar: str,
    stage: str,
    status: int | None,
    category: str,
    error: str,
) -> None:
    _LOG.warning(
        "%s: %sstage=%s category=%s error=%s status=%s",
        what,
        f"{calendar} " if calendar else "",
        stage,
        category,
        error,
        status or "none",
    )
