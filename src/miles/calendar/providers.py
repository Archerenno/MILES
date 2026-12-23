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
    """The real providers of the configured sources. None exists yet."""
    return []
