"""Tests for ``GET /api/health`` and the API's defaults around it."""

import tomllib
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from conftest import BASE_URL, head_revision, write_revision
from miles.config import Settings

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_health_reports_the_running_miles(
    client: TestClient, settings: Settings
) -> None:
    with (REPO_ROOT / "pyproject.toml").open("rb") as f:
        project_version = tomllib.load(f)["project"]["version"]
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {
        "status": "ok",
        "name": "MILES",
        "version": project_version,
        "db_revision": head_revision(settings),
    }


def test_db_revision_follows_the_database(
    app: FastAPI, settings: Settings, migrations_copy: Path
) -> None:
    create_table = 'op.create_table("test_table", sa.Column("id", sa.Integer))'
    write_revision(migrations_copy, "made_up", head_revision(settings), create_table)
    with TestClient(app, base_url=BASE_URL) as client:
        assert client.get("/api/health").json()["db_revision"] == "made_up"


def test_health_is_503_when_the_database_has_no_revision(
    client: TestClient, engine: Engine
) -> None:
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM alembic_version"))
    response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json() == {"detail": "The database is not migrated."}


@pytest.mark.parametrize("path", ["/api/no-such-route", "/api/health/extra"])
def test_unknown_api_path_is_a_json_404(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"detail": "Not Found"}


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/docs/oauth2-redirect"])
def test_api_docs_pages_are_off(client: TestClient, path: str) -> None:
    # With no build, an address the API doesn't own gets the "UI not built" page.
    response = client.get(path)
    assert response.status_code == 503
    for word in ("swagger", "redoc", "openapi.json"):
        assert word not in response.text.lower()


def test_the_api_schema_is_still_served(client: TestClient) -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert "/api/health" in response.json()["paths"]
