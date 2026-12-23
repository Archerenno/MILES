# Google Calendar provider (T13)

## Source

Issue #167. Scope `plan/epics/issue-5-calendar/scope.md` §2.7 ("Google behaviour"),
§3.2 (last paragraph), §3.5 ("Contract", "Google", "Library logging"), §3.9,
§6.1 items 2, 3 and 6, §6.8 items 34 and 48, NFR 1 to 3.

## Acceptance criteria

From the issue:

- A short page with a token continues; a failure on the second page marks only that calendar incomplete; a failed calendar list raises.
- 401 or a refused refresh gives `needs_sign_in`; timeout, 5xx and 429 give `unreachable`; other refusals give `rejected`.
- A guard test fails if any scope string other than the constant appears under `src/miles/calendar`.
- Marker tokens and the client secret appear in no log, error or status. With Google not configured, no `google` module is imported.

Added (from the issue's description and `docs/TODO.md`):

- The token is loaded with the one read-only scope after the folder check, and rewritten atomically after a refresh. A failed replace is reported, not fatal. An unusable token is `needs_sign_in`.
- Only `GET`, only to `https://www.googleapis.com/calendar/v3`, with a timeout of at most 30 seconds.
- A lone surrogate in event text is removed (`docs/TODO.md`: due before the first real provider).

## Approach

- `calendar/google/provider.py`: the only importer of `google.*`. `GoogleProvider` takes a
  `session_factory` (default: the library's `AuthorizedSession`), so the token is read at
  each pull and a new sign-in needs no restart. `ReadOnlySession` wraps what it returns.
- Token refresh goes through a request object that notes the answer's status, because the
  library's `RefreshError` doesn't separate a refusal from a 502.
- `calendar/providers.py`: import and build the provider only when Google is configured.
- `calendar/sources.py`: make the folder check public, so the provider repeats it.
- `calendar/text.py`: drop surrogates.
- Tests: fake session for paging and categories; the real library session with its HTTP
  adapter patched, for refresh and leaks. Import pins updated.

## Assumptions

ASSUMED: an unreadable event, or an unreadable `events.list` answer, marks only its calendar incomplete and logs `rejected` with the class name; an unreadable calendar list raises `rejected` (because §3.5 keeps `ProviderError` for whole-source failures).
ASSUMED: a 401 or a refused refresh on any call fails the whole source, not one calendar (because signing in is a source matter).
ASSUMED: a 403 whose reason is `rateLimitExceeded` or `userRateLimitExceeded` is `unreachable` (because §3.5 counts a rate limit as unreachable, and Google uses 403 for it).
ASSUMED: an answer without Google's expected `kind`, or a page token seen before, is `rejected` (because a complete but wrong answer deletes events, and a repeated token would never end).
ASSUMED: redirects aren't followed (because calls may only go to the fixed address).
