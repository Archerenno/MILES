"""The kinds of primitive, and what differs between them.

A new kind is its own module, an entry in :data:`KINDS` and a member of
:data:`AnyDefinition`. It needs no table.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any

from pydantic import Field

from miles.systems import rotation, waterfall
from miles.systems.definitions import Definition, Strict

AnyDefinition = Annotated[
    rotation.RotationDefinition | waterfall.WaterfallDefinition,
    Field(discriminator="kind"),
]
"""The tagged union of every kind's definition, told apart by ``kind``."""


@dataclass(frozen=True)
class Kind:
    """One kind's schemas and pure hooks.

    ``adjust_state`` takes the old definition, the new one and the old state. It
    may refuse the edit by raising ``SystemsError``.
    """

    definition: type[Definition]
    state: type[Strict]
    initial_state: Callable[[Any], Strict]
    fits: Callable[[Any, Any], bool]
    """Whether a stored state belongs to a stored definition."""
    adjust_state: Callable[[Any, Any, Any], Strict]
    derived: Callable[[Any, Any], dict[str, Any]]
    """Values computed on each read and never stored."""


KINDS: dict[str, Kind] = {
    "rotation": Kind(
        definition=rotation.RotationDefinition,
        state=rotation.RotationState,
        initial_state=rotation.initial_state,
        fits=rotation.fits,
        adjust_state=rotation.adjust_state,
        derived=rotation.derived,
    ),
    "waterfall": Kind(
        definition=waterfall.WaterfallDefinition,
        state=waterfall.WaterfallState,
        initial_state=waterfall.initial_state,
        fits=waterfall.fits,
        adjust_state=waterfall.adjust_state,
        derived=waterfall.derived,
    ),
}
