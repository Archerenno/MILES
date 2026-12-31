"""The shared definition rules and the rotation's pure functions. Invented items."""

from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from miles.systems import definitions, rotation, waterfall
from miles.systems.definitions import (
    Clock,
    Definition,
    Entries,
    ItemId,
    ItemRef,
    Label,
    Strict,
    Text,
)
from miles.systems.errors import SystemsError


def _rotation(*ids: str, unavailable: str = "") -> rotation.RotationDefinition:
    items = [
        {"id": i, "label": f"Item {i}", "available": i not in unavailable.split()}
        for i in ids
    ]
    data = {"kind": "rotation", "schema_version": 1, "items": items}
    return rotation.RotationDefinition.model_validate(data)


def _cursor(item_id: str | None) -> rotation.RotationState:
    return rotation.RotationState(cursor_item_id=item_id)


@pytest.mark.parametrize(
    ("kind", "value"),
    [
        (ItemId, "a"),
        (ItemId, "0_-" + "a" * 37),
        (Label, "x" * 200),
        (Text, "x" * 2000),
        (Clock, "00:00"),
        (Clock, "23:59"),
    ],
)
def test_a_shared_type_accepts(kind: Any, value: str) -> None:
    assert TypeAdapter(kind).validate_python(value) == value


@pytest.mark.parametrize(
    ("kind", "value"),
    [
        (ItemId, ""),
        (ItemId, "a" * 41),
        (ItemId, "-a"),
        (ItemId, "A"),
        (ItemId, "a\n"),
        (ItemRef, "a b"),
        (Label, " \t "),
        (Label, "x" * 201),
        (Label, "a\0b"),
        (Label, 3),
        (Text, ""),
        (Text, "x" * 2001),
        (Text, "\0"),
        (Clock, "24:00"),
        (Clock, "23:60"),
        (Clock, "9:00"),
        (Clock, "09:00:00"),
    ],
)
def test_a_shared_type_refuses(kind: Any, value: Any) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(kind).validate_python(value)


def test_a_label_is_trimmed_and_text_is_kept_as_sent() -> None:
    assert TypeAdapter(Label).validate_python(f"  {'x' * 200}  ") == "x" * 200
    assert TypeAdapter(Text).validate_python(" kept ") == " kept "


def test_item_ids_are_unique_across_nested_lists() -> None:
    class Leaf(Strict):
        id: ItemId

    class Group(Strict):
        id: ItemId
        items: Entries[Leaf]

    class Nested(Definition):
        groups: Entries[Group]

    data = {
        "groups": [
            {"id": "one", "items": [{"id": "leaf"}]},
            {"id": "two", "items": [{"id": "one"}]},
        ]
    }
    with pytest.raises(ValidationError) as caught:
        Nested.model_validate(data)
    assert [(e["type"], e["loc"]) for e in caught.value.errors()] == [
        ("duplicate_id", ("groups", 1, "items", 0, "id"))
    ]


def test_an_id_can_be_used_again_in_the_next_definition() -> None:
    assert _rotation("a") == _rotation("a")
    with pytest.raises(ValidationError):
        _rotation("a", "a")
    assert _rotation("a").items[0].id == "a"
    assert definitions.MAX_ENTRIES == 200


def test_a_list_holds_at_most_200_entries() -> None:
    assert len(_rotation(*[f"i{n}" for n in range(200)]).items) == 200
    with pytest.raises(ValidationError):
        _rotation(*[f"i{n}" for n in range(201)])


def test_a_new_rotation_starts_at_its_first_item_even_if_unavailable() -> None:
    assert rotation.initial_state(_rotation("a", "b", unavailable="a")) == _cursor("a")
    assert rotation.initial_state(_rotation()) == _cursor(None)


@pytest.mark.parametrize(
    ("old", "cursor", "new", "expected"),
    [
        ("a b c", "b", "a b c", "b"),
        ("a b c", "b", "c b a", "b"),  # moved
        ("a b c", "b", "a b c d", "b"),
        ("a b c", "b", "a c", "c"),  # removed: the next one
        ("a b c d", "b", "a d", "d"),  # the next one went too
        ("a b c", "c", "a b", "a"),  # wraps
        ("a b c d", "c", "b a", "a"),  # old order, not new
        ("a b", "a", "x b", "b"),
        ("a b", "a", "x y", "x"),  # nothing old is left
        ("a b", "a", "", None),
        ("", None, "a b", "a"),
        ("", None, "", None),
    ],
)
def test_an_edit_moves_the_cursor(
    old: str, cursor: str | None, new: str, expected: str | None
) -> None:
    state = rotation.adjust_state(
        _rotation(*old.split()), _rotation(*new.split()), _cursor(cursor)
    )
    assert state == _cursor(expected)


@pytest.mark.parametrize(
    ("cursor", "unavailable", "expected"),
    [
        ("a", "", "a"),
        ("b", "b", "c"),
        ("c", "c", "a"),
        ("b", "b c a", None),
    ],
)
def test_next_is_the_first_available_item_from_the_cursor(
    cursor: str, unavailable: str, expected: str | None
) -> None:
    definition = _rotation("a", "b", "c", unavailable=unavailable)
    assert rotation.next_item_id(definition, _cursor(cursor)) == expected


def test_an_empty_rotation_has_no_next_item() -> None:
    assert rotation.next_item_id(_rotation(), _cursor(None)) is None


def test_a_state_fits_only_its_own_items() -> None:
    assert rotation.fits(_rotation("a"), _cursor("a"))
    assert rotation.fits(_rotation(), _cursor(None))
    assert not rotation.fits(_rotation("a"), _cursor("b"))
    assert not rotation.fits(_rotation("a"), _cursor(None))
    assert not rotation.fits(_rotation(), _cursor("a"))


@pytest.mark.parametrize(
    ("ids", "unavailable", "cursor", "new", "done", "moved", "wrapped"),
    [
        ("abc", "", "a", "b", "a", True, False),
        ("abc", "", "b", "c", "b", True, False),
        ("abc", "", "c", "a", "c", True, True),
        ("abc", "b", "b", "b", "c", False, False),
        # The next item is found by wrapping, but the cursor doesn't move.
        ("abc", "c", "c", "c", "a", False, False),
        ("abc", "b", "a", "b", "a", True, False),
        ("a", "", "a", "a", "a", False, True),
    ],
)
def test_advance(
    ids: str,
    unavailable: str,
    cursor: str,
    new: str,
    done: str,
    moved: bool,
    wrapped: bool,
) -> None:
    definition = _rotation(*ids, unavailable=unavailable)
    state = _cursor(cursor)
    after, result = rotation.advance(definition, state)
    assert after == _cursor(new)
    assert result == rotation.Advanced(
        done_item_id=done, cursor_moved=moved, wrapped=wrapped
    )
    assert state == _cursor(cursor)


@pytest.mark.parametrize(
    ("ids", "unavailable", "cursor", "new", "wrapped"),
    [
        ("abc", "", "b", "c", False),
        ("abc", "b", "b", "c", False),
        ("abc", "c", "b", "c", False),
        ("abc", "", "c", "a", True),
        ("abc", "a b c", "a", "b", False),
        ("a", "", "a", "a", True),
        ("a", "a", "a", "a", True),
    ],
)
def test_skip(ids: str, unavailable: str, cursor: str, new: str, wrapped: bool) -> None:
    definition = _rotation(*ids, unavailable=unavailable)
    after, result = rotation.skip(definition, _cursor(cursor))
    assert after == _cursor(new)
    assert result == rotation.Skipped(skipped_item_id=cursor, wrapped=wrapped)


@pytest.mark.parametrize(
    ("action", "ids", "cursor", "code"),
    [
        (rotation.advance, "", None, "rotation_empty"),
        (rotation.skip, "", None, "rotation_empty"),
        (rotation.advance, "ab", "a", "no_available_item"),
    ],
)
def test_a_refused_rotation_action(
    action: Any, ids: str, cursor: str | None, code: str
) -> None:
    definition = _rotation(*ids, unavailable="a b")
    with pytest.raises(SystemsError) as refused:
        action(definition, _cursor(cursor))
    assert (refused.value.status, refused.value.code) == (409, code)


def _node(item_id: str, *items: dict) -> dict:
    return {"id": item_id, "label": f"Item {item_id}", "items": list(items)}


def _waterfall(*items: dict) -> waterfall.WaterfallDefinition:
    data = {"kind": "waterfall", "schema_version": 1, "items": list(items)}
    return waterfall.WaterfallDefinition.model_validate(data)


def test_a_waterfall_nests_two_levels_below_the_top_list() -> None:
    made = _waterfall(_node("a", _node("b", _node("c"))), _node("d"))
    assert made.items[0].items[0].items[0].id == "c"
    assert made.items[0].items[0].items[0].items == []
    assert _waterfall().items == []


def test_a_waterfall_has_no_state_and_nothing_derived() -> None:
    old, new = _waterfall(_node("a")), _waterfall(_node("b"))
    state = waterfall.initial_state(old)
    assert state.model_dump() == {}
    assert waterfall.fits(old, state)
    assert waterfall.adjust_state(old, new, state) == state
    assert waterfall.derived(old, state) == {}
