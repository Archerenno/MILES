"""The errors ``miles.timer`` raises. None holds a time or a value."""

CODE_NOT_RUNNING = "timer_not_running"
CODE_ALREADY_RUNNING = "timer_already_running"
CODE_ALREADY_PAUSED = "timer_already_paused"
CODE_NOT_PAUSED = "timer_not_paused"
CODE_NEEDS_FIX = "timer_needs_fix"
CODE_NOT_FLAGGED = "timer_not_flagged"


class TimerRefused(Exception):
    """The action isn't allowed in the timer's state. ``code`` says why."""

    def __init__(self, code: str) -> None:
        super().__init__(f"the timer refused the action: {code}")
        self.code = code


class InvalidTimerValue(ValueError):
    """A pause kind or a number of minutes the timer doesn't accept.

    The message is fixed text that never holds the value.
    """
