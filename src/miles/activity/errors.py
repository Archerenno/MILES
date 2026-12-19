"""The errors ``miles.activity`` raises. None holds an id or a value."""


class InvalidEntry(ValueError):
    """A value the activity history doesn't accept.

    The message is fixed text that names the field and the rule. It never holds
    the value, which can be the owner's private words.
    """


class EntryNotFound(LookupError):
    """There is no entry with the given id."""

    def __init__(self) -> None:
        super().__init__("There is no such activity entry.")


class AlreadyAnswered(Exception):
    """The entry already has a reason or a note, so it can't be given one."""

    def __init__(self) -> None:
        super().__init__("The activity entry already has a reason or a note.")
