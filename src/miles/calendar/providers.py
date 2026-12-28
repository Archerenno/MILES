"""Builds the real calendar providers.

One is built only for a configured source, and its module is imported only then,
so a source that isn't set up never loads its library.
"""

from collections.abc import Mapping

from miles.calendar.model import CalendarProvider, Source
from miles.calendar.sources import SourceConfig
from miles.config import Settings


def build_providers(
    settings: Settings, configs: Mapping[Source, SourceConfig]
) -> list[CalendarProvider]:
    """The real providers of the configured sources."""
    providers: list[CalendarProvider] = []
    if configs["google"].configured:
        # Imported here, so an unconfigured source loads no library.
        from miles.calendar.google.provider import GoogleProvider

        providers.append(GoogleProvider(settings.private_dir))
    if configs["icloud"].configured:
        from miles.calendar.icloud.provider import ICloudProvider

        providers.append(
            ICloudProvider(settings.icloud_username, settings.icloud_app_password)
        )
    return providers
