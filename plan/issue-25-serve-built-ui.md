# T6: Serve the built UI from `frontend/dist` with SPA fallback and a "UI not built" page

Issue: #25. Epic: #19 (ML-01 core platform), task T6. Depends on #24 (merged as PR #79).
Scope: `plan/epics/issue-2-core-platform/scope.md` §3.6, §4 (Robust startup), §6 hazards 10 and 26.

## Problem statement

The backend (`miles.api`) answers only under `/api`. The UI runs only through Vite's dev server, so the desktop window (T8) and a plain browser tab on the backend's port have nothing to show. This task makes the app from `create_app` serve the Vite build output at `/`, return `index.html` for client-side routes so a reload works, and show a clean "UI not built" page when there is no build, without ever answering an `/api` address with HTML.

It adds no way to run a server (T7, #26, in progress on its own branch) and changes nothing in `frontend/`.

## Requirements

### Functional

1. `create_app(settings)` keeps working unchanged. A new keyword-only argument, `create_app(settings, *, ui_dir=None)`, sets the folder the UI is served from. `None` means `<repo root>/frontend/dist`. No new setting and no `.env` key.
2. **Built** means `<ui_dir>/index.html` is a regular file. This is checked on every request, never at build or startup, so building the UI while MILES runs needs only a page reload.
3. When built, for `GET` and `HEAD` outside `/api`:
   1. `/` returns `index.html`.
   2. A path that names a regular file inside `ui_dir` returns that file.
   3. Any other path returns `index.html` with status 200 (the SPA fallback), except 3.4.
   4. A path under `/assets/` that names no file returns FastAPI's JSON 404, not `index.html`.
4. When not built, every `GET` and `HEAD` outside `/api` returns the "UI not built" page with status 503. The app still starts and `/api` works.
5. `/api` and everything under `/api/` never reach the UI code, whatever `ui_dir` holds. Unknown `/api/...` addresses keep FastAPI's JSON 404, and a wrong method on a real API route keeps its 405, for every method, built or not. A file such as `dist/api/thing.json` is never served.
6. FastAPI's own pages (`/docs`, `/redoc`, `/openapi.json`) keep answering as today.
7. No request returns a file from outside `ui_dir`. This covers `..` segments, percent-encoded forms, backslashes, drive letters and UNC paths on Windows, absolute paths, and symlinks that point outside. A path that fails the checks in "Path safety" is never looked up on disk.
8. Content types come from a fixed table in the code for the file types a Vite build holds, so a wrong `.js` entry in the Windows registry can't break the UI.
9. Caching:

   | Answer | `Cache-Control` |
   |---|---|
   | `index.html`, directly or as the fallback, and any file outside `/assets/` | `no-cache` |
   | An existing file under `/assets/` (Vite puts a content hash in these names) | `public, max-age=31536000, immutable` |
   | The "UI not built" page | `no-store` |

10. The "UI not built" page is one self-contained HTML document: inline CSS only, no script, no link, no image, no font file, nothing fetched from anywhere. It names MILES, says the UI isn't built, gives the command `npm run build`, and says to reload afterwards. It follows `docs/design.md` (colours, spacing, one card that fills the window) with system fonts.

### Non-functional

- **Robust startup (scope §4).** Works with no `frontend/` folder, no `frontend/dist`, a `dist` without `index.html`, and a `ui_dir` that is a file. None of these stops startup or raises.
- **No work at import or build time.** Importing `miles.api.ui` reads nothing. `create_app` creates nothing on disk (`test_building_the_app_creates_nothing` still passes).
- **Security.** Requirement 7. The page and the served files add no request to another host.
- **Performance.** One or two `stat` calls per UI request; files are streamed by Starlette's `FileResponse`. No in-memory cache, no compression, no `304` handling (see "Key decisions").
- **Manual steps are fast (hard rule 7).** The page gives the one command to run and says no restart is needed, and requirement 2 makes that true. The page has no controls, so nothing needs the mouse. The command sits in its own block so a double-click or shift-arrow selects exactly it.
- **Accessibility.** The page has `lang="en"`, one `<main>`, one `<h1>`, text of 16px (15px for the note), and the design's colours, which meet 4.5:1 on the card.
- **Look (hard rule 8).** `docs/design.md` says to show the owner a screenshot before settling a new screen's look. Verify takes one of the "UI not built" page and the PR summary shows it to the owner.
- **Tests.** Temp folders and made-up files only. No Node, no frontend build, no real `frontend/dist`. `pyproject.toml` and `uv.lock` unchanged.

## Proposed implementation

### Files to create

| File | Holds |
|---|---|
| `src/miles/api/ui.py` | `default_ui_dir()`, `resolve_ui_file()`, the page constant, the route class and `add_ui_route()` |
| `tests/test_api_ui.py` | The tests below |

### Files to change

| File | Change |
|---|---|
| `src/miles/api/app.py` | The keyword-only `ui_dir` parameter and one call after `include_router`. Nothing else: #26 builds on this file in parallel |
| `src/miles/api/__init__.py` | One docstring bullet (below). `__all__` unchanged |
| `tests/conftest.py` | One line in the autouse `_isolate_miles` fixture (below) and one sentence in the module docstring |

Not changed: `src/miles/config.py`, `.env.example`, `pyproject.toml`, `uv.lock`, `frontend/`, `.github/`, `.claude/`, the root `package.json`.

### Approach

`src/miles/api/app.py` becomes:

```python
def create_app(settings: Settings, *, ui_dir: Path | None = None) -> FastAPI:
    """Build the MILES HTTP app. Nothing is opened until the app starts.

    ``ui_dir`` is the folder the built UI is served from. Leave it out for
    ``frontend/dist`` in the repo root; tests pass a temporary folder.
    """
    ...
    app = FastAPI(title="MILES", version=__version__, lifespan=lifespan)
    app.include_router(api_router)
    # Last, so every API route and FastAPI's own pages are matched first.
    ui.add_ui_route(app, ui.default_ui_dir() if ui_dir is None else ui_dir)
    return app
```

Import the module (`from miles.api import ui`) and call `ui.default_ui_dir()` through it, so the test fixture's patch takes effect.

`src/miles/api/ui.py`, in outline. The executor may rename private helpers, but the three public names and the behaviour are fixed:

```python
ASSETS_PREFIX = "assets/"  # Vite's default build.assetsDir; names there are hashed.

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


def default_ui_dir() -> Path:
    """``frontend/dist`` in the repo root, whether or not it exists."""
    return find_repo_root() / "frontend" / "dist"


def resolve_ui_file(ui_dir: Path, ui_path: str) -> Path | None:
    """Return the regular file ``ui_path`` names inside ``ui_dir``, else ``None``.

    ``ui_path`` is the decoded request path without its leading slash.
    """
    parts = ui_path.split("/")
    if any(part in ("", ".", "..") or set(part) & set("\\:\0") for part in parts):
        return None  # Refused before any filesystem call.
    root = Path(os.path.realpath(ui_dir))
    candidate = Path(os.path.realpath(root.joinpath(*parts)))
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None
    return candidate


class _UiRoute(Route):
    """Matches GET and HEAD outside ``/api``; invisible to everything else."""

    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        if scope["type"] != "http" or scope["method"] not in ("GET", "HEAD"):
            return Match.NONE, {}
        path = scope["path"]
        if path == "/api" or path.startswith("/api/"):
            return Match.NONE, {}
        return super().matches(scope)


def add_ui_route(app: FastAPI, ui_dir: Path) -> None:
    """Serve the built UI in ``ui_dir`` for every GET outside ``/api``."""

    def serve_ui(request: Request) -> Response:
        ui_path = request.path_params["ui_path"]
        index = ui_dir / "index.html"
        if not index.is_file():
            return HTMLResponse(
                NOT_BUILT_PAGE, status_code=503, headers={"Cache-Control": "no-store"}
            )
        in_assets = ui_path.startswith(ASSETS_PREFIX)
        file = resolve_ui_file(ui_dir, ui_path) if ui_path else None
        if file is None:
            if in_assets:
                raise HTTPException(status_code=404)
            file, in_assets = index, False
        return FileResponse(
            file,
            media_type=_content_type(file),
            headers={"Cache-Control": IMMUTABLE if in_assets else "no-cache"},
        )

    route = _UiRoute(
        "/{ui_path:path}", serve_ui, methods=["GET", "HEAD"], include_in_schema=False
    )
    app.router.routes.append(route)
```

- `_content_type(file)` returns `CONTENT_TYPES[file.suffix.lower()]`, else `mimetypes.guess_type(file.name)[0]` (called through the `mimetypes` module so a test can patch it), else `None`, which makes `FileResponse` use `application/octet-stream`. Starlette adds `; charset=utf-8` to `text/*` types itself.
- `serve_ui` is a plain `def`, so its `stat` calls run in the thread pool, as the package convention asks for blocking work.
- `HTTPException` is FastAPI's, so the 404 gets the same JSON body as every other 404.
- `NOT_BUILT_PAGE` is a module-level string holding the document in "The 'UI not built' page" below. Ruff's line limit (88) applies inside it.
- `miles.api.ui` imports only `miles.config` from MILES, which `tests/test_api_imports.py` allows.

A sketch of this design was run against the locked versions (FastAPI 0.165.1, Starlette 1.10.0) on Windows before writing this plan. Every status in the "Route behaviour" table below was observed, including `HEAD`, a `Range` request (206) and the OpenAPI document still listing only `/api/health`.

### Package docstring (`src/miles/api/__init__.py`)

Add one bullet to the conventions list:

```
- The built UI is served by :mod:`miles.api.ui` for every ``GET`` outside
  ``/api``. No feature adds a route outside ``/api``; a path there belongs to
  the frontend's router.
```

### `tests/conftest.py`

In `_isolate_miles`, add:

```python
monkeypatch.setattr(ui, "default_ui_dir", lambda: tmp_path / "frontend" / "dist")
```

with `from miles.api import ui`. No test may read the checkout's real `frontend/dist`: it exists after `npm run check` and is missing on CI, so tests would behave differently in the two places. With the patch, the existing `app` and `client` fixtures always run in the "not built" state. The folder isn't created.

### Tests to write (`tests/test_api_ui.py`)

Fixtures local to the file: `ui_dir` builds a fake build in `tmp_path / "dist"` (`index.html` with a marker string, `assets/app-abc123.js`, `assets/app-abc123.css`, `assets/font-abc123.woff2`, `robots.txt`, and `api/thing.json`), plus `tmp_path / "secret.txt"` outside it. `ui_client` is a started `TestClient(create_app(settings, ui_dir=ui_dir))`.

Built:

1. `/` returns 200, the fake `index.html` body, `text/html; charset=utf-8` and `Cache-Control: no-cache`.
2. `/assets/app-abc123.js` returns its own bytes, `text/javascript; charset=utf-8` and the immutable header. The `.css` and `.woff2` files return `text/css; charset=utf-8` and `font/woff2`.
3. `/robots.txt` (a file outside `assets/`) returns its own bytes with `no-cache`.
4. Parametrised over `/some/section`, `/some/section/`, `/assets` and `/index.html`: 200, the `index.html` body, `no-cache`.
5. `/assets/missing.js` and `/assets/` return 404 with JSON `{"detail": "Not Found"}`.
6. `HEAD /` and `HEAD /assets/app-abc123.js` return 200 with the same `content-type` and `content-length` as `GET` and an empty body.
7. With `mimetypes.guess_type` patched to return `("text/plain", None)`, the `.js` file is still `text/javascript; charset=utf-8`. A file with an unknown suffix (`data.zzz`, patched guess returning `(None, None)`) is `application/octet-stream`.

Not built:

8. With `ui_dir` missing: the app starts, `/api/health` is 200, and `/` is 503, `text/html; charset=utf-8`, `Cache-Control: no-store`, with `MILES` and `npm run build` in the body. `/some/section` and `/assets/app.js` give the same page. `HEAD /` is 503 with an empty body.
9. Parametrised over a `ui_dir` that is an empty folder, a folder with assets but no `index.html`, and a plain file: same answer as test 8 for `/`, and no exception.
10. Requirement 2: one running client, `ui_dir` missing: `/` is 503. Create the folder and `index.html`: `/` is 200. Delete `index.html`: `/` is 503 again.
11. The page is self-contained: `NOT_BUILT_PAGE` contains none of `<script`, `<link`, `<img`, `src=`, `href=`, `url(`, `@import`, `http:`, `https:`.
12. Every `#rrggbb` colour in `NOT_BUILT_PAGE` appears in `frontend/src/styles.css` (read as text from the repo root). This keeps the page in step with the design tokens.

`/api` stays the API's (hazard 26), parametrised over built and not built:

13. `GET /api/no-such-route`, `/api/health/extra`, `/api`, `/api/` and `/api/thing.json` (which exists in the fake build) return 404 with `content-type: application/json` and `{"detail": "Not Found"}`.
14. `POST /api/no-such-route` is a JSON 404, and `POST /api/health` and `HEAD /api/health` are 405. These pin that the UI route changed nothing for other methods.
15. `/apiary` (a name that only starts with `api`) gets the UI answer: `index.html` when built, the 503 page when not.
16. `/docs` and `/openapi.json` return 200, and the OpenAPI `paths` hold only `/api/health`.
17. `POST /some/section` returns a JSON 404, as before this task.

Path safety:

18. `resolve_ui_file` unit test, parametrised: `../secret.txt`, `assets/../../secret.txt`, `..\\secret.txt`, `assets\\app-abc123.js`, `C:/Windows/win.ini`, `C:secret.txt`, `\\\\host\\share\\x`, `/etc/passwd` (leading slash), `assets//app-abc123.js`, `./index.html`, `index.html\0`, the absolute path of `secret.txt` with forward slashes, `assets` (a folder) and `missing.txt` all return `None`. `index.html` and `assets/app-abc123.js` return the file.
19. Refused paths touch no file: with `os.path.realpath` patched in `miles.api.ui` to fail the test, `resolve_ui_file` still returns `None` for `..\\secret.txt`, `\\\\host\\share\\x` and `C:/x`.
20. Over HTTP, parametrised: `/%2e%2e/secret.txt`, `/..%2fsecret.txt`, `/..%5csecret.txt`, `/%2e%2e%5csecret.txt`, `/assets/..%2f..%2fsecret.txt`, `/assets/..%5c..%5csecret.txt` and `/` + the absolute path of `secret.txt`. No answer contains the secret's text. Each is the `index.html` fallback or, under `/assets/`, a 404.
21. A symlink inside `ui_dir` that points at `secret.txt` isn't served (`resolve_ui_file` returns `None`). Skip the test when `os.symlink` raises `OSError`, which it does on Windows without the privilege. CI on Linux runs it.

Factory:

22. `create_app(settings)` with no `ui_dir` uses `ui.default_ui_dir()`: patch it to the fake build and `/` returns that `index.html`.
23. The real default: keep a reference to `ui.default_ui_dir` taken at import time of the test module (before the autouse patch) and assert it returns `<repo root>/frontend/dist`.
24. Building the app with a missing `ui_dir` creates nothing in `tmp_path`.

Existing tests must pass unchanged, in particular `test_unknown_api_path_is_a_json_404`, `test_api_docs_are_at_the_default_addresses`, `test_building_the_app_creates_nothing` and the three in `tests/test_api_imports.py`.

### Key decisions

- **A route with its own `matches`, not a plain catch-all.** Starlette picks the first full match, else the first partial one (path matches, method doesn't). A plain `GET` catch-all would turn `POST /api/typo` from a 404 into a 405. A catch-all for all methods, or a mount at `/`, would turn `POST /api/health` from a 405 into a 404 or into HTML. With `matches` returning "no match" for `/api` and for other methods, API behaviour is exactly what it was.
- **Checked per request, not at startup.** The owner sees the page, runs the build, reloads. No restart. It also copes with Vite emptying `dist` during a rebuild.
- **503 for the "UI not built" page.** See the assumptions.
- **404 for a missing file under `/assets/`.** After a rebuild, an old tab asks for old hashed names. Answering with `index.html` would make the browser report a confusing MIME error for a script. No client route lives under `/assets/`.
- **Lexical checks before the disk, then `realpath`.** On Windows, looking up `\\host\share\x` contacts that host and offers it the user's sign-in. So backslashes, colons, NUL and empty or dot segments are refused without any filesystem call. `realpath` plus `is_relative_to` then handles symlinks.
- **A fixed content-type table.** Python's `mimetypes` reads the Windows registry, where `.js` is sometimes `text/plain`, and browsers refuse module scripts with that type.
- **The page is a string in the module**, not a package data file, so there is nothing to locate or read at runtime and nothing new in the build config.

### Alternatives rejected

- **`StaticFiles(directory=..., html=True)` mounted at `/`.** It raises at the first request if the folder is missing, shadows `/api` 404s and 405s (above), has no SPA fallback without subclassing its internals, and brings folder redirects and `404.html` handling nobody asked for.
- **A 404 exception handler that serves the UI.** It would also swallow 404s that a later route raises on purpose.
- **A `ui_dir` setting.** The issue forbids it (scope §3.3).
- **Deciding "built" once in `create_app`.** Needs a restart after every first build, and tests of the switch would need two apps.
- **Reading `index.html` into memory.** It would go stale after a rebuild.
- **`304 Not Modified` handling.** `index.html` is tiny and assets are cached for a year, so it would save almost nothing. `FileResponse` still sends `ETag` and `Last-Modified`.

## Acceptance criteria

- [ ] With a fake build: `/` returns its `index.html`; an existing asset is returned as itself with the right content type; `/some/section` returns `index.html` (tests 1 to 4).
- [ ] O6: with the build missing, the app starts, `/api/health` returns 200, and `/` returns the page that names `npm run build` (tests 8 and 9).
- [ ] Building the UI while the app runs changes `/` from the page to the UI with no restart (test 10).
- [ ] O6 / hazard 26: unknown `/api/...` addresses return a JSON 404, built or not, even when the build holds a file at that path; wrong-method answers under `/api` are unchanged (tests 13 and 14).
- [ ] No request returns a file from outside the UI folder, including encoded, backslash, drive-letter and symlink forms (tests 18 to 21).
- [ ] `index.html` answers carry `no-cache`, existing `/assets/` files the immutable header, the page `no-store` (tests 1 to 4 and 8).
- [ ] `HEAD` works for the UI and the page (tests 6 and 8).
- [ ] `.js` is served as `text/javascript` even when the system's MIME table says otherwise (test 7).
- [ ] The "UI not built" page fetches nothing and uses only the design's colours (tests 11 and 12).
- [ ] `create_app(settings)` still works with one argument; no new setting, `.env.example` key, console script or dependency; `pyproject.toml`, `uv.lock` and `frontend/` unchanged.
- [ ] Tests written and passing; `npm run check` passes locally; CI green (`backend` and `frontend`).
- [ ] The manual rows below pass on Windows, with a screenshot of the "UI not built" page in the PR summary for the owner.
- [ ] Permanent documentation updated to reflect the change (list in "Documentation to update"), at the merge stage as the pipeline requires.

## Design notes

### Route behaviour

| Request | Built | Not built |
|---|---|---|
| `GET` or `HEAD` `/` | 200 `index.html`, `no-cache` | 503 page, `no-store` |
| `GET /assets/<existing>` | 200 the file, immutable | 503 page |
| `GET /assets/<missing>`, `GET /assets/` | 404 JSON | 503 page |
| `GET /<existing file>` such as `/robots.txt` | 200 the file, `no-cache` | 503 page |
| `GET /some/section`, `/assets`, any refused path | 200 `index.html`, `no-cache` | 503 page |
| `GET /api/health` | 200 JSON | 200 JSON |
| `GET /api`, `/api/`, `/api/<unknown>` | 404 JSON | 404 JSON |
| `POST /api/<unknown>` | 404 JSON | 404 JSON |
| `POST` or `HEAD` `/api/health` | 405 JSON | 405 JSON |
| `POST /some/section` | 404 JSON | 404 JSON |
| `/docs`, `/redoc`, `/openapi.json` | FastAPI's pages | FastAPI's pages |

### Path safety

`ui_path` arrives percent-decoded from the server, so `%2e%2e`, `%2f` and `%5c` are already `..`, `/` and `\`. Split it on `/`. Refuse it if any segment is empty, `.` or `..`, or contains `\`, `:` or NUL. Only then join it to the real path of `ui_dir`, resolve it, and require that the result is inside that folder and is a regular file. Device names such as `NUL` pass the first step but aren't regular files. A refused path is treated as "no such file": the fallback, or a 404 under `/assets/`.

### The "UI not built" page

It copies the shell's frame (`frontend/src/styles.css`: `.shell`, `.wordmark`, `.card`) so the two look like one product: the wordmark with its green block, then one card that fills the window. Fonts are the system fallbacks of the three stacks in `styles.css`, because the bundled fonts live in the build that is missing. Colour values are repeated, as `frontend/index.html` already does for the background; test 12 keeps them in step. The executor may adjust spacing after looking at it in the browser, within `docs/design.md`.

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>MILES: UI not built</title>
    <!-- Colours repeat the tokens in frontend/src/styles.css. -->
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
        padding: 0.625rem 0.5rem;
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
        margin: 0;
        padding: 1rem 1.5rem;
        border-radius: 0.75rem;
        background: #1a1b1d;
        font: 1rem/1.5 Consolas, monospace;
        overflow-x: auto;
      }
      pre::before { content: "> "; color: #8cc4a0; }
      code { font: inherit; color: #ecece8; }
      .note { font-size: 0.9375rem; }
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
```

The `>` prompt is CSS content, so selecting the block copies only the command.

### Edge cases

- **Vite rebuild while MILES runs.** Vite empties `dist` first. For a moment requests get the 503 page or a 404 for an asset. A reload after the build fixes it.
- **File removed between the check and the send.** `FileResponse` raises and the request gets a 500. Only possible mid-rebuild. Not handled.
- **Old tab after a rebuild.** Its `index.html` is revalidated on reload (`no-cache`), so it picks up the new asset names. Until then, a lazy request for an old name gets the 404 of requirement 3.4.
- **`assetsDir` changed in `vite.config.ts`.** Files would still be served, with `no-cache` and the HTML fallback. Safe, only slower. `ASSETS_PREFIX` has a comment naming the Vite option.
- **Case.** `/api` is matched exactly, like the API routes. `/API/x` is a UI path and gets `index.html`. On Windows the filesystem ignores case, so `/INDEX.HTML` serves the file; it stays inside the folder.
- **`//api/health`** (double slash) is a UI path and gets `index.html`. Harmless.
- **`/favicon.ico`** isn't in the build today, so it gets `index.html` (built) or the page (not built). The frontend owns adding one.
- **Trailing slash** `/section/` gets `index.html`. How the frontend marks the section is an existing item in `docs/TODO.md`.
- **Query strings** are ignored for file lookup.
- **`Range` requests** work through `FileResponse` (206). Not tested.
- **The API documentation pages** still load scripts from other hosts. That is an existing owner decision in `docs/TODO.md`, untouched here.
- **Not a source checkout.** `default_ui_dir()` raises the same `RuntimeError` as `find_repo_root()`, as building `Settings` already does.

### `docs/TODO.md` items that name T6

| Item | Handling |
|---|---|
| "T6 (#25) must return the UI for unknown non-API addresses" (from PR #52) | Done here (requirement 3.3, test 4). Remove at merge |
| "T6 (#25): keep unknown `/api` addresses as a JSON 404" (from PR #79) | Done here (requirement 5, tests 13 and 14). Remove at merge |

### Manual verification

Black-box, in Git Bash on Windows from the feature worktree root, after `npm run setup`. `cli` rows use the shell; `browser` rows use Claude in Chrome at `http://127.0.0.1:8766/`. The UI dev server from "Local verification setup" isn't needed for any row.

No command starts the backend until T7 (#26), so a throwaway script outside the repo runs it on a temporary database, as in section 12 of `docs/TESTING_AND_EVALUATION.md`. It uses port **8766**, not 8765, because #26 is being verified in parallel and may hold 8765. If #26 has merged before this is verified, the summary stage may swap the script for the real start command with `MILES_PORT=8766`.

Run this block once. It must end with `ready`.

```bash
W="$(cygpath -m "$TEMP")/miles-ui"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
U=http://127.0.0.1:8766
unset VIRTUAL_ENV MILES_PORT
export MILES_DB_PATH="\$W/data/miles.db"
export MILES_PRIVATE_DIR="\$W/private"
EOF

cat >> "$W/env.sh" <<'EOF'
port() { netstat -ano | grep -E '127\.0\.0\.1:8766 .*LISTENING' || echo "port free"; }
start() {
  [ "$(port)" = "port free" ] || { echo "port 8766 is in use"; return 1; }
  uv run python "$W/serve.py" > "$W/server.log" 2>&1 &
  for _ in $(seq 60); do
    curl -s -o /dev/null $U/api/health && { echo started; return; }
    sleep 0.5
  done
  echo "did not start"; cat "$W/server.log"; return 1
}
stop() {
  touch "$W/stop"
  for _ in $(seq 20); do [ "$(port)" = "port free" ] && break; sleep 0.5; done
  port
}
# Status line, content type and cache header of a GET.
head3() { curl -s -i "$1" | grep -i -E '^(HTTP|content-type|cache-control)'; }
# Status line and content length of a HEAD.
headlen() { curl -s -I "$1" | grep -i -E '^(HTTP|content-length)'; }
# Status code only. Extra arguments go to curl, e.g. status -X POST <url>.
status() { curl -s -o /dev/null -w "%{http_code}\n" "$@"; }
# How many lines of the answer contain the text.
count() { curl -s "$1" | grep -c -F -- "$2"; }
# Name of the first built asset with this extension.
asset() { basename "$(ls frontend/dist/assets/*."$1" | head -n 1)"; }
# Asks for files outside the build folder in nine ways. Prints 0 for each that leaks nothing.
escapes() {
  local root; root="$(cygpath -m "$PWD")"
  for p in "/../package.json" "/../../pyproject.toml" "/%2e%2e/%2e%2e/pyproject.toml" \
    "/..%5C..%5Cpyproject.toml" "/assets/..%5C..%5C..%5Cpyproject.toml" \
    "/assets/../../../pyproject.toml" "/$root/pyproject.toml" "/C:/Windows/win.ini" \
    '/%5C%5C127.0.0.1%5CC$%5CWindows%5Cwin.ini'; do
    curl -s --path-as-is "$U$p" | grep -c -i -E 'miles-frontend|\[project\]|\[fonts\]'
  done
}
EOF

cat > "$W/serve.py" <<'EOF'
# Runs the real MILES app. Settings come from MILES_* variables only, never from .env.
# Creating a file named "stop" next to this script does the same as pressing Ctrl+C.
import signal
import threading
import time
from pathlib import Path

import uvicorn

from miles.api import create_app
from miles.config import Settings

STOP = Path(__file__).with_name("stop")
STOP.unlink(missing_ok=True)


def wait_for_stop():
    while not STOP.exists():
        time.sleep(0.2)
    signal.raise_signal(signal.SIGINT)


threading.Thread(target=wait_for_stop, daemon=True).start()
uvicorn.run(create_app(Settings()), host="127.0.0.1", port=8766)
EOF

echo ready
```

Every `cli` row starts with `. "$TEMP/miles-ui/env.sh"`, written as `ENV;` below to keep the table readable. No row needs a pipe character, which a Markdown table would mangle; the helpers in `env.sh` hold them. If port 8766 is in use by something this run didn't start, stop and report it; don't end that process. Run the rows in order.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| The app starts with no build | `ENV; rm -rf frontend/dist; start; head3 $U/; count $U/ "npm run build"; curl -s $U/api/health` | `started`, then `HTTP/1.1 503 Service Unavailable`, `content-type: text/html; charset=utf-8`, `cache-control: no-store`, then `1`, then the health JSON with `"status":"ok"` | cli |
| The "UI not built" page looks right and fetches nothing | Open `http://127.0.0.1:8766/`. Take a screenshot for the owner. Read the network requests | Dark page. `miles` in lower-case mono with a green block after it, then one lighter card that fills the window: the heading `The UI isn't built yet`, grey text, `> npm run build` in a darker block with a green `>`, then `Then reload this page.` and the setup note. No orange, no borders, no shadows. Every request goes to `127.0.0.1:8766` (the page, perhaps `/favicon.ico`) | browser |
| A section address shows the same page with no build | Open `http://127.0.0.1:8766/tasks/today` | The same page | browser |
| Unknown API addresses stay JSON with no build | `ENV; head3 $U/api/nope; curl -s $U/api/nope` | `HTTP/1.1 404 Not Found`, `content-type: application/json`, `{"detail":"Not Found"}` | cli |
| Building needs no restart | `ENV; npm run build; head3 $U/; count $U/ 'id="root"'` | The build succeeds, then `HTTP/1.1 200 OK`, `content-type: text/html; charset=utf-8`, `cache-control: no-cache`, then `1` | cli |
| The real UI loads from the backend | Reload `http://127.0.0.1:8766/`. Read the console and the network requests | The MILES shell: navigation with `home`, and under `Home` `Connected` in green with `Name` `MILES`, `Version` and `Database revision`. Text is in the bundled fonts (Geist, JetBrains Mono, Michroma), and the `.woff2` requests were answered with 200. No console errors, in particular none about a MIME type. Every request goes to `127.0.0.1:8766` | browser |
| Opening or reloading an unknown address keeps the UI | Open `http://127.0.0.1:8766/no/such/page`, then reload it. Then press Tab until `home` has the focus outline and press Enter | Both times the shell with `Page not found` and `There is nothing at this address.` Enter opens Home with `Connected`. No console errors | browser |
| Assets have the right type and are cacheable | `ENV; head3 $U/assets/$(asset js); head3 $U/assets/$(asset css); head3 $U/assets/$(asset woff2)` | Three times `HTTP/1.1 200 OK` and `cache-control: public, max-age=31536000, immutable`, with `content-type: text/javascript; charset=utf-8`, then `text/css; charset=utf-8`, then `font/woff2` | cli |
| `HEAD` works | `ENV; headlen $U/; wc -c < frontend/dist/index.html; headlen $U/some/section` | `HTTP/1.1 200 OK` and a `content-length`, then the same number from `wc`, then the same two lines again | cli |
| A missing asset is a 404, not the UI | `ENV; head3 $U/assets/missing-abc.js` | `HTTP/1.1 404 Not Found`, `content-type: application/json` | cli |
| The API keeps its addresses when the build has a folder named `api` | `ENV; mkdir -p frontend/dist/api; echo fake > frontend/dist/api/health; echo fake > frontend/dist/api/nope.json; curl -s $U/api/health; echo; head3 $U/api/nope.json; status -X POST $U/api/nope.json; status -X POST $U/api/health; status $U/docs` | The real health JSON (not `fake`), then `HTTP/1.1 404 Not Found` with `content-type: application/json`, then `404`, `405`, `200` | cli |
| No request escapes the build folder | `ENV; escapes` | Nine lines, each `0` | cli |
| A changed `index.html` is served at once | `ENV; echo "<!-- marker-25 -->" >> frontend/dist/index.html; count $U/ marker-25; count $U/any/route marker-25` | `1`, then `1` | cli |
| Losing the build brings the page back, and a rebuild brings the UI back | `ENV; rm frontend/dist/index.html; status $U/; npm run build > /dev/null; status $U/; ls frontend/dist/api` | `503`, then `200`, then `No such file or directory` (the build emptied the folder) | cli |
| The server stops cleanly | `ENV; stop; tail -n 3 "$W/server.log"` | `port free`, and log lines that include `Application shutdown complete.` | cli |
| All automated checks pass on Windows | `ENV; npm run check; echo "exit $?"` | Ruff prints `All checks passed!`, pytest and vitest report no failures, the last line is `exit 0` | cli |
| No real data or repo file was touched | `ENV; ls -d private .env; git status --short; echo done` | `No such file or directory` for both. `git status` lists nothing, except a PR summary file that Verify has edited. Then `done` | cli |

When finished: `. "$TEMP/miles-ui/env.sh"; stop; rm -rf "$W"`. It must print `port free`.

### Documentation to update (drafted by the summary stage, committed at merge)

- **`docs/TESTING_AND_EVALUATION.md`**: add a section "Manual Built UI Serving Testing (dev/test-only)" with the block and rows above, and its contents entry. Use the next free section number at merge time; #26 may have taken 13. In "Local verification setup", add one sentence: the backend now also serves the built UI at its own port, and the new section checks it. Don't change the `Start` line; that is T7's (#26).
- **`README.md`, "Backend conventions"**: one bullet, "Serving the UI". The backend serves `frontend/dist` for every `GET` outside `/api`; unknown paths get `index.html`, missing `/assets/` files a 404; with no build, a 503 "UI not built" page; "built" is checked per request, so `npm run build` needs no restart; `create_app(settings, ui_dir=...)` in tests, and the autouse fixture points the default at a missing temp folder; no route may be added outside `/api`; the page's colours repeat `styles.css` and a test checks them; content types come from the table in `miles.api.ui`, so a new asset type needs an entry.
- **`docs/design.md`**, "Colour": after "Repeated in `frontend/index.html`", note that the "UI not built" page in `src/miles/api/ui.py` repeats the colour values and uses system fonts, because the build isn't there, and that a backend test keeps the colours in step.
- **`docs/TODO.md`**: remove the two items in the table above. Add:
  - Owner to confirm the look and wording of the "UI not built" page (screenshot in the PR), and the assumptions in this plan's "Open Questions".
  - T12 (#31) docs: cover the "Serving the UI" bullet in `docs/architecture.md`.
  - T7 (#26) or T13: once a start command exists, decide whether "Local verification setup" should use the backend-served build instead of the Vite dev server.
- `docs/architecture.md` doesn't exist yet (T12, #31). Nothing to do there.

## Open Questions

None block the work. Each was resolved with an assumption for the owner to confirm:

- ASSUMED: the "UI not built" page answers with status 503, not 200 (because the UI really is unavailable, a 200 could be cached or taken for the app by a later readiness check, and browsers and the desktop window show the body either way).
- ASSUMED: "built" means `index.html` exists in the UI folder, checked on every request (because the issue says the app must start without a build, and a per-request check lets the owner build and just reload).
- ASSUMED: with no build, every non-API `GET` gets the page, not only `/` (because a reload on a section address must explain itself too).
- ASSUMED: a missing file under `/assets/` is a JSON 404 instead of `index.html` (because HTML in place of a script hides a stale build behind a MIME error; this narrows the issue's "any `GET`", and no client route lives there).
- ASSUMED: `Cache-Control` is `no-cache` for `index.html` and other unhashed files, one year `immutable` for existing `/assets/` files, `no-store` for the page (because Vite hashes only the names under `assets/`).
- ASSUMED: the UI folder is injected as a keyword-only `ui_dir` argument of `create_app`, and the test suite's autouse fixture points the default at a missing temp folder (because the issue asks for a factory parameter, not a setting, and tests mustn't depend on whether the checkout has a build).
- ASSUMED: non-`GET`/`HEAD` requests outside `/api` keep today's JSON 404 (because the UI route takes no part in other methods, which keeps API 404 and 405 answers exactly as they were).
- ASSUMED: FastAPI's `/docs`, `/redoc` and `/openapi.json` win over the UI (because scope §3.5 keeps them at their defaults).
- ASSUMED: paths containing a backslash, a colon, NUL, or an empty or dot segment are never looked up and get the fallback (because Vite emits no such names and they are the Windows escape routes).
- ASSUMED: content types come from a fixed table, with `mimetypes` only for unknown suffixes (because the Windows registry can give `.js` a type that browsers refuse).
- ASSUMED: no `304` handling, compression or in-memory caching (because hard rule 3: none is asked for).
- ASSUMED: the page is an HTML string in `src/miles/api/ui.py` that copies the shell's wordmark and card with system fonts and the design's colour values (because the bundled fonts and CSS are in the missing build, and `docs/design.md` sets the look). The owner sees a screenshot before merge.
- ASSUMED: a backend test reads `frontend/src/styles.css` as text to compare colours (because it needs no Node or build, and it stops the page drifting from the design).
- ASSUMED: `/api` is matched case-sensitively as a whole first segment (because that is how the API's own routes match).
- ASSUMED: manual rows use port 8766 with a throwaway script (because #26 is verified in parallel on 8765 and no start command exists on this branch).
