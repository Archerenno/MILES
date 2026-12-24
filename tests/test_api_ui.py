"""Tests for serving the built UI, its fallback and the "UI not built" page."""

import mimetypes
import os
import re
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import BASE_URL, SRC
from miles.api import create_app, ui
from miles.config import Settings

REPO_ROOT = SRC.parent
REAL_DEFAULT_UI_DIR = ui.default_ui_dir  # Taken before conftest replaces it.

INDEX = '<!doctype html><div id="fake-index"></div>'
SCRIPT = "console.log('fake');"
SECRET = "secret-outside-the-build"
IMMUTABLE = "public, max-age=31536000, immutable"
NOT_FOUND = {"detail": "Not Found"}


@pytest.fixture
def ui_dir(tmp_path: Path) -> Path:
    """A fake build, with a file next to it that must never be served."""
    dist = tmp_path / "dist"
    files = {
        "index.html": INDEX,
        "assets/app-abc123.js": SCRIPT,
        "assets/app-abc123.css": "body {}",
        "assets/font-abc123.woff2": "fake font",
        "robots.txt": "fake robots",
        "api/thing.json": '{"from": "the build"}',
    }
    for name, content in files.items():
        path = dist / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode())
    (tmp_path / "secret.txt").write_text(SECRET, encoding="utf-8")
    return dist


@pytest.fixture
def ui_client(settings: Settings, ui_dir: Path) -> Iterator[TestClient]:
    """A started app that serves the fake build."""
    with TestClient(create_app(settings, ui_dir=ui_dir), base_url=BASE_URL) as client:
        yield client


@pytest.fixture(params=["built", "not built"])
def either_client(request: pytest.FixtureRequest) -> TestClient:
    """The started app, once with the fake build and once with none."""
    return request.getfixturevalue(
        "ui_client" if request.param == "built" else "client"
    )


def _assert_index(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert response.text == INDEX
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.headers["cache-control"] == "no-cache"


def _assert_not_built(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 503
    assert response.text == ui.NOT_BUILT_PAGE
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.headers["cache-control"] == "no-store"


# Built


@pytest.mark.parametrize(
    "path", ["/", "/index.html", "/some/section", "/some/section/", "/assets"]
)
def test_index_is_served_for_the_root_and_client_routes(
    ui_client: TestClient, path: str
) -> None:
    _assert_index(ui_client, path)


@pytest.mark.parametrize(
    ("name", "content_type"),
    [
        ("app-abc123.js", "text/javascript; charset=utf-8"),
        ("app-abc123.css", "text/css; charset=utf-8"),
        ("font-abc123.woff2", "font/woff2"),
    ],
)
def test_assets_are_served_as_themselves_and_cached(
    ui_client: TestClient, ui_dir: Path, name: str, content_type: str
) -> None:
    response = ui_client.get(f"/assets/{name}")
    assert response.status_code == 200
    assert response.content == (ui_dir / "assets" / name).read_bytes()
    assert response.headers["content-type"] == content_type
    assert response.headers["cache-control"] == IMMUTABLE


def test_a_file_outside_assets_is_served_but_not_cached(ui_client: TestClient) -> None:
    response = ui_client.get("/robots.txt")
    assert response.status_code == 200
    assert response.text == "fake robots"
    assert response.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/assets/missing.js", "/assets/"])
def test_a_missing_asset_is_a_404(ui_client: TestClient, path: str) -> None:
    response = ui_client.get(path)
    assert response.status_code == 404
    assert response.json() == NOT_FOUND


@pytest.mark.parametrize("path", ["/", "/assets/app-abc123.js"])
def test_head_matches_get_without_a_body(ui_client: TestClient, path: str) -> None:
    get, head = ui_client.get(path), ui_client.head(path)
    assert head.status_code == 200
    assert head.content == b""
    for header in ("content-type", "content-length", "cache-control"):
        assert head.headers[header] == get.headers[header]


def test_content_types_do_not_depend_on_the_system(
    ui_client: TestClient, ui_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mimetypes, "guess_type", lambda name: ("text/plain", None))
    response = ui_client.get("/assets/app-abc123.js")
    assert response.headers["content-type"] == "text/javascript; charset=utf-8"

    (ui_dir / "data.zzz").write_bytes(b"fake")
    monkeypatch.setattr(mimetypes, "guess_type", lambda name: (None, None))
    response = ui_client.get("/data.zzz")
    assert response.headers["content-type"] == "application/octet-stream"


# Not built


def test_a_missing_build_shows_the_not_built_page(client: TestClient) -> None:
    assert client.get("/api/health").status_code == 200
    for path in ("/", "/some/section", "/assets/app.js"):
        _assert_not_built(client, path)
    head = client.head("/")
    assert head.status_code == 503
    assert head.content == b""


@pytest.mark.parametrize("kind", ["empty folder", "no index", "file"])
def test_an_unusable_ui_dir_counts_as_not_built(
    settings: Settings, tmp_path: Path, kind: str
) -> None:
    broken = tmp_path / "broken"
    if kind == "file":
        broken.write_text("not a folder", encoding="utf-8")
    else:
        broken.mkdir()
    if kind == "no index":
        (broken / "assets").mkdir()
        (broken / "assets" / "app.js").write_text(SCRIPT, encoding="utf-8")
    with TestClient(create_app(settings, ui_dir=broken), base_url=BASE_URL) as client:
        _assert_not_built(client, "/")
        assert client.get("/api/health").status_code == 200


def test_building_needs_no_restart(settings: Settings, tmp_path: Path) -> None:
    dist = tmp_path / "later"
    with TestClient(create_app(settings, ui_dir=dist), base_url=BASE_URL) as client:
        _assert_not_built(client, "/")
        dist.mkdir()
        (dist / "index.html").write_text(INDEX, encoding="utf-8")
        _assert_index(client, "/")
        (dist / "index.html").unlink()
        _assert_not_built(client, "/")


def test_the_not_built_page_says_what_to_do() -> None:
    assert "MILES" in ui.NOT_BUILT_PAGE
    assert "<code>npm run build</code>" in ui.NOT_BUILT_PAGE
    assert "reload" in ui.NOT_BUILT_PAGE


def test_the_not_built_page_fetches_nothing() -> None:
    references = "<script <link <img src= href= url( @import http: https:".split()
    assert [text for text in references if text in ui.NOT_BUILT_PAGE] == []


def test_the_not_built_page_uses_only_the_design_colours() -> None:
    styles = (REPO_ROOT / "frontend" / "src" / "styles.css").read_text(encoding="utf-8")
    colours = set(re.findall(r"#[0-9a-fA-F]{3,8}\b", ui.NOT_BUILT_PAGE))
    assert colours
    assert colours <= set(re.findall(r"#[0-9a-fA-F]{3,8}\b", styles))


# The API keeps its addresses, built or not


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("GET", "/api/no-such-route", 404),
        ("GET", "/api/health/extra", 404),
        ("GET", "/api", 404),
        ("GET", "/api/", 404),
        ("GET", "/api/thing.json", 404),  # Exists in the fake build.
        ("POST", "/api/no-such-route", 404),
        ("POST", "/api/health", 405),
        ("HEAD", "/api/health", 405),
        ("POST", "/some/section", 404),
    ],
)
def test_answers_the_ui_must_not_change(
    either_client: TestClient, method: str, path: str, status: int
) -> None:
    response = either_client.request(method, path)
    assert response.status_code == status
    assert response.headers["content-type"] == "application/json"
    if status == 404:
        assert response.json() == NOT_FOUND


def test_a_path_that_only_starts_like_api_belongs_to_the_ui(
    ui_client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    _assert_index(ui_client, "/apiary")
    with TestClient(
        create_app(settings, ui_dir=tmp_path / "missing"), base_url=BASE_URL
    ) as client:
        _assert_not_built(client, "/apiary")


def test_the_api_docs_addresses_belong_to_the_ui(
    ui_client: TestClient, client: TestClient
) -> None:
    for path in ("/docs", "/redoc"):
        _assert_index(ui_client, path)
        _assert_not_built(client, path)
    for either in (ui_client, client):
        schema = either.get("/openapi.json")
        assert schema.status_code == 200
        paths = list(schema.json()["paths"])
        assert "/api/health" in paths
        assert [path for path in paths if not path.startswith("/api/")] == []


# Path safety


@pytest.mark.parametrize("name", ["index.html", "assets/app-abc123.js"])
def test_resolve_finds_files_in_the_build(ui_dir: Path, name: str) -> None:
    assert ui.resolve_ui_file(ui_dir, name) == Path(os.path.realpath(ui_dir / name))


@pytest.mark.parametrize(
    "ui_path",
    [
        "",
        "../secret.txt",
        "assets/../../secret.txt",
        "..\\secret.txt",
        "assets\\app-abc123.js",
        "C:/Windows/win.ini",
        "C:secret.txt",
        "\\\\host\\share\\x",
        "/etc/passwd",
        "assets//app-abc123.js",
        "./index.html",
        "index.html\0",
        "assets",
        "missing.txt",
    ],
)
def test_resolve_refuses_everything_else(ui_dir: Path, ui_path: str) -> None:
    assert ui.resolve_ui_file(ui_dir, ui_path) is None


def test_resolve_refuses_an_absolute_path(ui_dir: Path, tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    assert secret.is_file()
    assert ui.resolve_ui_file(ui_dir, secret.as_posix()) is None


@pytest.mark.parametrize("ui_path", ["..\\secret.txt", "\\\\host\\share\\x", "C:/x"])
def test_refused_paths_are_never_looked_up(
    ui_dir: Path, monkeypatch: pytest.MonkeyPatch, ui_path: str
) -> None:
    def refuse(path: object) -> str:
        pytest.fail(f"looked up {path}")

    monkeypatch.setattr(ui.os.path, "realpath", refuse)
    assert ui.resolve_ui_file(ui_dir, ui_path) is None


@pytest.mark.parametrize(
    "path",
    [
        "/%2e%2e/secret.txt",
        "/..%2fsecret.txt",
        "/..%5csecret.txt",
        "/%2e%2e%5csecret.txt",
        "/assets/..%2f..%2fsecret.txt",
        "/assets/..%5c..%5csecret.txt",
        "absolute",
    ],
)
def test_no_request_escapes_the_build(
    ui_client: TestClient, tmp_path: Path, path: str
) -> None:
    if path == "absolute":
        path = f"/{(tmp_path / 'secret.txt').as_posix()}"
    response = ui_client.get(path)
    assert SECRET not in response.text
    if path.startswith("/assets/"):
        assert response.status_code == 404
    else:
        assert response.text == INDEX


@pytest.mark.parametrize("name", ["link.txt", "index.html"])
def test_a_symlink_out_of_the_build_is_not_served(
    ui_client: TestClient, ui_dir: Path, tmp_path: Path, name: str
) -> None:
    link = ui_dir / name
    link.unlink(missing_ok=True)
    try:
        link.symlink_to(tmp_path / "secret.txt")
    except OSError:
        pytest.skip("creating symlinks needs a privilege on Windows")
    assert ui.resolve_ui_file(ui_dir, name) is None
    assert SECRET not in ui_client.get(f"/{name}").text


def test_a_linked_folder_out_of_the_build_is_not_served(
    ui_client: TestClient, ui_dir: Path, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text(SECRET, encoding="utf-8")
    link = ui_dir / "linked"
    if sys.platform == "win32":
        import _winapi

        # Unlike a symlink, a junction needs no privilege.
        _winapi.CreateJunction(str(outside), str(link))
    else:
        link.symlink_to(outside, target_is_directory=True)
    assert (link / "secret.txt").is_file()
    assert ui.resolve_ui_file(ui_dir, "linked/secret.txt") is None
    _assert_index(ui_client, "/linked/secret.txt")


# Factory


def test_the_default_folder_is_used_without_ui_dir(
    settings: Settings, ui_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ui, "default_ui_dir", lambda: ui_dir)
    with TestClient(create_app(settings), base_url=BASE_URL) as client:
        _assert_index(client, "/")


def test_the_default_folder_is_the_frontend_build() -> None:
    assert REAL_DEFAULT_UI_DIR() == REPO_ROOT / "frontend" / "dist"


def test_a_missing_ui_dir_is_not_created(settings: Settings, tmp_path: Path) -> None:
    create_app(settings, ui_dir=tmp_path / "missing")
    assert list(tmp_path.iterdir()) == []
