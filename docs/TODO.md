# TODO

Open follow-ups that were deferred rather than fixed.

## Core platform (ML-01)

- **Widen the pywebview import guard before T8.** `tests/test_no_toplevel_webview.py` only checks direct module-level statements. A `webview` import nested in a module-level `if`/`try` block, or `importlib.import_module("webview")` at module level, still runs at import time but passes the test. If T8 (desktop window) puts the import in a guarded block, extend the test to walk those blocks. (From PR #33.)
- **Bump `astral-sh/setup-uv` by hand.** It is pinned to the exact tag `v10.4.2` in `.github/workflows/ci.yml` because no floating major tag exists, so it never updates itself. A commit-SHA pin was considered and not adopted. (From PR #33.)
- **Owner to confirm PR #33 assumptions** if not already done: ruff rule set `E, F, I, B, UP`, the extra `npm run format` script, and the third-party `astral-sh/setup-uv` action.
