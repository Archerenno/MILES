# Plan: close known gaps in the automated tests (#312)

## Source

Issue #312. Items come from [`docs/TODO.md`](../docs/TODO.md). Tests only, no scope sections.

## Acceptance criteria

From the issue, word for word:

1. The Host check: refuse a websocket with a wrong `Host`, ignore `X-Forwarded-Host` and `Forwarded`, let a route's own 400 through unchanged, and add `/api/activity` to `test_the_host_check_runs_before_routing`.
2. Two tests in `tests/test_cli.py` would hang instead of failing: `test_any_other_upgrade_error_shows_only_its_type` and `test_a_bad_icloud_setting_is_named_but_its_value_is_not_shown`. Make both fail fast.
3. The guard in `tests/conftest.py` that keeps tests offline misses `gethostbyname`, `gethostbyname_ex` and `gethostbyaddr`.
4. A storage failure on `POST /api/activity/section-opens` and a database error in `GET /api/ai/budget` each give a plain 500 with nothing private in it.
5. Every real section id in `frontend/src/sections/registry.ts` is 1 to 40 lowercase letters, digits or hyphens, and no two sections share an id or a path.
6. Done when each item has a test that fails when the behaviour it covers is broken (show how you checked), and the matching entries are gone from `docs/TODO.md`.

## Approach

- `tests/test_api_app.py`: Host check cases. The websocket and own-400 tests add a throwaway route to a test app, because MILES has no websocket route.
- `tests/test_cli.py`: patch `build_server` in the first test and `bind_socket` in the second to call `pytest.fail`, which `except Exception` doesn't catch.
- `tests/conftest.py`: patch the three lookups; cases go in `tests/test_isolation.py`. `gethostbyaddr` refuses every address that isn't loopback, because a reverse lookup of an outside address leaves the computer.
- `tests/test_api_activity_section_opens.py`, `tests/test_api_ai.py`: drop the table to force the database error.
- `frontend/src/sections/registry.test.ts`: new, over the real `sections`.
- `docs/TODO.md`: remove the closed entries; narrow "Section registry limits" to what stays open.

## Assumptions

- ASSUMED: "share a path" ignores letter case and a trailing slash (because React Router matches both as the same page).
- ASSUMED: the guard also refuses a reverse lookup of this computer's own host name (because only `localhost` and loopback addresses are sure to stay on this computer).
