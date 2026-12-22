# Plan: #161 which calendar sources are configured

## Source
Issue #161 (ML-07 T7, epic #5). Scope `plan/epics/issue-5-calendar/scope.md` §2.3, §3.2, §6.1 item 3, §6.8 item 49, NFR 2, 3 and 13.

## Acceptance criteria
- Every branch is tested, including `OSError` from the folder check or the read, a non-Desktop client file, foreign endpoints and an unsafe private folder: each gives `not_configured` and never raises.
- With isolated settings both sources are not configured, and no `google*`, `caldav` or `icalendar` module is in `sys.modules` afterwards.
- Marker values for the Apple ID, password and client secret appear in no result, log or error.

## Approach
- New `src/miles/calendar/sources.py`: `check_sources(settings)`, `SourceConfig`, the read-only scope, the two file paths and `has_usable_token(settings)`. Standard library only.
- Both reads run `check_private_dir` on the resolved folder and on the resolved file, as `miles.ai.documents` does, because a link inside the folder could lead into the repo.
- A client file with a `web` key is refused even if it has `installed`: Google's library reads `web` first, so the checked endpoints would not be the ones used.
- Nothing is logged and no exception is kept, because a parse error can quote the file.
- New `tests/test_calendar_sources.py`; add the module to the no-library import test.

## Assumptions
- ASSUMED: `auth_uri` must start with `https://accounts.google.com/` (because "on accounts.google.com" is safest as HTTPS with no user, port or parser ambiguity).
- ASSUMED: `missing` holds `google_oauth_client.json` for all three Google reasons (because scope §3.2 says so).
- ASSUMED: an unset iCloud source has reason `missing` (because it is the only one of the three that applies).
- ASSUMED: a token's `scopes` must be a list holding only the read-only scope (because that is what Google's library writes).
