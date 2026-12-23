# Plan: calendar status and refresh routes (#164)

## Source

Issue #164 (T10 of epic #5). Scope `plan/epics/issue-5-calendar/scope.md` §2.5, §3.10,
§3.12 (error body and `Host` rows), §6.8 item 45, §7.2 "API and UI". The error body
(#109) and the `Host` check (#86) are both on `main`.

## Acceptance criteria

1. Both sources are always listed in the fixed order, with `missing` and `reason` for `not_configured`.
2. `POST /refresh` with fake providers answers `started: true`, then `false` while the pull runs, and `false` when no source is configured.
3. A form-encoded or bodiless `POST` is refused and starts nothing.
4. Marker values (Apple ID, password, calendar name, event title, a provider's own message) appear in no answer.

From "Delivers": `GET /status` answers 200 with the §3.10 body; `POST /refresh` answers
202 with that body plus `started`, takes an empty JSON object and refuses any other
content type with the MILES error body.

## Approach

- `src/miles/api/calendar.py`: router with prefix `/calendar`, plain `def` routes,
  pydantic response models built from the service's `CalendarStatus`.
- The body is an empty model with `extra="forbid"`, as the chat retry route does. FastAPI's
  strict content type check then refuses forms, `text/plain`, no content type and no body,
  and the shared handler answers 422.
- `/refresh` calls `refresh` before `status`, so the answer to a started pull says `pulling`.
- Register in `router.py`; add the no-input `POST` rule to the `miles.api` docstring.
- Tests in `tests/test_api_calendar.py`, through the real app with the fake providers.

## Assumptions

- ASSUMED: a refused `POST` is the usual 422 `validation_failed` (because every route with a JSON body already answers that way; no new error code).
- ASSUMED: `application/*+json` counts as JSON (because FastAPI treats it so, and a cross-site page can't send it without a preflight either).
- ASSUMED: extra fields in the body are refused (because the issue says an empty object).
- ASSUMED: the README change is left to Summarize (because the pipeline writes permanent docs there).
