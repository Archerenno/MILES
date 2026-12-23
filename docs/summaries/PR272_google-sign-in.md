# PR #272: Google sign-in

Issue #170 (T16 of epic #5). Plan: `plan/issue-170-google-sign-in.md`.

## 1. Criticality
Criticality: high

- Technical risk: high. This is the first code that obtains and saves a real, long-lived Google credential, one that can read the work calendar. If the folder check or the log protection were wrong, that credential could end up in the public repo or in a log, and reverting the PR wouldn't take it back: it would keep working until access is withdrawn in the Google account. This meets a critical criterion (how credentials are handled); the project is solo, so it is rated high. No such path was found in review, and tests cover both.
- Design decisions: med. MILES gains a step that opens the browser and starts the first Google pull by itself (§3.1). There is no button or calendar view yet.
- Considered higher: critical, which exists only for team projects. Med was considered too, as PR #267 got it, but that rested on MILES having no way to obtain a real token. This PR adds it.
- Criteria resting only on testing-table rows: none

### 1.1 Formal review checklist

Irreversible risks:

- **Token saved where it could be committed.** `_save` in `src/miles/calendar/sign_in.py` must check the folder before writing. Known gap: the check doesn't recognise another checkout or worktree of this repo, so confirm that `MILES_PRIVATE_DIR` is unset or points to the main checkout's `private/`.
- **Consent code, token or client secret in a log or answer.** Check `_LIBRARY_LOGGERS` and `run_sign_in_flow` in `src/miles/calendar/google/provider.py`, and that `_run` in `sign_in.py` logs class names only. Run row 9.
- **Credential sent somewhere other than Google.** `run_sign_in_flow` must check the client file again before using it.
- **More access than reading.** The one permission asked for is `calendar.readonly`, and a token for anything else is refused. Run row 3.

Also confirm:

- The assumptions in §3.2.
- Rows 12 and 13 with real credentials. They can wait until after the merge.

## 2. What was built

### 2.1 Signing in
Until now MILES could read Google Calendar but had no way to get permission. A request to `POST /api/calendar/google/sign-in` now opens the default browser on Google's consent page. MILES answers at once and waits in the background for up to 5 minutes, listening on a temporary port that only this computer can reach. When the owner agrees, it saves the token in the private folder and pulls Google straight away. The background part is `GoogleSignIn` in `src/miles/calendar/sign_in.py`; the conversation with Google is `run_sign_in_flow` in `src/miles/calendar/google/provider.py`.

### 2.2 What the status says
While MILES waits, Google's state is `signing_in`. If the owner refuses, takes too long or anything else fails, the state goes back to what it was, normally `needs_sign_in`, with `sign_in_failed` set until the next attempt or a restart. Asking again during a wait opens no second browser window. If Google isn't set up, the answer is 409.

### 2.3 Working beside pulls
Two problems could have undone a good sign-in. A pull renewing the old token could have saved it over the new one, so a renewed token is now saved only if the file hasn't changed since it was read. And a pull can't start while another runs, so the sign-in keeps asking until its own pull starts. That pull also lets the automatic pulls resume after a refused sign-in.

### 2.4 Compared with the plan
Built as planned, in one review round.

## 3. Design decisions

### 3.1 The owner starts the sign-in, and the rest follows
This touches the calendar's connection to Google, which the calendar views will depend on. Before, Google could only say that it needed a sign-in. Now one request leads through consent to the first pull, and an expired sign-in is fixed the same way. MILES never opens a browser by itself. The issue and the epic's scope chose this over opening a browser at start or a command-line step. The button comes with T22.

### 3.2 Planner assumptions (`ASSUMED:`)
- **The listener uses the address `127.0.0.1`, not the name `localhost`**, because it can only mean this computer.
- **A connection that sends nothing is dropped after 30 seconds.** Otherwise it could hold the sign-in open for ever.
- **Trading the consent for a token has a 30-second limit**, because Google's library sets none.
- **A sign-in that finishes while MILES is shutting down is dropped.** The owner has to sign in again.
- **A test app with fake calendars and no fake consent answers 409**, so no test can open a browser.

## 4. Technical notes

### 4.1 Risks
- **Never run against real Google.** If Google behaves differently, the owner would see a failed sign-in or a failed pull.
- **The 30-second limit on silent connections uses a private part of Google's library** (`_WSGIRequestHandler`). If an upgrade removes it, signing in fails until MILES is fixed; a test catches it.
- **The listener takes one request.** If something else on the computer reaches it first, the attempt fails and the owner has to try again.

### 4.2 Choices
- One lock covers every read and write of the token file, because Windows refuses to replace a file that is open.
- Google must return a token that can be renewed. MILES always asks for full consent, because Google may otherwise leave that part out on a repeat sign-in.

## 5. Check before merging

The checklist is in §1.1. None of these blocks the merge:

- If the browser can't be opened, the status can stay `signing_in` for up to 5 minutes before it reports a failure.
- A silent connection makes Python print a traceback to the server's output. It holds no code or token.
- The owner-run checks (rows 12 and 13) haven't been run.

## 6. Docs updated

- `docs/TODO.md`: the reviewer's four fixes, one entry narrowed to iCloud, and the first two gaps in §5 added.
- `docs/architecture.md`: where the sign-in lives, its route, outbound calls, listener, thread and library-upgrade hazard.
- `docs/conventions/backend.md`: the route, the token lock, the logging rule and the test fixture.
- `docs/setup/calendar-credentials.md`: how to sign in now, and how to withdraw access.
- `docs/TESTING_AND_EVALUATION.md`: new section 53; a stale sentence in section 52 corrected.

## 7. Manual testing for this branch

Run the setup block of section 53 in `docs/TESTING_AND_EVALUATION.md` first, in Git Bash from the worktree root. It also explains the output.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | With Google not set up, a sign-in is refused and no browser opens | `. "$TEMP/miles-pr272/env.sh"; check unset` | `409 calendar_not_configured`, `browser opened: 0` | cli | ✅ auto: `409 calendar_not_configured`, `browser opened: 0` |
| 2 | Anything but an empty JSON object is refused and opens no browser | `. "$TEMP/miles-pr272/env.sh"; check bodies` | Three lines (`no body`, `form`, `extra field`), each ending `422 validation_failed`, then `browser opened: 0` | cli | ✅ auto: no body, form and extra field each `422 validation_failed`, `browser opened: 0` |
| 3 | A sign-in opens the browser only when asked, saves a read-only token that can be renewed, and pulls Google at once | `. "$TEMP/miles-pr272/env.sh"; check works` | `200 needs_sign_in failed: False`, `browser opened: 0`, `202 signing_in failed: False`, `ended: True`, `200 ok failed: False`, `browser opened: 1 token file: True`, `accounts.google.com 127.0.0.1 offline consent https://www.googleapis.com/auth/calendar.readonly`, `scopes: ['https://www.googleapis.com/auth/calendar.readonly'] refresh token: True`, `['POST oauth2.googleapis.com 30.0', 'GET www.googleapis.com 30.0']` | cli | ✅ auto: all expected lines matched; `200 ok`, token file True, read-only scope, refresh token True, both calls with 30.0 |
| 4 | Refusing the consent is reported and saves nothing | `. "$TEMP/miles-pr272/env.sh"; check refused` | After `202 signing_in failed: False`: `log: the google sign-in failed: AccessDeniedError`, `ended: True`, `200 needs_sign_in failed: True`, `browser opened: 1 token file: False` | cli | ✅ auto: `AccessDeniedError` logged, `needs_sign_in failed: True`, token file False |
| 5 | Not answering ends the wait (cut from 5 minutes to 2 seconds here) and is reported | `. "$TEMP/miles-pr272/env.sh"; check nobody` | As row 4, with `WSGITimeoutError` in place of `AccessDeniedError` | cli | ✅ auto: `WSGITimeoutError` logged, `needs_sign_in failed: True`, token file False |
| 6 | A connection that sends nothing can't hold the sign-in open (limit cut from 30 seconds to 1 here) | `. "$TEMP/miles-pr272/env.sh"; check silent` | The same lines as row 5. A Python traceback ending `TimeoutError: timed out` is also printed, which is expected | cli | ✅ auto: same lines as row 5, plus the expected traceback ending `TimeoutError: timed out` |
| 7 | A second sign-in while one waits starts nothing new | `. "$TEMP/miles-pr272/env.sh"; check twice` | `202 signing_in failed: False` twice, and later `browser opened: 1 token file: False` | cli | ✅ auto: `202 signing_in` twice, `browser opened: 1 token file: False` |
| 8 | Stopping MILES during a sign-in doesn't wait for it | `. "$TEMP/miles-pr272/env.sh"; check quit` | The last line is `stopped quickly: True token file: False`, and the command ends within about 10 seconds | cli | ✅ auto: `stopped quickly: True token file: False`, command ended in 8s |
| 9 | No consent code, token or client secret is printed or logged, with every library's logging on | `. "$TEMP/miles-pr272/env.sh"; for c in unset bodies works refused nobody silent twice quit; do check $c; done \| grep -c made-up` | `0` | cli | ✅ auto: count was `0` |
| 10 | The token is never saved in an unsafe folder, and renewing the old token never replaces a newer one | `uv run --frozen pytest -q tests/test_calendar_sign_in.py -k "unsafe or newer"; echo "exit $?"` | 2 tests pass and the last line is `exit 0` | cli | ✅ auto: 2 passed, `exit 0` |
| 11 | The automated tests for the sign-in and the import rules pass | `uv run --frozen pytest -q tests/test_calendar_sign_in.py tests/test_calendar_imports.py; echo "exit $?"` | Every test passes (57 at the time of writing) and the last line is `exit 0` | cli | ✅ auto: 57 passed, `exit 0` |
| 12 | Owner-run: a real Google consent works. Doesn't block merging | With the real credentials in place, follow step 5 of `docs/setup/calendar-credentials.md`, then open `/api/calendar/status` on the running MILES | The browser opens Google's consent page asking only to view calendars. MILES prints no address. Afterwards `private/secrets/google_token.json` exists, and Google's `state` is `ok` with a `last_success_at` of just now | human | 👤 human |
| 13 | Owner-run: a real token refresh works. Doesn't block merging | After row 12, leave MILES running for over an hour, then check `/api/calendar/status` again | Google's `state` is still `ok`, with a newer `last_success_at`, and no new consent was asked for | human | 👤 human |

### Verification run
- Commit: 97661b4 · Date: 2026-12-23 · Result: PASS
- ✅ 11 · ❌ 0 · 👤 2 (of which 0 were automatable rows that could not run)

## 8. Recommendation

Ready to merge once Verify passes and the owner has done the review in §1.1. No further changes suggested on this branch.
