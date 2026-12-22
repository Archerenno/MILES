"""The request session never commits by itself (synthetic data only)."""

import pytest
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from conftest import BASE_URL
from miles.api.deps import SessionDep
from miles.db.systems import System


def _add_system(session: Session) -> None:
    session.add(System(uid="sys-synthetic", name="Synthetic system"))
    session.flush()


@pytest.fixture
def session_app(app: FastAPI) -> FastAPI:
    router = APIRouter(prefix="/api/test-session")

    @router.post("/no-commit")
    def no_commit(session: SessionDep) -> dict[str, bool]:
        _add_system(session)
        return {"ok": True}

    @router.post("/http-error")
    def http_error(session: SessionDep) -> None:
        _add_system(session)
        raise HTTPException(status_code=409, detail="synthetic")

    @router.post("/crash")
    def crash(session: SessionDep) -> None:
        _add_system(session)
        raise RuntimeError("synthetic")

    @router.post("/commit")
    def commit(session: SessionDep) -> dict[str, bool]:
        _add_system(session)
        session.commit()
        return {"ok": True}

    app.include_router(router)
    return app


def _systems(app: FastAPI) -> list[System]:
    with Session(app.state.engine) as session:
        return list(session.exec(select(System)).all())


@pytest.mark.parametrize(
    ("path", "status"),
    [("no-commit", 200), ("http-error", 409), ("crash", 500)],
)
def test_request_session_does_not_commit(
    session_app: FastAPI, path: str, status: int
) -> None:
    with TestClient(
        session_app, base_url=BASE_URL, raise_server_exceptions=False
    ) as client:
        response = client.post(f"/api/test-session/{path}")
        assert response.status_code == status
        assert _systems(session_app) == []
        assert session_app.state.engine.pool.checkedout() == 0


def test_explicit_commit_is_kept(session_app: FastAPI) -> None:
    # Shows the routes really write, so the test above can't pass by accident.
    with TestClient(session_app, base_url=BASE_URL) as client:
        response = client.post("/api/test-session/commit")
        assert response.status_code == 200
        assert [s.uid for s in _systems(session_app)] == ["sys-synthetic"]
        assert session_app.state.engine.pool.checkedout() == 0
