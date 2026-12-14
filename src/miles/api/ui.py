"""Serves the built UI for every ``GET`` outside ``/api``.

The UI counts as built when its folder holds an ``index.html``. That is checked
on every request, so building the UI needs a page reload and no restart.
"""

import mimetypes
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from starlette.routing import Match, Route
from starlette.types import Scope

from miles.config import find_repo_root

# Vite's default build.assetsDir. The names in it hold a content hash, so a
# file there never changes.
ASSETS_PREFIX = "assets/"
IMMUTABLE = "public, max-age=31536000, immutable"

# Not left to ``mimetypes``: it reads the Windows registry, where ``.js`` can be
# ``text/plain``, and browsers refuse module scripts with that type.
CONTENT_TYPES = {
    ".html": "text/html",
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".json": "application/json",
    ".map": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
}

# Self-contained, because everything it could link to is in the missing build.
# It repeats the look of the shell in frontend/src/styles.css, with the
# fallback fonts. A test keeps the colours in step.
NOT_BUILT_PAGE = """\
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>MILES: UI not built</title>
    <style>
      :root { color-scheme: dark; }
      * { box-sizing: border-box; }
      body {
        display: flex;
        flex-direction: column;
        gap: 1rem;
        min-height: 100vh;
        margin: 0;
        padding: 1.5rem;
        background: #1a1b1d;
        color: #ecece8;
        font: 1rem/1.5 system-ui, "Segoe UI", sans-serif;
      }
      .wordmark {
        display: flex;
        align-items: center;
        gap: 0.25rem;
        margin: 0;
        padding: 0.8125rem 0.5rem;
        color: #ecece8;
        font: 700 1.125rem/1 Consolas, monospace;
        text-transform: lowercase;
      }
      .wordmark::after {
        content: "";
        width: 0.625rem;
        height: 1.125rem;
        background: #8cc4a0;
      }
      main {
        display: flex;
        flex: 1;
        flex-direction: column;
        gap: 1rem;
        padding: 2.5rem;
        border-radius: 1rem;
        background: #232527;
      }
      h1 {
        margin: 0;
        font-size: clamp(1.5rem, 1rem + 1.6vw, 2.125rem);
        font-weight: 400;
        line-height: 1.25;
      }
      p { margin: 0; color: #a0a3a5; }
      pre {
        max-width: 40rem;
        margin: 0.5rem 0;
        padding: 1rem 1.5rem;
        border-radius: 0.75rem;
        background: #1a1b1d;
        overflow-x: auto;
      }
      pre::before { content: "> "; color: #8cc4a0; }
      pre, code { color: #ecece8; font: 1rem/1.5 Consolas, monospace; }
      .note, .note code { font-size: 0.9375rem; }
    </style>
  </head>
  <body>
    <p class="wordmark">MILES</p>
    <main>
      <h1>The UI isn't built yet</h1>
      <p>MILES is running, but it has no built UI to show. In a terminal,
        from the MILES folder, run:</p>
      <pre><code>npm run build</code></pre>
      <p>Then reload this page. MILES doesn't need a restart.</p>
      <p class="note">On a fresh checkout, run <code>npm run setup</code>
        first.</p>
    </main>
  </body>
</html>
"""


def default_ui_dir() -> Path:
    """``frontend/dist`` in the repo root, whether or not it exists."""
    return find_repo_root() / "frontend" / "dist"


def resolve_ui_file(ui_dir: Path, ui_path: str) -> Path | None:
    """Return the regular file ``ui_path`` names inside ``ui_dir``, else ``None``.

    ``ui_path`` is the decoded request path without its leading slash.
    """
    parts = ui_path.split("/")
    # Refused before any filesystem call: on Windows, only looking up
    # a ``\\host\share`` path already contacts that host.
    if any(part in ("", ".", "..") or set(part) & set("\\:\0") for part in parts):
        return None
    root = Path(os.path.realpath(ui_dir))
    file = Path(os.path.realpath(root.joinpath(*parts)))
    if not file.is_relative_to(root) or not file.is_file():
        return None
    return file


def _content_type(file: Path) -> str | None:
    known = CONTENT_TYPES.get(file.suffix.lower())
    return known or mimetypes.guess_type(file.name)[0]


class _UiRoute(Route):
    """Matches only ``GET`` and ``HEAD`` outside ``/api``.

    A plain catch-all would change the API's own 404 and 405 answers.
    """

    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        if scope["type"] != "http" or scope["method"] not in ("GET", "HEAD"):
            return Match.NONE, {}
        path = scope["path"]
        if path == "/api" or path.startswith("/api/"):
            return Match.NONE, {}
        return super().matches(scope)


def add_ui_route(app: FastAPI, ui_dir: Path) -> None:
    """Serve the built UI in ``ui_dir`` for every ``GET`` outside ``/api``."""

    def serve_ui(request: Request) -> Response:
        index = resolve_ui_file(ui_dir, "index.html")
        if index is None:
            return HTMLResponse(
                NOT_BUILT_PAGE, status_code=503, headers={"Cache-Control": "no-store"}
            )
        ui_path = request.path_params["ui_path"]
        in_assets = ui_path.startswith(ASSETS_PREFIX)
        file = resolve_ui_file(ui_dir, ui_path)
        if file is None and in_assets:
            # An old tab asking for a file of an earlier build. HTML in place of
            # a script would only confuse the browser.
            raise HTTPException(status_code=404)
        file = file or index
        return FileResponse(
            file,
            media_type=_content_type(file),
            headers={"Cache-Control": IMMUTABLE if in_assets else "no-cache"},
        )

    app.router.routes.append(
        _UiRoute(
            "/{ui_path:path}",
            serve_ui,
            methods=["GET", "HEAD"],
            include_in_schema=False,
        )
    )
