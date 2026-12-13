# TODO

Open follow-ups that were deferred rather than fixed.

## Core platform (ML-01)

- **Widen the pywebview import guard before T8.** `tests/test_no_toplevel_webview.py` only checks direct module-level statements. A `webview` import nested in a module-level `if`/`try` block, or `importlib.import_module("webview")` at module level, still runs at import time but passes the test. If T8 (desktop window) puts the import in a guarded block, extend the test to walk those blocks. (From PR #33.)
- **Bump `astral-sh/setup-uv` by hand.** It is pinned to the exact tag `v10.4.2` in `.github/workflows/ci.yml` because no floating major tag exists, so it never updates itself. A commit-SHA pin was considered and not adopted. (From PR #33.)
- **Owner to confirm PR #33 assumptions** if not already done: ruff rule set `E, F, I, B, UP`, the extra `npm run format` script, and the third-party `astral-sh/setup-uv` action.
- **Friendly errors for bad settings in T7 (#26).** An invalid value (`MILES_PORT=abc`, or an empty `MILES_PORT=`) makes `load_settings()` raise a raw pydantic `ValidationError`, and there is no port range check. `miles serve` should turn these into a clear message. (From PR #35.)
- **Empty `MILES_DB_PATH=` points at the repo root folder.** It becomes `Path(".")`, which resolves to the repo root directory instead of raising an error, so opening the database fails later and confusingly. An empty `MILES_PRIVATE_DIR=` behaves the same way, so personal files could be read from and written to the repo root, outside the gitignored folder. No test covers it. Reject it in the `Settings` validator, or handle it with T7's startup errors (#26). (From PR #35.)
- **Cosmetic, from PR #35's review:** `default_env_file()` in `src/miles/config.py` is annotated `-> Path | None` though only the test patch returns `None`, and the `settings` parameter of `test_settings_fixture_is_outside_private` has no type annotation.
- **Standalone `npm run build` doesn't typecheck.** `vite build` never runs `tsc`, so a build on its own can succeed with type errors; `npm run check` and CI run the typecheck as a separate step. Once TypeScript 7's ecosystem settles, consider adding `tsc --noEmit` to `build`. (From PR #36.)
- **T12 (#31) docs:** cover `cp .env.example .env`, `MILES_DB_PATH`/`MILES_PRIVATE_DIR`/`MILES_PORT`, and the settings conventions now in the README's "Backend conventions".
