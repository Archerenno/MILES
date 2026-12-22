# PR #254: which calendar sources are configured (#161)

## 1. Criticality
Criticality: MED
Raised from LOW to MED by /autoship Step 6: the auth_uri and token-scope checks are security decisions on credential files, so the security floor applies (thorough review passed).

- Technical risk: low. This is one new module that nothing in the app calls yet. It reads two files, writes nothing, makes no connection and adds no dependency. If it were subtly wrong, a later version of MILES could say a calendar isn't set up when it is, or accept a client file that sends the Google sign-in to someone else's address. Neither can happen until later tasks use it, so reverting the PR would put things right. Automated tests cover every acceptance criterion, and the review took one round.
- Design decisions: low. Nothing changes for the user yet (§3).
- Considered higher: high, because the code reads files that hold credentials. It didn't apply: no value it reads is logged, returned or sent anywhere, and tests with marker values check that.
- Criteria resting only on testing-table rows: none

## 2. What was built

It matches the plan, with no divergence.

### 2.1 Saying what is missing instead of failing

Google and iCloud each need credentials that only the owner can create, and they aren't set up yet. MILES must start without them and be able to say what is missing. `check_sources` in `src/miles/calendar/sources.py` answers for each source: configured or not, the names of what is needed, and one of three reasons (`missing`, `invalid`, `unsafe_private_dir`). Any error while checking counts as "not configured", so the check can't stop MILES from starting. It doesn't load the Google or iCloud libraries or use the network.

### 2.2 iCloud

iCloud needs an Apple ID and an app-specific password in `.env`. If either is unset or blank, the result names that variable.

### 2.3 Google

Google needs a client file that the owner downloads into the private folder. The check accepts only the Desktop type, and only if its sign-in and token addresses are Google's own. A changed file could otherwise send the sign-in, and the secret with it, to another site. A file that also has a Web section is refused, because Google's library would use that section and its unchecked addresses.

### 2.4 The private folder check

This is the first calendar code to read the private folder, and the repo is public. Before opening a file, it checks that both the folder and the file, with links followed, aren't in a part of the repo that git would publish. If the check itself fails, the folder counts as unsafe and nothing is read.

### 2.5 Is there a saved Google sign-in?

`has_usable_token` says whether a token file exists for exactly read-only calendar access. A token with wider access counts as none, so MILES never uses more access than it needs. It can't tell whether Google still accepts the token.

## 3. Design decisions

There are no conceptual changes to the product. The planner assumed four details, all easy to change:

- **Sign-in address:** it must start with `https://accounts.google.com/`. This rules out lookalikes such as `accounts.google.com.evil.example`.
- **Google's missing item:** it is always `google_oauth_client.json`, whichever reason applies, as the scope says. With `unsafe_private_dir`, the real problem is the folder, so the status screen should word its message from the reason.
- **iCloud's reason:** an unset source has the reason `missing`, the only one of the three that fits.
- **Token scopes:** they must be a list holding only the read-only scope, which is what Google's library writes.

## 4. Technical notes and risks

### 4.1 "Configured" doesn't mean "works"

The check doesn't look for the client ID and secret inside the Google file, and can't know whether Apple accepts the password. The owner would see such a source as set up, then see it fail at sign-in or on the first pull. The later tasks must report that clearly. It is in `docs/TODO.md`.

### 4.2 Later code must repeat the folder check

The answer is meant to be worked out once, at start. The code that later reads or writes the Google token must check the folder again itself, or a token could be written somewhere git publishes. This is also in `docs/TODO.md`.

### 4.3 Errors are dropped on purpose

A parsing error can quote the file, so no error is logged or kept. The cost is that `invalid` doesn't say what is wrong with the file. The owner's fix is the same each time: download it again.

## 5. Check before merging

Nothing needs a decision.

## 6. Docs updated

- `docs/architecture.md`: where to find the source check.
- `README.md`: the "Calendar service" rule now covers it.
- `docs/setup/calendar-credentials.md`: which Google client files are refused.
- `docs/TODO.md`: the follow-ups from §4.1 and §4.2.
- `docs/TESTING_AND_EVALUATION.md`: new section 43, with the setup script and the rows below.

## 7. Manual testing for this branch

Run the setup script in section 43 of `docs/TESTING_AND_EVALUATION.md` first.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | With nothing set up, neither source is configured, each says what is missing, and no calendar library is loaded | `. "$TEMP/miles-pr254/env.sh"; check none` | Four lines: `google: False ['google_oauth_client.json'] missing`, `icloud: False ['MILES_ICLOUD_USERNAME', 'MILES_ICLOUD_APP_PASSWORD'] missing`, `token: False`, `libraries: []` | cli | ✅ auto: the four expected lines, `libraries: []` |
| 2 | iCloud is configured only when both settings are set, and otherwise names the unset one | `. "$TEMP/miles-pr254/env.sh"; check icloud` | Three lines: `both: True [] None`, `no password: False ['MILES_ICLOUD_APP_PASSWORD'] missing`, `no username: False ['MILES_ICLOUD_USERNAME'] missing`. `made-up` appears nowhere | cli | ✅ auto: the three expected lines, `made-up` absent from output |
| 3 | Google is configured by a Desktop client file that names Google's own addresses | `. "$TEMP/miles-pr254/env.sh"; check google desktop` | `desktop: True [] None` | cli | ✅ auto: `desktop: True [] None` |
| 4 | Any other client file is refused: a Web client, one holding both kinds, a foreign sign-in or token address, or one that isn't JSON | `. "$TEMP/miles-pr254/env.sh"; check google web both sign-in-elsewhere token-elsewhere not-json` | Five lines, one per name in that order, each ending `False ['google_oauth_client.json'] invalid`. No traceback, and `made-up-secret` appears nowhere | cli | ✅ auto: five `invalid` lines in order, no traceback, secret absent |
| 5 | A private folder inside the repo but outside `private/` is refused (this names a folder that doesn't exist, and creates nothing) | `. "$TEMP/miles-pr254/env.sh"; check unsafe; git status --short docs` | `google: False ['google_oauth_client.json'] unsafe_private_dir`, then `token: False`. Without the folder check the reason would be `missing`. `docs/made-up-folder` isn't listed | cli | ✅ auto: `unsafe_private_dir` then `token: False`; `docs/made-up-folder` absent from git status and disk |
| 6 | A saved token counts only when it is for exactly read-only calendar access | `. "$TEMP/miles-pr254/env.sh"; check token read-only full-access both-scopes` | Three lines: `read-only: True`, `full-access: False`, `both-scopes: False` | cli | ✅ auto: `read-only: True`, `full-access: False`, `both-scopes: False` |
| 7 | The cases that are hard to set up by hand hold: links into the repo, a failing folder check, an unreadable file, and no secret in any result, log or console output | `uv run --frozen pytest -q tests/test_calendar_sources.py tests/test_calendar_imports.py; echo "exit $?"` | Every test passes and the last line is `exit 0` | cli | ✅ auto: 90 passed, `exit 0` |

### Verification run
- Commit: 6f98ca4 · Date: 2026-12-23 · Result: PASS
- ✅ 7 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

Yes, once Verify passes. No further changes suggested.
