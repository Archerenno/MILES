"""Choose the older chat messages to send with a new one.

:func:`select_messages` matches words, as :mod:`miles.ai.selection` does, and
weighs a word by how rare it is among the earlier messages. It is pure and
deterministic. It never logs, because message text is private.
"""

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

from miles.ai.selection import PART_OVERHEAD_CHARS, match_words

ASKING_WORDS = frozenset(
    """
    say said tell told ask asked remember mention mentioned talk talked about
    know thank thanks please ok okay yes hello hi miles
    """.split()
)
"""Words about the asking itself, which don't count in chat. A starting list."""


@dataclass(frozen=True)
class OlderMessage:
    """A stored message that may be sent again."""

    id: int
    """Grows with time, so it also orders the messages."""

    role: str
    text: str = field(repr=False)
    created_at: datetime


def select_messages(
    message: str, earlier: Sequence[OlderMessage], limit: int
) -> tuple[OlderMessage, ...]:
    """The earlier messages that best match ``message``, oldest first.

    A match is a shared word that counts. A rarer word scores more, and between
    equal scores the newer message comes first. A message costs its text plus
    ``PART_OVERHEAD_CHARS``; one that doesn't fit in what is left of ``limit`` is
    skipped whole, and later ones are still tried. With no match, nothing.
    """
    query = match_words(message) - ASKING_WORDS
    if not query:
        return ()
    hits = [query & match_words(candidate.text) for candidate in earlier]
    found_in = Counter(word for hit in hits for word in hit)
    # fsum, so the order a set gives its words in can't change a score.
    scored = [
        (math.fsum(math.log1p(len(earlier) / found_in[word]) for word in hit), older)
        for hit, older in zip(hits, earlier, strict=True)
        if hit
    ]
    scored.sort(key=lambda pair: (-pair[0], -pair[1].id))

    chosen: list[OlderMessage] = []
    left = limit
    for _, older in scored:
        cost = len(older.text) + PART_OVERHEAD_CHARS
        if cost <= left:
            chosen.append(older)
            left -= cost
    return tuple(sorted(chosen, key=lambda older: older.id))
