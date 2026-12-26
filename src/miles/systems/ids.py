"""The stable identity of a stored thing."""

from uuid import uuid4


def new_uid() -> str:
    """A new ``uid``: 32 lower-case hex characters from a random UUID."""
    return uuid4().hex
