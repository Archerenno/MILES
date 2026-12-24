"""The two repairs made to event text before it is stored.

Invites are written by anyone: control characters are removed, except line
breaks and tabs, as are lone surrogates (half an emoji, which the database can't
store), and overlong text is cut. Both providers use these.
"""

import unicodedata

TITLE_LIMIT = 300
LOCATION_LIMIT = 300
DESCRIPTION_LIMIT = 4000

_KEPT = "\n\r\t"


def _repair(text: str, limit: int) -> str:
    return "".join(
        char
        for char in text
        if char in _KEPT or unicodedata.category(char) not in ("Cc", "Cs")
    )[:limit]


def repair_title(text: str) -> str:
    return _repair(text, TITLE_LIMIT)


def repair_location(text: str) -> str:
    return _repair(text, LOCATION_LIMIT)


def repair_description(text: str) -> str:
    return _repair(text, DESCRIPTION_LIMIT)
