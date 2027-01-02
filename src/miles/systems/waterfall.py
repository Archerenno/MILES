"""The ``waterfall`` kind: nested lists in priority order, top first.

A definition only: it has no state and computes nothing.
"""

from typing import Annotated, Any, Literal

from pydantic import Field

from miles.systems.definitions import (
    Definition,
    Entries,
    ItemId,
    Label,
    SchemaVersion,
    Strict,
)


class WaterfallLeaf(Strict):
    """An item two levels below the top list, the deepest there is."""

    id: ItemId
    label: Label
    items: Annotated[list[Any], Field(max_length=0)]
    """Always empty: lists can't nest any deeper."""


class WaterfallSubItem(Strict):
    id: ItemId
    label: Label
    items: Entries[WaterfallLeaf]


class WaterfallItem(Strict):
    id: ItemId
    label: Label
    items: Entries[WaterfallSubItem]


class WaterfallDefinition(Definition):
    kind: Literal["waterfall"]
    schema_version: SchemaVersion
    items: Entries[WaterfallItem]


class WaterfallState(Strict):
    """Nothing: a waterfall has no state."""


def initial_state(definition: WaterfallDefinition) -> WaterfallState:
    return WaterfallState()


def fits(definition: WaterfallDefinition, state: WaterfallState) -> bool:
    return True


def adjust_state(
    old: WaterfallDefinition, new: WaterfallDefinition, state: WaterfallState
) -> WaterfallState:
    return state


def derived(definition: WaterfallDefinition, state: WaterfallState) -> dict[str, Any]:
    return {}
