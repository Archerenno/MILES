"""Choose the parts of the system document to send with a question.

:func:`parts_to_send` sends every part if they all fit, and otherwise leaves the
choice to :func:`select_parts`. Both take the owner's message, their previous
message, the document's parts and a character limit, and return the chosen parts.
:func:`select_parts` matches words and nothing else, so it is the one piece to
replace if selection does badly on the real document.

It is pure and deterministic. It never logs, because part text is private.
"""

import re
import unicodedata
from collections.abc import Sequence

from miles.ai.documents import DocumentPart

HEADING_WEIGHT = 3
"""Score for each query word found in a part's headings. A starting value."""

BODY_WEIGHT = 1
"""Score for each query word found in a part's text. A starting value."""

PART_OVERHEAD_CHARS = 150
"""Charged to each part for the tags and label it is sent with, so thousands of
tiny parts can't add up to far more than the limit."""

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

_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
"""A word, with any apostrophes inside it. Quote marks around it are left out."""

_CONTRACTIONS = ("n't", "'m", "'ll", "'re", "'ve", "'d")
"""Endings of words that say nothing about the topic, such as "don't"."""


def parts_to_send(
    message: str,
    previous_message: str | None,
    parts: Sequence[DocumentPart],
    limit: int,
) -> tuple[DocumentPart, ...]:
    """Every part with text, in document order, if together they fit ``limit``.

    Otherwise :func:`select_parts` chooses. A part costs the same as it does
    there.
    """
    eligible = tuple(part for part in parts if part.text)
    if sum(map(_cost, eligible)) <= limit:
        return eligible
    return select_parts(message, previous_message, parts, limit)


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
    the characters of its joined heading and its text, plus
    ``PART_OVERHEAD_CHARS``. Parts without text are never chosen.
    """
    query = match_words(message) | match_words(previous_message or "")
    eligible = [part for part in parts if part.text]
    # Parts share their parent headings, so each heading is read only once.
    in_heading: dict[str, frozenset[str]] = {}
    scores = [_score(part, query, in_heading) for part in eligible]
    # The sort is stable, so ties stay in document order.
    ranked = sorted(
        (index for index, score in enumerate(scores) if score > 0),
        key=lambda index: -scores[index],
    )

    chosen: list[DocumentPart] = []
    left = limit
    for index in ranked or range(len(eligible)):
        part = eligible[index]
        cost = _cost(part)
        if cost <= left:
            chosen.append(part)
            left -= cost
    return tuple(chosen)


def _cost(part: DocumentPart) -> int:
    # The length of ``part.heading``, without building it for every part.
    path = part.heading_path
    heading = sum(len(name) for name in path) + len(" > ") * (len(path) - 1)
    return heading + len(part.text) + PART_OVERHEAD_CHARS


def _score(
    part: DocumentPart, query: frozenset[str], in_heading: dict[str, frozenset[str]]
) -> int:
    in_headings: set[str] = set()
    for name in part.heading_path:
        if name not in in_heading:
            in_heading[name] = query & match_words(name)
        in_headings |= in_heading[name]
    in_text = query & match_words(part.text)
    return HEADING_WEIGHT * len(in_headings) + BODY_WEIGHT * len(in_text)


def match_words(text: str) -> frozenset[str]:
    """The distinct words of ``text`` that count for matching."""
    # Twice, because casefolding can undo the normalisation.
    text = unicodedata.normalize("NFKC", text).casefold()
    text = unicodedata.normalize("NFKC", text).replace("\u2019", "'")
    words = (
        word.removesuffix("'s")
        for word in _WORD.findall(text)
        if not word.endswith(_CONTRACTIONS)
    )
    return frozenset(
        _singular(word)
        for word in words
        if word not in COMMON_WORDS and not (len(word) == 1 and word.isalpha())
    )


def _singular(word: str) -> str:
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word
