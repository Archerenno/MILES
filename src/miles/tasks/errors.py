"""The one error type that task rules raise."""


class TaskError(Exception):
    """A task request that can't be carried out.

    ``status`` is the HTTP status, ``code`` a snake_case name for the case and
    ``detail`` one fixed sentence, which never quotes a value the owner typed.
    ``miles.api`` turns it into the MILES error body.
    """

    def __init__(self, status: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
