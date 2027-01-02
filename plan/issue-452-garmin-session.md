# Issue #452: the locked-down Garmin session

## Source

Issue #452 (epic #411, task T3). Scope: `plan/epics/issue-411-garmin-runs/scope.md`
§2.11, §3.2, §3.3 "How the real provider lists runs", §4, §6.1, §6.7 items 36, 46,
47 and 49.

## Acceptance criteria

From the issue, "through a `requests` transport adapter with synthetic answers":

1. The key appears only in the token request's header; tests search URLs, logs, exceptions and `repr` for marker key, token, coordinates and names.
2. Proxy, `.netrc` and `GARMIN_*` variables have no effect. A redirect is `rejected` and isn't followed.
3. Each row of the error table has a test, as do token renewal, the second 401, an unreadable `exp`, the page limit and the time limit.

From "Delivers":

4. A session class fixed to `https://personal.connectapi.garmin.com` that can send only the token `POST`, the list `GET` and the single-activity `GET` (whole-number id). No general `request`; redirects refused; `trust_env` off; 10-second connect and 30-second read limits.
5. The token: in memory only, renewed when missing or within 5 minutes of its end, its `exp` read without a signature check, one new token tried after a 401 on a read.
6. Every failure mapped to a `GarminError` category by the §3.2 table, keeping `Retry-After` when sent.
7. Reading the list page by page (`limit=50`, at most 10 pages, repeated ids kept once), saying whether everything was read, with the 120-second limit checked before each request.
8. `requests` and `urllib3` loggers held at `WARNING`.
9. `requests` declared in `pyproject.toml` at the locked range, and the import pin in `tests/test_garmin_imports.py`.

## Approach

- `src/miles/garmin/provider.py`: `GarminSession` with two public methods,
  `list_runs(window)` and `activity(activity_id)`. The token request is private.
- `list_runs` returns the raw items and `complete`. Turning them into `PulledRun`
  is T11. The items field is left out of `repr`, because they hold locations.
- `activity` returns the raw object, or `None` for a 404, so that T11 can answer
  `gone`. The table makes a 404 `rejected` only on the list.
- The 120 seconds start at `list_runs` and also cover the `activity` calls after
  it, because they are the same pull (§3.2).
- Tests replace `requests.adapters.HTTPAdapter.send`, so the real session,
  proxy handling and redirect handling run.
- `pyproject.toml` gains `requests>=2.34.2`; `uv.lock` is updated by `npm run setup`.

## Assumptions

- ASSUMED: A 408 is `unreachable`, like the other timeouts (because the table puts timeouts there).
- ASSUMED: Any other unexpected status, including a 403 on a read and a 404 from the token address, is `rejected` (because the table gives `key_refused` only to the token address and a second 401).
- ASSUMED: A token answer that isn't one run of visible ASCII characters is `rejected` (because it couldn't be a token and shouldn't be sent back in a header).
- ASSUMED: A token with an unreadable `exp` is kept until the next `list_runs` (because that is where a pull starts).
- ASSUMED: `Retry-After` may be seconds or an HTTP date; anything else is `None` (because both forms are standard and Garmin documents neither).
