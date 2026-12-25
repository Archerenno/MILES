"""Tests for the error type that task rules raise."""

import pytest

from miles.tasks.errors import TaskError


def test_task_error_carries_status_code_and_detail() -> None:
    detail = "The synthetic order is out of date."
    with pytest.raises(TaskError) as excinfo:
        raise TaskError(409, "stale_order", detail)
    error = excinfo.value
    assert isinstance(error, Exception)
    assert (error.status, error.code, error.detail) == (409, "stale_order", detail)
    assert str(error) == detail
    assert error.args == (detail,)
