"""The rules every primitive's definition and state share.

A definition is checked wholly by its pydantic model, so each broken rule is an
error with its own ``loc``. Types are strict and unknown fields are refused at
every level. Every text here is fixed and quotes no value.
"""

from contextvars import ContextVar
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    ModelWrapValidatorHandler,
    StringConstraints,
    model_validator,
)
from pydantic_core import PydanticCustomError

MAX_ENTRIES = 200
"""The most entries a list in a definition holds."""

# The item ids met so far in the definition being validated.
_SEEN_IDS: ContextVar[set[str] | None] = ContextVar("seen_item_ids", default=None)


class Strict(BaseModel):
    """The base of every part of a definition or a state."""

    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class Definition(Strict):
    """The base of a kind's definition. Item ids are unique across all of it.

    A kind adds ``kind`` (a ``Literal``, the union's tag) and ``schema_version``.
    No field may be named like the tag, or error paths can't be worked out.
    """

    @model_validator(mode="wrap")
    @classmethod
    def _unique_item_ids(cls, data: object, handler: ModelWrapValidatorHandler):
        token = _SEEN_IDS.set(set())
        try:
            return handler(data)
        finally:
            _SEEN_IDS.reset(token)


def _first_use(item_id: str) -> str:
    seen = _SEEN_IDS.get()
    if seen is not None:
        if item_id in seen:
            raise PydanticCustomError("duplicate_id", "This id is used twice.")
        seen.add(item_id)
    return item_id


def _whole_text(value: str) -> str:
    # SQLite's length() stops at NUL. Pydantic itself refuses half a surrogate pair.
    if "\0" in value:
        raise PydanticCustomError(
            "broken_character", "The text holds a broken character."
        )
    return value


ITEM_ID_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,39}$"

ItemId = Annotated[
    str, StringConstraints(pattern=ITEM_ID_PATTERN), AfterValidator(_first_use)
]
"""An item's identity, where the item is defined. Use it once per item."""

ItemRef = Annotated[str, StringConstraints(pattern=ITEM_ID_PATTERN)]
"""The id of an item defined elsewhere."""

Label = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    AfterValidator(_whole_text),
]
Text = Annotated[
    str,
    StringConstraints(min_length=1, max_length=2000),
    AfterValidator(_whole_text),
]
Clock = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
"""A local wall-clock time, ``HH:MM``. Never evaluated here."""

SchemaVersion = Annotated[int, Field(ge=1, le=1)]
"""Only version 1 exists. ``Literal[1]`` would also accept ``true`` and ``1.0``."""

type Entries[T] = Annotated[list[T], Field(max_length=MAX_ENTRIES)]
