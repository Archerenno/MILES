"""Choose the parts of the system document that a question needs.

:func:`select_parts` is the whole contract: the owner's message, their previous
message, the document's parts and a character limit in; the chosen parts out.
It matches words and nothing else, so it is the one piece to replace if
selection does badly on the real document.

It is pure and deterministic. It never logs, because part text is private.
"""

import re
from collections.abc import Sequence

from miles.ai.documents import DocumentPart

HEADING_WEIGHT = 3
"""Score for each query word found in a part's headings. A starting value."""

BODY_WEIGHT = 1
"""Score for each query word found in a part's text. A starting value."""

COMMON_WORDS = frozenset(
    """
    a an the and or but if of to in on at for with by from as about
    is am are was were be been do does did have has had
    i me my you your it its we our this that these those
    what which who when where why how
    should would could can will not no so
    """.split()
)
"""Words that say nothing about the topic. A starting list.

Words that can carry meaning in a question about the system, such as "now",
"next" and "today", stay out of it.
"""

_WORD = re.compile(r"[^\W_]+")


def select_parts(
    message: str,
    previous_message: str | None,
    parts: Sequence[DocumentPart],
    limit: int,
) -> tuple[DocumentPart, ...]:
    """The parts that share words with the two messages, best match first.

    Ties keep document order. If no part matches, parts are taken in document
    order instead. Either way a part that doesn't fit in what is left of
    ``limit`` is skipped whole, and later parts are still tried. A part costs
    the characters of its joined heading and its text. Parts without text are
    never chosen.
    """
    query = _words(message) | _words(previous_message or "")
    eligible = [part for part in parts if part.text]
    scores = [_score(part, query) for part in eligible]
    # The sort is stable, so ties stay in document order.
    ranked = sorted(
        (index for index, score in enumerate(scores) if score > 0),
        key=lambda index: -scores[index],
    )

    chosen: list[DocumentPart] = []
    left = limit
    for index in ranked or range(len(eligible)):
        part = eligible[index]
        cost = len(part.heading) + len(part.text)
        if cost <= left:
            chosen.append(part)
            left -= cost
    return tuple(chosen)


def _score(part: DocumentPart, query: frozenset[str]) -> int:
    in_headings = query & _words(" ".join(part.heading_path))
    in_text = query & _words(part.text)
    return HEADING_WEIGHT * len(in_headings) + BODY_WEIGHT * len(in_text)


def _words(text: str) -> frozenset[str]:
    """The distinct words of ``text`` that count for matching."""
    return frozenset(
        _singular(word)
        for word in _WORD.findall(text.casefold())
        if word not in COMMON_WORDS and not (len(word) == 1 and word.isalpha())
    )


def _singular(word: str) -> str:
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word
