# PR #266: the calendar pulls itself when it is due

Issue #163 (T9 of epic #5). Plan: `plan/issue-163-scheduler.md`. PR: https://github.com/Archerenno/My-Life---A-personal-system-manager/pull/266

## 1. Criticality
Criticality: med

- Technical risk: med. It adds a task to the start and stop of the whole app, which every feature shares. If it were wrong, the calendar could go stale, be asked too often, or MILES could be slow to close. The worst case is repeated tries of a wrong password, which could get the owner's account locked (§4.1). No real provider exists yet, so none of this can happen today, and reverting the PR puts everything right: it stores nothing new.
- Design decisions: med. MILES starts acting on its own for the first time (§3.1), but only in the calendar, and nothing is visible until a real provider lands.
- Considered higher: high, because this is MILES's first automatic outside traffic. It didn't apply: a pull only reads, no provider is built so nothing is sent, and the calendar doesn't yet work end to end.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Staying current without being asked
Until now a calendar was pulled only when something asked for a refresh. MILES now checks as soon as it starts and then about once a minute, and pulls each calendar source that is due (`miles.calendar.scheduler`). It compares clock times and never counts waiting time, so a computer that was asleep catches up at the next check.

### 2.2 When a source is due
A source that is set up is pulled when all of these hold:

- It has never succeeded, or its last success is at least 1 hour old.
- It was last tried at least 15 minutes ago, so a failing service isn't asked every minute.
- Its sign-in hasn't been refused since MILES started, because only the owner can fix that.

If a pull is already running, the check starts nothing.

### 2.3 Failures, starting and stopping
An error in a check is logged by its type only, never its text, and the next check still runs. With no source set up, the task doesn't start at all. On closing, the task is cancelled first, a check under way gets up to half a second, and then the running pull gets its existing moment to end. That way nothing uses the database after it closes.

### 2.4 Compared with the plan
Built as planned, with no divergence. It was approved in one review round.

## 3. Design decisions

### 3.1 MILES pulls the calendar on its own
Component: the calendar service, a supporting part that later screens and planning build on. Before, a pull needed a request. After, once a real provider exists, events are normally no more than about an hour old while MILES is open, and nothing runs while it is closed. The issue chose this, the limits and the lack of a setting for them.

### 3.2 A wrong password is tried once per start
After a refusal, MILES waits for the owner: one try per start and one per manual refresh. If the refresh hits the same wrong password, automatic pulls stay stopped. That last detail is the planner's `ASSUMED:`, based on scope §6.8 item 43. The alternative, letting any refresh restart the automatic tries, would repeat a bad password.

### 3.3 Setting the clock back delays pulls
Stored times are compared as they are. If the computer's clock is set back, a source waits until the clock passes those times again, or for a manual refresh. This is the planner's `ASSUMED:`; the scope says only "at least N old".

## 4. Technical notes

### 4.1 Attempts and refusals are also remembered in memory
If the database can't be written, the stored times don't move, and a source would look due every minute. A refused password could then be sent again and again. So the pull thread's owner (`Coordinator`) also remembers this run's last attempt and any refusal. A restart forgets them, which gives the "once per start" behaviour. The pull's result gained a `sign_in_refused` flag, left out of equality checks, so the refusal survives a failed write.

### 4.2 The check runs off the main loop
It reads the database, so it runs in a worker thread and can't freeze the API.

### 4.3 Tests that use fake calendars switch it off
`create_app` has a new test-only option, `calendar_auto_pull`. The shared `calendar_app` and the other fake-provider test apps set it to `False`, because an automatic pull would otherwise race with the pulls they start.

### 4.4 Gotcha for the Google sign-in task (T16)
The pull after a sign-in must use `refresh`, and must handle its `False` answer when another pull is running. Otherwise Google stays stopped after a good sign-in. Recorded in `docs/TODO.md`.

## 5. Check before merging
Nothing blocks the merge. Two choices are worth a yes or no when convenient: §3.2 and §3.3. The reviewer's one minor note, a test whose name promises more than it checks, is in `docs/TODO.md`; another test covers the missing part.

## 6. Docs updated
- `docs/architecture.md`, `README.md`: updated by the builder, as the issue asked. Checked against the code; no change needed.
- `docs/TESTING_AND_EVALUATION.md`: new section 49. Section 47's script now switches automatic pulls off, or its counts would be wrong.
- `docs/TODO.md`: the note written for #163 is reduced to what still holds. Added the T16 gotcha, the two choices to confirm and the misnamed test.

## 7. Manual testing for this branch

The one-time setup (the `check` script) is in section 49 of `docs/TESTING_AND_EVALUATION.md`. Run it first, from the worktree root in Git Bash.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A source that never succeeded is pulled straight after start, then again once its last success is an hour old, not before | `. "$TEMP/miles-pr266/env.sh"; check hourly` | `+0 min, pulls: 1`, `+59 min, pulls: 1`, `+1 min, pulls: 2` | cli | ✅ auto: `+0 min, pulls: 1`, `+59 min, pulls: 1`, `+1 min, pulls: 2` |
| 2 | A source that just failed is tried again after 15 minutes, not before | `. "$TEMP/miles-pr266/env.sh"; check failed` | `+0 min, pulls: 1`, `+14 min, pulls: 1`, `+1 min, pulls: 2` | cli | ✅ auto: `+0 min, pulls: 1`, `+14 min, pulls: 1`, `+1 min, pulls: 2` |
| 3 | A refused password is tried once per start and once per manual refresh; a refresh that works brings automatic pulls back | `. "$TEMP/miles-pr266/env.sh"; check refused` | `+0 min, pulls: 1`, `+600 min, pulls: 1`, `refresh: True`, `+600 min, pulls: 2`, `restart`, `+600 min, pulls: 3`, `refresh: True`, `+0 min, pulls: 4`, `+60 min, pulls: 5` | cli | ✅ auto: all nine lines as expected, ending `+60 min, pulls: 5` |
| 4 | Restarting soon after a pull doesn't pull again; restarting with an hour-old success does | `. "$TEMP/miles-pr266/env.sh"; check restart` | `+0 min, pulls: 1`, `restart`, `+5 min, pulls: 1`, `restart`, `+60 min, pulls: 2` | cli | ✅ auto: `pulls: 1`, restart, `+5 min, pulls: 1`, restart, `+60 min, pulls: 2` |
| 5 | No second pull starts while one runs, however long it takes | `. "$TEMP/miles-pr266/env.sh"; check slow` | The first two lines are `+0 min, pulls: 1` and `+120 min, pulls: 1`. After the slow pull ends, the third is `+0 min, pulls: 2`, because its age counts from when it began | cli | ✅ auto: `+0 min, pulls: 1`, `+120 min, pulls: 1`, `+0 min, pulls: 2` |
| 6 | An error in a check is logged by its class name only, and MILES and later checks carry on | `. "$TEMP/miles-pr266/env.sh"; check error` | `log: the calendar check failed: KeyError`, `+0 min, pulls: 1`, `health: 200`. `made-up-secret` appears nowhere | cli | ✅ auto: `log: the calendar check failed: KeyError`, `pulls: 1`, `health: 200`, no `made-up-secret` in output |
| 7 | The switch for tests stops all automatic pulls | `. "$TEMP/miles-pr266/env.sh"; check off` | `+600 min, pulls: 0` | cli | ✅ auto: `+600 min, pulls: 0` |
| 8 | MILES stops promptly during a stuck automatic pull | `. "$TEMP/miles-pr266/env.sh"; check stop` | `stopped within 3 seconds: True` | cli | ✅ auto: `stopped within 3 seconds: True` |
| 9 | The automated tests pass, including that no task starts with nothing set up and that the task is cancelled before the pull thread | `uv run --frozen pytest -q tests/test_calendar_scheduler.py tests/test_calendar_service.py; echo "exit $?"` | Every test passes and the last line is `exit 0` | cli | ✅ auto: 51 passed, `exit 0` |

### Verification run
- Commit: 5b98278 · Date: 2026-12-23 · Result: PASS
- ✅ 9 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation
Ready to merge once the rows in §7 are verified. No further changes suggested.
