"""The error ``miles.activity`` raises when it refuses a value."""


class InvalidEntry(ValueError):
    """A value the activity history doesn't accept.

    The message is fixed text that names the field and the rule. It never holds
    the value, which can be the owner's private words.
    """
