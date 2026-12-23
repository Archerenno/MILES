# PR #267: read-only Google Calendar provider

Issue #167 (T13 of epic #5). Plan: `plan/issue-167-google-provider.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. This is the first code that uses a Google sign-in and contacts a new outside service (§4.1). It is held to reading, to one address and to one read-only permission, and tests cover that and the hiding of tokens. No sign-in can exist yet, so today it sends nothing. Reverting the PR puts things right: stored events are a copy that another pull rebuilds, and nothing in Google is changed.
- Design decisions: low. No screen uses this yet (§3); the refresh route and the automatic pulls can start it, but without a sign-in it sends nothing. The concept first works for the owner with the sign-in (T16).
- Considered higher: high, because a credential could reach a log or a wrong address, and that would outlive a revert. It doesn't apply: MILES can't obtain a real token until T16, no such path was found in review, and marker tokens are tested for in logs, errors and status. T16 makes this code live, so weigh it again there.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Reading Google's calendars
MILES could store and refresh calendar events but had nothing real to get them from. It can now ask Google for the owner's list of calendars, then for each calendar's events inside the pull window. Google splits long answers into pages and may send a short or empty page before the end, so MILES goes on until Google says there are no more. This matters because an event missing from a full answer is deleted from MILES. A calendar that fails part-way is therefore marked incomplete and its stored events are left alone. The code is `GoogleProvider` in `src/miles/calendar/google/provider.py`.

### 2.2 Keeping it read-only
Calendar calls go through a small wrapper, `ReadOnlySession`, that can only read, only from Google's Calendar address, and gives up after 30 seconds without an answer. A test fails if any permission other than read-only appears in the calendar code.

### 2.3 The sign-in token
The token is read from the private folder at each pull, so a new sign-in will need no restart. The folder is checked first, so the token is never read from or written to a place that could be committed. When Google renews the token, the new one replaces the old in one step. If saving fails (Windows can refuse while another program has the file open), that is logged and the pull goes on; the next pull just renews again.

### 2.4 Failures
Each failure becomes one of three reasons: sign in again, Google can't be reached, or Google refused. Only that and an error's class name are kept, because the library's own errors can contain addresses or tokens.

### 2.5 Broken emoji
Half of a broken emoji in one event used to stop the whole source from saving. It is now removed from event text (`src/miles/calendar/text.py`); whole emoji are kept.

### 2.6 Compared with the plan
Built as planned. One service test that expected no real provider was updated.

### 2.7 Review record
Four rounds:

1. **Approved.**
2. **Thorough review: declined**, for two reasons. The branch conflicted with `main`, which had gained the automatic pulls (PR #266) and the calendar routes (PR #265). And `test_configured_google_without_a_token_needs_sign_in` had a race: an automatic pull could start during the test and change the state it checks.
3. **Approved** after the revision (head `974a2c2`). It merged `main`, moved the Google testing section to 52, and turned automatic pulls off in that test and in the check scripts of sections 47 and 52.
4. **Approved** after a merge-conflict revision (head `dcd4854`). It merged `main` at `316c800`, where PR #268 had moved the coding conventions out of the README. No code or tests changed.

## 3. Design decisions

None that users can experience yet. These planner assumptions (`ASSUMED:`) will show once T16 lands:

- **One bad event or failed calendar affects only that calendar.** Google then shows as `partial`, not `rejected`, and that calendar stays as it was until the event changes or leaves the window. The alternative, failing all of Google, would hide good calendars.
- **A lost sign-in fails all of Google**, since signing in covers every calendar.
- **Google's "too many requests" refusal counts as unreachable**, so it doesn't look like a permanent refusal.

## 4. Technical notes

### 4.1 Risks
- **Never run against real Google.** All answers are invented. If Google behaves differently, the owner would see a failed or partial calendar, first at T16.
- **Wrong but complete-looking answers would delete stored events.** An answer without Google's expected type marker, or one that repeats a page, is refused for that reason. A later good pull restores events inside the window.
- **Redirects** are refused on Calendar calls, but not on the library's own token request.

### 4.2 Choices
- Google's library is loaded only when Google is set up, and by this one module.
- The library doesn't say whether a failed renewal was a refusal or an outage, so MILES notes the answer's status itself. Without that, an outage at Google would ask the owner to sign in again.

## 5. Check before merging

None of these blocks the merge, and all are in `docs/TODO.md`.

- The token request can follow redirects (§4.1).
- `requests` is imported directly but isn't declared in `pyproject.toml`.
- For T16: a pull that renews the old token while a new sign-in is being saved could overwrite the new token.
- A `.netrc` entry for a Google host would override the token, and proxy settings are honoured.

The branch has merged `main` again, including PR #268, which moved the coding conventions to `docs/conventions/`. The conflicts in `README.md` and `docs/TODO.md` are resolved.

## 6. Docs updated

- `docs/architecture.md`: the import rule, the provider factory, the event mapping's caller, outbound calls and the calendar packages.
- `docs/TODO.md`: two finished entries removed, two narrowed to what is left, three added.
- `docs/TESTING_AND_EVALUATION.md`: new section 52; stale rows and text in sections 42, 47, 48 and 49 corrected.
- `docs/conventions/backend.md`: how the Google provider behaves, under "Calendar service".
- `docs/setup/calendar-credentials.md`: step 5 no longer says that signing in to Google works already.

## 7. Manual testing for this branch

Run the setup block of section 52 in `docs/TESTING_AND_EVALUATION.md` first, in Git Bash from the worktree root. It also explains the output.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Every page is read, even after a short or empty one, and a calendar that fails part-way is incomplete with no events while the other is kept | `. "$TEMP/miles-pr267/env.sh"; check pages` | `log: a google calendar failed: unreachable (HTTPError)`, `work complete: True ['a', 'b']`, `home complete: False []` | cli | ✅ auto: HTTPError logged, work complete ['a', 'b'], home incomplete [] |
| 2 | Google is only read, at one address, with a 30-second limit | `. "$TEMP/miles-pr267/env.sh"; check requests` | `work complete: True ['a']`, then two lines starting `GET www.googleapis.com /calendar/v3/` and containing `30.0`. The second also has `'singleEvents': 'true'`, `'showDeleted': 'false'` and `'maxAttendees': '1'` | cli | ✅ auto: two GETs to www.googleapis.com /calendar/v3/ with 30.0; second has the three parameters |
| 3 | An expired token is renewed and saved, still read-only | `. "$TEMP/miles-pr267/env.sh"; check refresh` | `[('POST', 'oauth2.googleapis.com'), ('GET', 'www.googleapis.com')]`, then `new token saved: True scopes kept: True` | cli | ✅ auto: POST to oauth2 then GET; new token saved True, scopes kept True |
| 4 | Failing to save a renewed token is logged by class name, and the events still arrive | `. "$TEMP/miles-pr267/env.sh"; check save-fails` | `log: saving the google token failed: PermissionError`, then `work complete: True ['a']` | cli | ✅ auto: PermissionError logged, work complete ['a'] |
| 5 | Each kind of failure gets its category | `. "$TEMP/miles-pr267/env.sh"; check failures` | Nine lines. `401` and `refresh refused` say `needs_sign_in`. `timeout`, `500`, `429`, `403 rate limit` and `refresh 502` say `unreachable`. `403` and `404` say `rejected` | cli | ✅ auto: nine lines, every category as expected |
| 6 | A token that is missing, for the wrong scope or can't be renewed asks for a sign-in, and nothing is sent | `. "$TEMP/miles-pr267/env.sh"; check tokens` | `wrong scope`, `no refresh token` and `no file` each say `needs_sign_in`, then `sent: 0` | cli | ✅ auto: all three needs_sign_in, sent: 0 |
| 7 | In the running app a pull stores the events, a broken half emoji is removed while a whole one is kept, and one refused calendar makes the source `partial` | `. "$TEMP/miles-pr267/env.sh"; check app` | `refresh: True`, `log: a google calendar failed: rejected (HTTPError)`, `google: ['partial']`, `stored: ["'Kite  club'", "'Tea \\U0001f600'"]` | cli | ✅ auto: refresh True, google partial, stored 'Kite  club' and the whole emoji |
| 8 | No token, secret or error text is printed or logged | `. "$TEMP/miles-pr267/env.sh"; for c in pages requests refresh save-fails failures tokens app; do check $c; done \| grep -c made-up` | `0` | cli | ✅ auto: count 0 |
| 9 | With Google not set up, no Google library is loaded, and no scope but the read-only one appears in the calendar code | `uv run --frozen pytest -q tests/test_calendar_google_provider.py -k "unconfigured or scope"; echo "exit $?"` | Every test passes and the last line is `exit 0` | cli | ✅ auto: 6 passed, exit 0 |
| 10 | The automated tests for the provider and the import rules pass | `uv run --frozen pytest -q tests/test_calendar_google_provider.py tests/test_calendar_imports.py; echo "exit $?"` | Every test passes (110 at the time of writing) and the last line is `exit 0` | cli | ✅ auto: 110 passed, exit 0 |
| 11 | Google that is set up but not signed in says so, a token is noticed without a restart, and a pull with an unusable token starts and ends without a network call (section 47, row 5; run that section's setup block first) | `. "$TEMP/miles-pr263/env.sh"; check token` | `google=needs_sign_in icloud=not_configured pulling=False`, `google=never_pulled icloud=not_configured pulling=False`, `refresh: True` | cli | ✅ auto: needs_sign_in, then never_pulled, refresh True |

### Verification run
- Commit: 855a183 · Date: 2026-12-23 · Result: PASS
- ✅ 11 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- All rows are cli and run their own app where needed, so the UI dev server was not started

## 8. Recommendation

Ready to merge once Verify passes on `dcd4854` (only docs have changed since). No further changes suggested on this branch; the follow-ups in §5 can wait for T16.
