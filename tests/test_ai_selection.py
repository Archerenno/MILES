"""Choosing document parts for a question. Every document here is invented."""

import sys
import time

import pytest

from conftest import SRC, imported_names
from miles.ai import selection
from miles.ai.documents import DocumentPart, split_document
from miles.ai.selection import PART_OVERHEAD_CHARS, parts_to_send, select_parts

PARTS = split_document(
    """# Example area
## Gears
Gear 1 is slow. Gear 2 is quick.
## Rotation
Swap the blue box for the red box.
# Meals
Soup on the first day. Change gear before cooking.
# Empty heading
"""
)
GEARS, ROTATION, MEALS = (part for part in PARTS if part.text)
PLENTY = 10_000


def _cost(*parts: DocumentPart) -> int:
    return sum(
        len(part.heading) + len(part.text) + PART_OVERHEAD_CHARS for part in parts
    )


def _part(heading: str, text: str) -> DocumentPart:
    return DocumentPart((heading,), text)


def test_question_selects_the_matching_part_first() -> None:
    assert select_parts("what gear am I in?", None, PARTS, PLENTY) == (GEARS, MEALS)


def test_limit_for_one_part_gives_only_the_best() -> None:
    assert select_parts("what gear am I in?", None, PARTS, _cost(GEARS)) == (GEARS,)


def test_follow_up_selects_through_the_previous_message() -> None:
    chosen = select_parts("and after that?", "what gear am I in?", PARTS, PLENTY)
    assert chosen == (GEARS, MEALS)


def test_both_messages_count() -> None:
    chosen = select_parts("rotation", "soup", PARTS, PLENTY)
    assert chosen == (ROTATION, MEALS)


@pytest.mark.parametrize(
    "message", ["zebra quartz", "what should I do about it?", "", "?! _ x"]
)
def test_no_match_gives_document_order_up_to_the_limit(message: str) -> None:
    assert select_parts(message, None, PARTS, PLENTY) == (GEARS, ROTATION, MEALS)
    limit = _cost(GEARS, ROTATION)
    assert select_parts(message, None, PARTS, limit) == (GEARS, ROTATION)


def test_common_words_never_select_a_part() -> None:
    parts = (_part("One", "soup"), _part("Two", "what should I do about it"))
    assert select_parts("what should I do about it?", None, parts, PLENTY) == parts
    assert select_parts("what soup should I do?", None, parts, PLENTY) == (parts[0],)


@pytest.mark.parametrize(
    "word",
    """
    a an the and or but if of to in on at for with by from as about
    is am are was were be been do does did have has had
    i me my you your it its we our this that these those
    what which who when where why how
    should would could can will not no so
    """.split(),
)
def test_each_common_word_is_ignored(word: str) -> None:
    parts = (_part("One", word), _part("Two", "lamp"))
    assert select_parts(f"{word} lamp", None, parts, PLENTY) == (parts[1],)


@pytest.mark.parametrize("word", ["now", "next", "today", "cans", "tv"])
def test_words_that_carry_meaning_count(word: str) -> None:
    parts = (_part("One", "soup"), _part("Two", word))
    assert select_parts(word, None, parts, PLENTY) == (parts[1],)


def test_heading_match_outranks_a_body_match() -> None:
    body, heading = _part("One", "lamp"), _part("Lamp", "other")
    assert select_parts("lamp", None, (body, heading), PLENTY) == (heading, body)


def test_heading_match_weighs_as_much_as_three_body_matches() -> None:
    heading, three = _part("Lamp", "other"), _part("One", "desk chair shelf")
    four = _part("Two", "desk chair shelf rug")
    message = "lamp desk chair shelf rug"
    for parts in ((heading, three), (three, heading), (four, heading)):
        assert select_parts(message, None, parts, PLENTY) == parts


def test_word_in_heading_and_text_counts_for_both() -> None:
    heading, both = _part("Lamp", "other"), _part("Lamp", "lamp")
    assert select_parts("lamp", None, (heading, both), PLENTY) == (both, heading)


def test_parent_heading_counts() -> None:
    parts = (_part("Meals", "soup"), DocumentPart(("Lamp", "Colour"), "red"))
    assert select_parts("lamp", None, parts, PLENTY) == (parts[1],)


def test_two_words_outrank_one_and_repeats_add_nothing() -> None:
    repeated = _part("One", "lamp lamp lamp lamp")
    both = _part("Two", "lamp desk")
    assert select_parts("lamp desk", None, (repeated, both), PLENTY) == (both, repeated)


@pytest.mark.parametrize("message", ["GEAR", "gears", "Gears!", "the-gear_s"])
def test_case_and_plurals_are_ignored(message: str) -> None:
    assert select_parts(message, None, PARTS, PLENTY)[0] == GEARS


@pytest.mark.parametrize(
    ("message", "text"),
    [("red_lamp", "lamp"), ("desk-lamp!", "(lamp)"), ("STRASSE", "stra\u00dfe")],
)
def test_words_match_across_punctuation_and_case(message: str, text: str) -> None:
    parts = (_part("Meals", "soup"), _part("Two", text))
    assert select_parts(message, None, parts, PLENTY) == (parts[1],)


def test_accented_letters_are_part_of_a_word() -> None:
    parts = (_part("One", "caf"), _part("Two", "lamp"))
    assert select_parts("caf\u00e9 lamp", None, parts, PLENTY) == (parts[1],)


@pytest.mark.parametrize(
    ("message", "heading"), [("gear", "Gears"), ("gears", "Gear"), ("cars", "Car")]
)
def test_plural_and_singular_match_each_other(message: str, heading: str) -> None:
    parts = (_part("Meals", "soup"), _part(heading, "slow"))
    assert select_parts(message, None, parts, PLENTY) == (parts[1],)


def test_word_ending_in_ss_is_not_a_plural() -> None:
    parts = (_part("One", "bas"), _part("Two", "lamp"))
    assert select_parts("bass lamp", None, parts, PLENTY) == (parts[1],)


@pytest.mark.parametrize("letter", ["x", "\u00e9"])
def test_single_letter_is_not_a_word(letter: str) -> None:
    parts = (_part("One", letter), _part("Two", "lamp"))
    assert select_parts(f"{letter} lamp", None, parts, PLENTY) == (parts[1],)


def test_double_s_and_short_words_keep_their_s() -> None:
    parts = (_part("One", "glas"), _part("Two", "ga"), _part("Three", "glass gas"))
    assert select_parts("glass gas", None, parts, PLENTY) == (parts[2],)


def test_single_digit_counts_as_a_word() -> None:
    parts = (_part("Gear 1", "slow"), _part("Gear 2", "quick"))
    assert select_parts("Gear 2", None, parts, PLENTY) == (parts[1], parts[0])


@pytest.mark.parametrize("message", ["gear", "zebra"])
@pytest.mark.parametrize("limit", [1, 170, 200, 240, 360, 420, 600, PLENTY])
def test_limit_is_never_exceeded(message: str, limit: int) -> None:
    assert _cost(*select_parts(message, None, PARTS, limit)) <= limit


def test_cost_counts_the_whole_joined_heading() -> None:
    assert select_parts("gear", None, (GEARS,), _cost(GEARS)) == (GEARS,)
    assert select_parts("gear", None, (GEARS,), _cost(GEARS) - 1) == ()


@pytest.mark.parametrize("message", ["lamp", "zebra"])
def test_oversized_part_is_skipped_whole(message: str) -> None:
    big = _part("Lamp", "lamp " + "x" * 500)
    small = _part("Other", "lamp")
    assert select_parts(message, None, (big, small), 300) == (small,)


def test_ties_keep_document_order_and_equal_parts_both_count() -> None:
    first, other, again = _part("A1", "lamp"), _part("B1", "lamp"), _part("A1", "lamp")
    parts = (first, other, again)
    assert select_parts("lamp", None, parts, PLENTY) == parts
    assert select_parts("zebra", None, parts, PLENTY) == parts


def test_ties_between_different_parts_keep_document_order() -> None:
    parts = (_part("One", "lamp"), _part("Two", "lamp"))
    assert select_parts("lamp", None, parts, PLENTY) == parts


def test_heading_only_part_is_never_chosen() -> None:
    assert any(part.heading == "Empty heading" for part in PARTS)
    chosen = select_parts("empty heading", None, PARTS, PLENTY)
    assert chosen == (GEARS, ROTATION, MEALS)


def test_only_empty_text_rules_a_part_out() -> None:
    parts = (_part("One", ""), _part("Two", " "))
    assert select_parts("zebra", None, parts, PLENTY) == (parts[1],)


@pytest.mark.parametrize("message", ["gear", "zebra"])
def test_nothing_to_choose_gives_nothing(message: str) -> None:
    assert select_parts(message, None, (), PLENTY) == ()
    assert select_parts(message, None, PARTS, 0) == ()
    assert select_parts(message, None, PARTS, -1) == ()


def test_no_previous_message_is_the_same_as_an_empty_one() -> None:
    assert select_parts("gear", None, PARTS, PLENTY) == select_parts(
        "gear", "", PARTS, PLENTY
    )


def test_same_inputs_give_the_same_output_and_stay_unchanged() -> None:
    parts = list(PARTS)
    first = select_parts("gear", "soup", parts, PLENTY)
    assert select_parts("gear", "soup", parts, PLENTY) == first
    assert parts == list(PARTS)


def test_every_part_is_charged_for_its_tags() -> None:
    assert PART_OVERHEAD_CHARS == 150
    parts = [_part("A", "b")] * 1_000
    assert len(select_parts("zebra", None, parts, 1_520)) == 10
    assert len(select_parts("zebra", None, parts, 1_519)) == 9


@pytest.mark.parametrize(
    "message",
    ["I don't know", "I don\u2019t know", "I'm", "we'll", "you're", "they've", "I'd"],
)
def test_contractions_never_select_a_part(message: str) -> None:
    parts = (_part("One", "soup"), _part("Two", "don't I'm we'll you're they've I'd"))
    assert select_parts(message, None, parts, PLENTY) == parts


@pytest.mark.parametrize("word", ["don", "ll", "ve"])
def test_contractions_leave_no_fragment_in_a_part(word: str) -> None:
    parts = (_part("One", "don't we'll they've"), _part("Two", "lamp"))
    assert select_parts(f"{word} lamp", None, parts, PLENTY) == (parts[1],)


@pytest.mark.parametrize(
    ("message", "text"),
    [
        ("gear's", "Gears"),
        ("gear\u2019s", "gear"),
        ("gear", "the gear's speed"),
        ("'gear'", "gear"),
        ("gears'", "gear"),
        ("o'clock", "six o\u2019clock"),
        ("caf\u00e9", "cafe\u0301"),
        ("cafe\u0301", "CAF\u00c9"),
        ("\uff47\uff45\uff41\uff52", "gear"),
    ],
)
def test_forms_of_one_word_match(message: str, text: str) -> None:
    parts = (_part("One", "soup clock s cafe"), _part("Two", text))
    assert select_parts(message, None, parts, PLENTY) == (parts[1],)


def test_its_is_a_common_word() -> None:
    parts = (_part("One", "it's"), _part("Two", "lamp"))
    assert select_parts("it's a lamp", None, parts, PLENTY) == (parts[1],)


def test_a_huge_heading_is_read_once_not_once_per_part() -> None:
    top = "word " * 40_000
    parts = [DocumentPart((top, f"Sub {n}"), "text") for n in range(20_000)]
    started = time.perf_counter()
    assert select_parts("word lamp", None, parts, 24_000) == ()
    # Reading it for every part would take minutes.
    assert time.perf_counter() - started < 20


def test_imports_only_the_standard_library_and_the_part_type() -> None:
    names = imported_names(SRC / "miles" / "ai" / "selection.py")
    assert [name for name in names if name.split(".")[0] == "miles"] == [
        "miles.ai.documents.DocumentPart"
    ]
    others = {name.split(".")[0] for name in names} - {"miles"}
    assert others <= sys.stdlib_module_names


def test_the_choosers_and_word_matching_are_the_only_public_functions() -> None:
    public = [
        name
        for name, value in vars(selection).items()
        if not name.startswith("_")
        and getattr(value, "__module__", None) == selection.__name__
    ]
    # words_of is shared with miles.ai.recall and miles.ai.search.
    assert public == ["parts_to_send", "select_parts", "words_of"]


@pytest.mark.parametrize("message", ["what gear am I in?", "zebra", ""])
def test_parts_that_all_fit_are_all_sent_in_document_order(message: str) -> None:
    parts = (MEALS, ROTATION, GEARS)
    empty = DocumentPart(("Empty heading",), "")
    limit = _cost(*parts)
    assert parts_to_send(message, None, (empty, *parts), limit) == parts


def test_parts_that_do_not_all_fit_are_selected() -> None:
    parts = (MEALS, ROTATION, GEARS)
    limit = _cost(*parts) - 1
    for message, previous in (("what gear am I in?", None), ("and then?", "gear")):
        chosen = parts_to_send(message, previous, parts, limit)
        assert chosen == select_parts(message, previous, parts, limit)
        assert chosen != parts
