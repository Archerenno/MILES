"""Routes that were removed (#439) answer 404."""

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize("method", ["GET", "POST", "PATCH", "DELETE"])
@pytest.mark.parametrize("path", ["/api/days-off", "/api/days-off/remove"])
def test_the_days_off_routes_are_gone(
    client: TestClient, method: str, path: str
) -> None:
    assert client.request(method, path).status_code == 404
