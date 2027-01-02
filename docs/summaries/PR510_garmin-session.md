# PR #510: the locked-down Garmin session

Issue #452, task T3 of epic #411. Plan: `plan/issue-452-garmin-session.md`. Approved by the reviewer, most recently at f51c97f.

## 1. Criticality
Criticality: med
Rated: f51c97f720cc70292f853f0d640b459e7eddb884

- Technical risk: med. This is the code that will use the Garmin key, and that key also opens sleep, weight and other health data. A mistake could send the key or a run's location somewhere it shouldn't go, or leave the owner's runs out of date. Nothing in MILES calls the code yet, so merging it puts no real data at risk, and reverting it would put everything right. Three things make it med: it declares a new dependency, `requests`; later tasks build on it; and it took more than one review round.
- Design decisions: low. The owner sees no difference (§3).
- Considered higher: high, for privacy, because a leaked key stays leaked after a revert. It doesn't apply yet. Since #450 the owner can put a key in the settings, but nothing passes it to this code. The first task that does (T4 or T11) should be rated on this risk.
- Criteria resting only on testing-table rows: none
- Before the change: med. It stays med. Two small gaps are closed (§2.1), but the three reasons above still hold.

## 2. What was built

### 2.1 What was asked for, and what is different now
The owner paused this PR and then asked for it to be finished: merge `main`, complete anything left from the brief, and redo the review, summary and rating. Nothing in the brief was missing. What changed:
- **`main` is merged in.** It brings the settings for the Garmin key (#450). Only `docs/TODO.md` conflicted.
- **Every failure now has the right type.** If Garmin's token answer declared a text encoding that can't be used, a library error came out instead of a `GarminError`. The app could have shown an unexpected failure instead of a clear one. It is now "an answer MILES doesn't accept" (§2.4).
- **A safety habit is now tested.** Errors must keep no link to the original error, which could contain private data. The code already did this, but the old tests couldn't have noticed if a later edit broke it. Now they do.
- **One sentence in `docs/conventions/backend.md` is clearer** about which import guard it describes.

### 2.2 A narrow way to reach Garmin
MILES will read the owner's runs from Garmin with a personal key. Garmin's own Python client writes its token to a plain file and puts answers, which contain locations, into its error messages, so the epic chose not to use it. This PR adds a small replacement, `GarminSession` in `src/miles/garmin/provider.py`. It can send three requests to one fixed address: ask for a short-lived token, list running activities, and read one activity by its number. It refuses redirects and ignores proxy, `.netrc` and `GARMIN_*` settings on the computer, so none of them can send the key elsewhere.

### 2.3 The key and the token
The key is sent only when asking for a token. The token is kept in memory, never on disk, and is replaced when it has 5 minutes or less left. If Garmin refuses a token during a read, MILES asks for one new token and tries once more. A second refusal means the key itself is no longer accepted.

### 2.4 Failures that reveal nothing
Every failure becomes one of three kinds: the key was refused, Garmin can't be reached for now, or Garmin gave an answer MILES doesn't accept. The error carries that kind, a technical class name and, if Garmin sent one, how long to wait. It never carries the key, the token or any part of the answer.

### 2.5 Reading the list
Runs are read 50 at a time, for at most 10 pages, and a run that appears twice is kept once. The result says whether everything was read, because a later task must not treat a run as deleted after an incomplete read. No new request starts once 120 seconds have passed.

### 2.6 Compared with the plan
Built as planned. Turning the answers into stored runs, the check command and use by the app belong to later tasks (T11, T4 and T12).

## 3. Design decisions
None. Nothing the owner sees or does changes.

## 4. Technical notes

### 4.1 It has never met the real Garmin
Every test uses invented answers. If Garmin's addresses, token form or statuses differ from its documentation, pulls would fail with an error rather than store wrong runs. The check command (T4) is the first real contact, and `docs/TODO.md` lists what it should confirm.

### 4.2 The check command needs one addition
T4 is meant to print the HTTP status of each request, and the session doesn't give statuses out yet.

### 4.3 Limits of the tests on private values
Tests look for an invented key, token, name and location in web addresses, error text, tracebacks and logs. The log search covers only a successful pull, not a failed one. The risk is small: this code logs nothing itself, and the two libraries under it are held to warnings and above.

### 4.4 Details the plan assumed
- A 408 counts as "can't be reached", like other timeouts.
- Any other unexpected status is "rejected", including a 403 on a read and a 404 from the token address. If Garmin answers a refused key with a 403 on reads, the owner would be told the wrong reason.
- A token answer that isn't one unbroken run of visible ASCII characters is rejected.
- A token whose end can't be read is used for one pull only.
- The waiting time may be seconds or a date. Anything else is ignored.

### 4.5 Limits to know about
- If Garmin issued tokens with 5 minutes or less left, every read would ask for a new one. That at most doubles the requests, and the 120 seconds still apply. T4 should check how long a token lasts.
- On a network that needs a proxy, Garmin can't be reached, because proxy settings are ignored on purpose.
- The 120 seconds are checked before each request and don't cut one short, so a pull can run past them by one request.
- `requests` was already installed through other packages. Declaring it adds no package.

## 5. Check before merging
- **Real Garmin is untested** (§4.1). This can't be checked until T4 exists and the owner has a key.
- **Checks.** CI passes on f51c97f. On the cloud machine, `npm run check` stops with 2 failing iCloud calendar tests. Both pass without that machine's proxy settings, and `docs/TODO.md` already records the cause. Lint, the typecheck, the frontend tests and the build pass when run separately.
- **Verify hasn't run on the table in §7.** I ran all seven commands on Linux for this summary and got the expected output. They haven't been run in Git Bash on Windows, and I didn't run row 7 of `garmin-package.md` again.

## 6. Docs updated
- `docs/architecture.md`: the import rule now allows `requests` in one module, and the table of where code goes names the session. It no longer says the session is the only code that holds the key, because the settings hold it too since #450.
- `docs/conventions/backend.md`: the same import rule, how to use the session, and the clearer sentence from §2.1.
- `docs/TODO.md`: the finished T3 entry and the undeclared `requests` note are gone, and so are the two gaps now closed. Two entries for T4 remain, for §4.1 and §4.2, and the first now includes how long a token lasts.
- `docs/manual-tests/garmin-package.md`: row 7 matches the new rule. Its script now also prints the line that names the offending file, because the old filter hid it once one importer was allowed.
- `docs/manual-tests/garmin-session.md` (new) and section 74 of `docs/TESTING_AND_EVALUATION.md`: the rows below. Row 5 and its script now cover the unusable text encoding.

## 7. Manual testing for this branch

Run the setup block in [`manual-tests/garmin-session.md`](../manual-tests/garmin-session.md) first, in Git Bash from the worktree root. Nothing contacts Garmin. Row 7 of [`manual-tests/garmin-package.md`](../manual-tests/garmin-package.md) also changed and can be run again with that file's own setup block.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A pull sends only the token request and the reads, to one address, with time limits | `uv run python "${TEMP:-/tmp}/miles-pr510/check.py" pull` | `1 runs, complete`, `sent: POST GET`, `found`. Then one `POST` line ending `ApiKey` and two `GET` lines ending `Bearer`, all to `https://personal.connectapi.garmin.com`. Then `timeouts: {(10.0, 30.0)}` | cli | pending |
| 2 | A proxy setting has no effect, the key goes only to the token address, and nothing private is shown | `HTTPS_PROXY=http://127.0.0.1:9 uv run python "${TEMP:-/tmp}/miles-pr510/check.py" pull` | `proxies: [{}, {}, {}]`, `key in headers: [True, False, False]`, `loggers: ['WARNING', 'WARNING']` and `private values shown: []` | cli | pending |
| 3 | Only a whole-number activity id is sent, and a missing activity isn't an error | `uv run python "${TEMP:-/tmp}/miles-pr510/check.py" ids` | `an activity id is a whole number` five times, then `None` | cli | pending |
| 4 | A redirect is refused and not followed | `uv run python "${TEMP:-/tmp}/miles-pr510/check.py" redirect` | `Garmin request failed (rejected: HTTPError)` twice, followed by `sent: POST` the first time and `sent: POST GET` the second | cli | pending |
| 5 | Each kind of failure gets its category, and a 401 on a read gets one new token | `uv run python "${TEMP:-/tmp}/miles-pr510/check.py" failures` | Token address: 400 `rejected`, 401 and 403 `key_refused`, 429 and 503 `unreachable`, unusable charset `rejected: UnicodeError`, each with `sent: POST`. List: 400, 403 and 404 `rejected`; 401 `key_refused` with `sent: POST GET POST GET`; 429 and 503 `unreachable`; not JSON `rejected: JSONDecodeError`. Every list failure except 401 has `sent: POST GET` | cli | pending |
| 6 | The token is used again until 5 minutes before its end | `uv run python "${TEMP:-/tmp}/miles-pr510/check.py" renew` | `1 runs, complete`, `sent: POST GET`, `699 seconds later, sent: GET`, `700 seconds later, sent: POST GET` | cli | pending |
| 7 | Reading stops after 10 pages and says it isn't complete; nothing is sent after 120 seconds | `uv run python "${TEMP:-/tmp}/miles-pr510/check.py" limits` | `500 runs, incomplete`, `sent: POST` followed by `GET` ten times, `Garmin request failed (unreachable: TimeLimit)`, `sent: POST GET GET` | cli | pending |

### Verification run
- Skipped (this is a cloud run, which never runs Verify; /autoship-land runs it on the laptop)

## 8. Ready to merge? / Suggested further changes?
Ready to merge once Verify and the deeper review that a med rating calls for have passed. No change is needed on this branch. §4.2 can wait for T4, because nothing uses this code before then.

## Cloud handoff
Issue: #452
PR: #510
Branch: feat/issue-452-garmin-session
Base: main
Plan: plan/issue-452-garmin-session.md
Reviewed: 476433617bf86ec08096759c88e5b196390c6d13
Needs Verify: none
