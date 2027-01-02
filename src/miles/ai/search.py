"""Find the parts of the owner's other files that a message asks about.

:func:`find_matches` is pure and deterministic: the same message, files, limit
and time always give the same result. It matches words, never calls Claude and
never logs, because all of it is private.

Words are compared as in :mod:`miles.ai.selection`, ignoring accents. Longer
words also match one edit apart, and titles also match with their spaces and
punctuation removed, so "to-do" finds "Todo".
"""

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from miles.ai.context import (
    KIND_JOURNAL,
    KIND_OWNER_FILE,
    KIND_OWNER_LIST,
    KIND_SYSTEM_FILE,
    KIND_WORK_TICKETS,
    DataSection,
    clean_label,
)
from miles.ai.files import OwnerFile, Source
from miles.ai.journal import parked_section
from miles.ai.selection import PART_OVERHEAD_CHARS, words_of

MAX_MATCHES = 5
MAX_TITLE_CHARS = 120
"""So that the tickets' age after their title is never cut off."""

GAP = "[...]"
"""Marks lines left out of an excerpt."""

_TITLE_WEIGHT = 3.0
_NAMED_WEIGHT = 4.0
"""For a whole title or list item named in the message."""

_NEAR_WEIGHT = 0.8
_KEEP_SHARE = 1 / 3
"""A file is sent if it scores this much of the best file's score."""

_COVER_SHARE = 3 / 4
"""Or if it holds this much of what the fullest file holds, so that a title match
can't crowd out a file that disagrees with it."""

_SYSTEM_SHARE = 1 / 4
"""Room held back for another system document, which wins over notes and lists."""

_ANCHORS = 3
_GAP_RESERVE = 60
_MIN_ROOM = 100
_FUZZY_WORD_CHARS = 5
_FUZZY_TITLE_CHARS = 6
_MAX_FUZZY_CHARS = 40
_PHRASE_TOKENS = 8
_PHRASE_CHARS = 4

# Words that ask for something without saying what about. They are dropped as
# written, so "shows", "things" and "items" still find a title that says so.
_FILLER = frozenset(
    "after before came come comes tell show give please there one ones thing item "
    "what".split()
)

_PARKED = frozenset({"park", "parks", "parked", "parking"})
"""A message with one of these asks about parked tasks."""

_NEXT = "next"
_FOLLOWS = frozenset({"after", "before", "following"})
"""Words that say a line of the tickets is about to be named."""

_NEXT_LABELS = frozenset({"next", "next up", "up next"})
# "next" as a whole word: not "Nextcloud", "next-gen" or "Next.js".
_NEXT_WORD = re.compile(r"(?<![^\W_])next(?![^\W_]|[-.'][^\W_])")

_EXTRA_TITLE_WORDS = {
    Source.TICKETS: frozenset({"arro", "orbit", "ticket", "work"}),
    Source.REMINDERS: frozenset({"reminder"}),
}

_KINDS = {
    Source.SYSTEM: KIND_SYSTEM_FILE,
    Source.GOALS: KIND_OWNER_FILE,
    Source.JOURNAL: KIND_JOURNAL,
    Source.TICKETS: KIND_WORK_TICKETS,
    Source.NOTE: KIND_OWNER_LIST,
    Source.LISTS: KIND_OWNER_LIST,
    Source.REMINDERS: KIND_OWNER_LIST,
}

_TOKEN = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
# Starts only where a word does, and never backtracks: without both, one long run
# of letters takes quadratic time.
_COMPOUND = re.compile(r"(?<![^\W_])[^\W_]++(?:[-.][^\W_]++)++")
_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+")
_MARKER = re.compile(r"^\s*(?:#{1,6}|[-*+•–⁃◦✓]|[0-9]{1,9}[.)])[ \t]+(?:\[[ xX]\] )?")
_DIGITS = re.compile(r"[0-9]+")


@dataclass(frozen=True, slots=True)
class Match:
    """One file to send, and the title to show under the reply."""

    title: str
    section: DataSection


class _Near:
    """Finds whether a string is one edit from any of a fixed set."""

    def __init__(self, strings: Iterable[str]) -> None:
        self._index: dict[str, list[str]] = {}
        for string in sorted(strings):
            for variant in _variants(string):
                self._index.setdefault(variant, []).append(string)

    def find(self, string: str) -> str | None:
        for variant in sorted(_variants(string)):
            for other in self._index.get(variant, ()):
                if _one_edit(string, other):
                    return other
        return None


def _variants(string: str) -> set[str]:
    """``string`` and every string made by leaving one character out."""
    if len(string) > _MAX_FUZZY_CHARS:
        return set()
    return {string, *(string[:i] + string[i + 1 :] for i in range(len(string)))}


def _one_edit(first: str, second: str) -> bool:
    """One character added, dropped or changed, or two neighbours swapped.

    Numbers must be the same, so "plan 2" never finds "plan 3".
    """
    if _DIGITS.findall(first) != _DIGITS.findall(second):
        return False
    if len(first) > len(second):
        first, second = second, first
    if len(second) - len(first) > 1:
        return False
    at = 0
    while at < len(first) and first[at] == second[at]:
        at += 1
    if len(first) < len(second):
        return first[at:] == second[at + 1 :]
    return first[at + 1 :] == second[at + 1 :] or (
        first[at : at + 2] == second[at : at + 2][::-1]
        and first[at + 2 :] == second[at + 2 :]
    )


def _fold(text: str) -> str:
    if text.isascii():
        return text.casefold()
    decomposed = unicodedata.normalize("NFKD", text).casefold()
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return plain.replace("\u2019", "'")


def _words(text: str) -> frozenset[str]:
    folded = _fold(text)
    joined = " ".join(re.sub(r"[-.]", "", word) for word in _COMPOUND.findall(folded))
    said = _TOKEN.sub(
        lambda m: " " if m[0].removesuffix("'s") in _FILLER else m[0], folded
    )
    return words_of(f"{said} {joined}")


def _tokens(text: str) -> list[str]:
    return [token.replace("'", "") for token in _TOKEN.findall(_fold(text))]


class _Query:
    """What the message asks about."""

    def __init__(self, message: str) -> None:
        tokens = _tokens(message)
        self.words = _words(message)
        self.follows = not _FOLLOWS.isdisjoint(tokens)
        # "deep work" also finds "deepwork", but only spelled exactly.
        self.joined = {a + b for a, b in zip(tokens, tokens[1:], strict=False)}
        self.phrases = {
            phrase
            for start in range(len(tokens))
            for end in range(start + 1, min(start + _PHRASE_TOKENS, len(tokens)) + 1)
            if len(phrase := "".join(tokens[start:end])) >= _PHRASE_CHARS
        }
        self._near_phrases = _Near(
            p for p in self.phrases if len(p) >= _FUZZY_TITLE_CHARS
        )

    def matches(self, vocabulary: Iterable[str]) -> dict[str, tuple[str, float]]:
        """For each word of the files that matches: which word asked, and how well."""
        near = _Near(
            w for w in self.words if len(w) >= _FUZZY_WORD_CHARS and w.isalpha()
        )
        found = {}
        for word in vocabulary:
            if word in self.words or word in self.joined:
                found[word] = (word, 1.0)
            elif len(word) >= _FUZZY_WORD_CHARS and word.isalpha():
                if asked := near.find(word):
                    found[word] = (asked, _NEAR_WEIGHT)
        return found

    def names(self, title: str) -> bool:
        """Whether the whole of ``title`` is in the message."""
        squashed = "".join(_tokens(title))
        if len(squashed) < _PHRASE_CHARS:
            return False
        if squashed in self.phrases:
            return True
        return (
            len(squashed) >= _FUZZY_TITLE_CHARS
            and self._near_phrases.find(squashed) is not None
        )


@dataclass(slots=True)
class _Scored:
    file: OwnerFile
    title_words: frozenset[str]
    line_words: list[frozenset[str]]
    score: float = 0.0
    cover: float = 0.0
    """The rarity of the asked words the file holds anywhere."""

    anchors: tuple[int, ...] = ()
    starts: frozenset[int] = frozenset()
    """The anchors that begin a list or part, so only the lines after them count."""


def find_matches(
    message: str, files: Sequence[OwnerFile], limit: int, now: datetime
) -> tuple[Match, ...]:
    """The best matching files, best first, within ``limit`` characters.

    A file costs its label and text, plus ``PART_OVERHEAD_CHARS``. ``now`` is
    local time, for the age of the tickets.

    A message about parked tasks always gets the journal's whole "Currently
    parked" section, as far as ``limit`` allows: it comes first, and the other
    files, the rest of the journal among them, share what is left.
    """
    parked = _parked_match(message, files, limit)
    if parked is None:
        return _search(message, files, limit, now)
    match, cost, others = parked
    rest = _search(message, others, limit - cost, now)
    return (match, *rest[: MAX_MATCHES - 1])


def _search(
    message: str, files: Sequence[OwnerFile], limit: int, now: datetime
) -> tuple[Match, ...]:
    """The files whose words match the message."""
    query = _Query(message)
    scored = [
        _Scored(
            file,
            _words(file.title) | _EXTRA_TITLE_WORDS.get(file.source, frozenset()),
            [_words(line) for line in file.lines],
        )
        for file in files
    ]
    vocabulary: set[str] = set()
    for item in scored:
        vocabulary.update(item.title_words, *item.line_words)
    matched = query.matches(vocabulary)

    in_files = Counter()
    for item in scored:
        present = item.title_words.union(*item.line_words)
        in_files.update({matched[word][0] for word in present if word in matched})
    rarity = {word: math.log(1 + len(files) / n) for word, n in in_files.items()}
    for item in scored:
        _score(item, query, matched, rarity, math.log(1 + len(files)))

    best = max((item.score for item in scored), default=0.0)
    if best <= 0:
        return ()
    ranked = _best(scored, best)
    system = next((i for i in ranked if i.file.source is Source.SYSTEM), None)
    reserved = 0
    if system is not None:
        need = sum(len(line) + 1 for line in system.file.lines) + PART_OVERHEAD_CHARS
        reserved = min(need + MAX_TITLE_CHARS, int(limit * _SYSTEM_SHARE))

    matches: list[Match] = []
    left = limit
    for index, item in enumerate(ranked):
        title = clean_label(item.file.title)[:MAX_TITLE_CHARS] or "Untitled"
        label = _label(title, item.file, now)
        if item is system:
            reserved = 0
        room = left - reserved - len(label) - PART_OVERHEAD_CHARS
        if index < len(ranked) - 1:
            room = min(room, limit // 2)
        if room < _MIN_ROOM:
            continue
        text = _excerpt(item, room)
        matches.append(Match(title, DataSection(_KINDS[item.file.source], label, text)))
        left -= len(label) + len(text) + PART_OVERHEAD_CHARS
    return tuple(matches)


def _parked_match(
    message: str, files: Sequence[OwnerFile], limit: int
) -> tuple[Match, int, list[OwnerFile]] | None:
    """If ``message`` asks: the "Currently parked" section, what it costs, and
    the files still to search, with that section cut out of the journal."""
    if _PARKED.isdisjoint(_tokens(message)):
        return None
    for file in files:
        if file.source is not Source.JOURNAL:
            continue
        found = parked_section(file.lines)
        if found is None:
            return None
        heading, _, end = found
        lines = file.lines[heading:end]
        room = limit - len(file.title) - PART_OVERHEAD_CHARS
        if room < _MIN_ROOM:
            return None
        text = "\n".join(lines).rstrip()
        if len(text) > room:  # Cut at a line, keeping the oldest entries.
            cut = text[: room - len(GAP) - 1]
            text = f"{cut[: cut.rfind(chr(10)) + 1] or cut + chr(10)}{GAP}"
        section = DataSection(KIND_JOURNAL, file.title, text)
        cost = len(file.title) + len(text) + PART_OVERHEAD_CHARS
        kept = file.lines[:heading] + file.lines[end:]
        others = [other for other in files if other is not file]
        if any(line.strip() for line in kept):
            others.insert(files.index(file), replace(file, lines=kept))
        return Match(file.title, section), cost, others
    return None


def _best(scored: list[_Scored], best: float) -> list[_Scored]:
    """The files to send, best first, at most ``MAX_MATCHES``."""
    fullest = max(item.cover for item in scored)
    # The sort is stable, so ties stay in the order of the files within a source.
    order = list(Source)
    ranked = sorted(
        (
            item
            for item in scored
            if item.score > 0
            and (
                item.score >= best * _KEEP_SHARE or item.cover >= fullest * _COVER_SHARE
            )
        ),
        key=lambda item: (-item.score, order.index(item.file.source)),
    )
    chosen = ranked[:MAX_MATCHES]
    # A system document wins over notes and lists, so their number can't leave it out.
    system = next((i for i in ranked if i.file.source is Source.SYSTEM), None)
    if system is not None and system not in chosen:
        chosen[-1] = system
    return chosen


def _score(
    item: _Scored,
    query: _Query,
    matched: dict[str, tuple[str, float]],
    rarity: dict[str, float],
    named_rarity: float,
) -> None:
    def hits(words: frozenset[str]) -> dict[str, float]:
        found: dict[str, float] = {}
        for word in words:
            if word in matched:
                asked, weight = matched[word]
                found[asked] = max(weight, found.get(asked, 0.0))
        return found

    def value(found: dict[str, float]) -> float:
        # Sorted, so that the sum doesn't depend on the order of a set.
        return sum(rarity[word] * found[word] for word in sorted(found))

    title_hits = hits(item.title_words)
    title_score = _TITLE_WEIGHT * value(title_hits)
    if query.names(item.file.title):
        title_score += _NAMED_WEIGHT * named_rarity

    per_line = [hits(words) for words in item.line_words]
    lines_with = Counter(word for found in per_line for word in found)
    headings = [bool(_HEADING.match(line)) for line in item.file.lines]
    named = [
        bool(item.line_words[i])
        and "".join(_tokens(_MARKER.sub("", line))) in query.phrases
        for i, line in enumerate(item.file.lines)
    ]

    best_line = 0.0
    for i, found in enumerate(per_line):
        factor = 2 if headings[i] else 1
        line = factor * value(found) + named[i] * _NAMED_WEIGHT * named_rarity
        best_line = max(best_line, line)
    body = best_line + 0.5 * value({w: 1.0 for w in lines_with})
    item.score = title_score + body
    item.cover = value(title_hits | {w: 1.0 for w in lines_with})

    # Where to cut a long file. First, where a list or part begins: these are sent
    # whatever else matches, so no word the message happens to share with a later
    # line can lose them.
    matched_headings = sorted(
        (
            i
            for i, found in enumerate(per_line)
            if headings[i] and found.keys() - {_NEXT}
        ),
        key=lambda i: -value(per_line[i]),
    )
    identified = bool(title_hits.keys() - {_NEXT}) or query.names(item.file.title)
    next_part = None
    if item.file.source is Source.TICKETS and _NEXT in query.words:
        next_part = _next_part(item.file.lines)

    if next_part is not None:
        # The tickets are already in order: "next" is answered from this part.
        starts = [next_part]
    elif item.file.source is Source.LISTS:
        # One file of many lists: a heading says more than the file's title.
        own = [i for i in matched_headings if per_line[i].keys() - title_hits.keys()]
        starts = own[:2] or ([0] if identified else matched_headings[:2])
    else:
        starts = ([0] if identified else []) + matched_headings[:1]
    starts = list(dict.fromkeys(starts))
    item.starts = frozenset(starts)

    # Then the lines that best match. A word on many lines says little, and the
    # title's words say which file, not where in it. Nor does "next", once it is
    # known which list, or which part of the tickets.
    dropped = {_NEXT} if starts else set()

    def anchor_scores(skip: set[str]) -> list[float]:
        return [
            0.0
            if i in item.starts
            else sum(
                rarity[w] * found[w] / lines_with[w]
                for w in sorted(found)
                if w not in skip and w not in dropped
            )
            * (2 if headings[i] else 1)
            # A line that only says "Next" isn't named by asking what's next.
            + (named[i] and not (found and found.keys() <= dropped))
            * _NAMED_WEIGHT
            * named_rarity
            for i, found in enumerate(per_line)
        ]

    scores: list[float] = []
    general = title_hits.keys() | {_NEXT}
    # Beside the Next part, other lines take room only if the message points at one.
    if next_part is None or _names_a_line(query, per_line, lines_with, named, general):
        scores = anchor_scores(set(title_hits))
        if not any(scores):
            scores = anchor_scores(set())
    top = max(scores, default=0.0)
    ranked = sorted(
        (i for i, score in enumerate(scores) if top and score >= top / 2),
        key=lambda i: -scores[i],
    )
    item.anchors = (*starts, *ranked[: _ANCHORS - len(starts)])


def _next_part(lines: Sequence[str]) -> int | None:
    """The line where the tickets' Next part begins, if they have one.

    A heading wins over a plain label, and a label over a line that only starts
    with the word, such as a ticket called "Next sprint planning".
    """
    found: list[tuple[int, int]] = []
    for index, line in enumerate(lines):
        text = _MARKER.sub("", line).strip(" \t*_#:").casefold()
        word = _NEXT_WORD.search(text)
        if word is None:
            continue
        if _HEADING.match(line):
            rank = 0 if text in _NEXT_LABELS else 1 if word.start() == 0 else 2
        elif text in _NEXT_LABELS and not _MARKER.match(line):
            rank = 3
        elif word.start() == 0:
            rank = 4
        else:
            continue
        found.append((rank, index))
    return min(found)[1] if found else None


def _names_a_line(
    query: _Query,
    per_line: list[dict[str, float]],
    lines_with: Counter[str],
    named: list[bool],
    general: set[str],
) -> bool:
    """Whether the message points at one line: by its number, as the whole line,
    by two of its words, by a word few lines have, or by a word of it after
    "after" and the like.

    ``general`` words say nothing about which line.
    """
    for found, whole in zip(per_line, named, strict=True):
        words = found.keys() - general
        if words and (
            whole
            or query.follows
            or len(words) >= 2
            or any(len(w) >= 3 and lines_with[w] <= _ANCHORS for w in words)
            # A ticket's number, not a count such as "the next 3".
            or any(len(w) >= 3 and _DIGITS.search(w) for w in words)
        ):
            return True
    return False


def _label(title: str, file: OwnerFile, now: datetime) -> str:
    # Only the tickets are a copy of something kept elsewhere, so only they have
    # an age. The owner's notes and lists were imported once and are current.
    if file.source is not Source.TICKETS:
        return title
    if file.copied is None:
        return f"{title} (copy date unknown)"
    age = now.replace(tzinfo=None) - file.copied
    if age <= timedelta(days=1):
        return f"{title} (copied within the last day)"
    unit = "day" if age.days == 1 else "days"
    return f"{title} (copied {age.days} {unit} ago, more than a day old)"


def _excerpt(item: _Scored, room: int) -> str:
    """The whole file if it fits ``room``, else the lines around its anchors.

    Lines keep their order. Each run also gets the heading it falls under.
    """
    lines = item.file.lines
    whole = "\n".join(lines)
    if len(whole) <= room:
        return whole

    chosen: dict[int, str] = {}
    left = room - _GAP_RESERVE
    anchors = item.anchors or (0,)
    for number, anchor in enumerate(anchors):
        share = left // (len(anchors) - number)
        used = 0

        def take(index: int, share: int = share) -> bool:
            nonlocal used
            if index in chosen:
                return True
            if used + len(lines[index]) + 1 > share:
                return False
            chosen[index] = lines[index]
            used += len(lines[index]) + 1
            return True

        if not take(anchor):  # One line longer than the share: send its start.
            chosen[anchor] = lines[anchor][: max(share - 1, 0)]
            used = share
        heading = next(
            (i for i in range(anchor, -1, -1) if _HEADING.match(lines[i])), None
        )
        if heading is not None:
            take(heading)

        low = high = anchor
        up, down = anchor not in item.starts, True
        while up or down:
            # Two lines after for each line before: "what comes after" is commoner.
            for _ in range(2):
                if down:
                    down = high + 1 < len(lines) and take(high + 1)
                    high += down
            if up:
                up = low > 0 and take(low - 1)
                low -= up
        left -= used

    out: list[str] = []
    previous = -1
    for index in sorted(chosen):
        if index != previous + 1:
            out.append(GAP)
        out.append(chosen[index])
        previous = index
    if previous != len(lines) - 1:
        out.append(GAP)
    return "\n".join(out)
