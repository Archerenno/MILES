"""The ``rotation`` kind: items that take turns.

Every function is pure: the same definition and state give the same result.
State names items by id, never by position.
"""

from typing import Literal

from miles.systems.definitions import (
    Definition,
    Entries,
    ItemId,
    ItemRef,
    Label,
    SchemaVersion,
    Strict,
)


class RotationItem(Strict):
    id: ItemId
    label: Label
    available: bool


class RotationDefinition(Definition):
    kind: Literal["rotation"]
    schema_version: SchemaVersion
    items: Entries[RotationItem]


class RotationState(Strict):
    cursor_item_id: ItemRef | None
    """The item whose turn it is. ``None`` only when there are no items."""


def initial_state(definition: RotationDefinition) -> RotationState:
    first = definition.items[0].id if definition.items else None
    return RotationState(cursor_item_id=first)


def fits(definition: RotationDefinition, state: RotationState) -> bool:
    """Whether the state belongs to the definition."""
    if not definition.items:
        return state.cursor_item_id is None
    return any(item.id == state.cursor_item_id for item in definition.items)


def adjust_state(
    old: RotationDefinition, new: RotationDefinition, state: RotationState
) -> RotationState:
    """The state after ``old`` is edited into ``new``.

    The cursor stays on its item wherever that moved. If the item was removed,
    the cursor goes to the first item that followed it and still exists,
    wrapping. With no such item, it goes to the new first item, if any.
    """
    kept = {item.id for item in new.items}
    order = [item.id for item in old.items]
    if state.cursor_item_id is not None:
        start = order.index(state.cursor_item_id)
        for item_id in order[start:] + order[:start]:
            if item_id in kept:
                return RotationState(cursor_item_id=item_id)
    return initial_state(new)


def next_item_id(definition: RotationDefinition, state: RotationState) -> str | None:
    """The first available item from the cursor on, wrapping once."""
    items = definition.items
    start = next(
        (i for i, item in enumerate(items) if item.id == state.cursor_item_id), 0
    )
    for item in items[start:] + items[:start]:
        if item.available:
            return item.id
    return None


def derived(
    definition: RotationDefinition, state: RotationState
) -> dict[str, str | None]:
    return {"next_item_id": next_item_id(definition, state)}
