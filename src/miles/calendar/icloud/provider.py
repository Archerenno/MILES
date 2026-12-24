"""The iCloud Calendar provider: the read-only gateway plus the parser.

Nothing here logs an address, a calendar's name or id, or event text.
"""

import logging
from collections.abc import Callable
from datetime import tzinfo

from pydantic import SecretStr

from miles.calendar.icloud.gateway import GatewayError, ICloudGateway, RemoteCalendar
from miles.calendar.icloud.parse import UnreadableCalendarText, parse_events
from miles.calendar.model import (
    ProviderError,
    PulledCalendar,
    Source,
    Window,
)
from miles.calendar.text import repair_title

_LIBRARY_LOGGERS = ("caldav", "niquests", "urllib3", "urllib3_future", "requests")

_LOG = logging.getLogger(__name__)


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
        for name in _LIBRARY_LOGGERS:
            logging.getLogger(name).setLevel(logging.WARNING)
        self._username = username
        self._password = password
        self._client_factory = client_factory
        self._zone = zone

    def pull(self, window: Window) -> list[PulledCalendar]:
        try:
            return self._pull(window)
        except GatewayError as error:
            failure = (error.category, error.error_class)
        except Exception as error:
            failure = ("rejected", type(error).__name__)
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
                self._calendar(gateway, calendar, window)
                for calendar in gateway.calendars()
            ]
        finally:
            gateway.close()
        return [calendar for calendar in pulled if calendar is not None]

    def _calendar(
        self, gateway: ICloudGateway, calendar: RemoteCalendar, window: Window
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
                raise
            _LOG.warning(
                "an icloud calendar failed: %s (%s)",
                error.category,
                error.error_class,
            )
        except UnreadableCalendarText as error:
            _LOG.warning("an icloud calendar failed: %s", type(error).__name__)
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
