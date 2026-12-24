# PR #315: keep pulling the calendar after the clock is set back

Issue #277. Plan: `plan/issue-277-calendar-clock-set-back.md`.

## 1. Criticality
Criticality: med

- Technical risk: low. It is a small bug fix inside the calendar package, with regression tests for each behaviour. If it were wrong, the calendar would either go out of date again or be fetched too often. Pulls only read the owner's calendars, and the stored copy can be rebuilt by pulling again, so reverting the PR would put things right.
- Design decisions: low. It restores what the owner already expects, a calendar that keeps itself up to date (§3.1). The hourly and 15-minute limits and the sign-in rule stay as they were.
- Considered higher: med, because no automated test covers the criterion that the `docs/TODO.md` entry is updated. It doesn't apply, because that is a text edit with no behaviour, visible in the diff.
- Criteria resting only on testing-table rows: none
- Raised from low to med by the /autoship floors: the assumption that the in-memory attempt times follow the same rule (§3.3) changes behaviour the owner can notice, because it decides whether the calendar recovers without a restart. Both axes stay low.

## 2. What shipped

### 2.1 The problem
MILES fetches each calendar about once an hour, and waits 15 minutes after a try that failed. It decides by comparing the current time with the stored times of the last success and the last try. If the computer's clock was ahead during a pull and was then corrected, those stored times were in the future. MILES read that as "pulled less than an hour ago" until the clock caught up, which could take weeks. Nothing was logged, no error was shown, and a restart didn't help.

### 2.2 The fix
A time later than now can't be right, so it no longer holds a pull back. The next check, at most about a minute later, pulls the calendar. That rewrites the time of the last try, and a complete pull also rewrites the time of the last success. If only one of the two times is in the future, the other still counts as before. The rule is in `is_due` (`src/miles/calendar/due.py`).

### 2.3 Built compared with planned
No divergence. The plan goes further than the fix suggested in the issue in two places, both in `pull_due` (`src/miles/calendar/service.py`); see §4.1 and §4.2.

## 3. Design decisions

### 3.1 Automatic calendar updates recover by themselves
- **Component:** the calendar's background updates. The calendar screen relies on them, but no core flow changes.
- **Before:** after a clock correction, the calendar silently went out of date until the clock passed the old time or the owner refreshed by hand.
- **After:** it updates within about a minute, and then hourly as usual.
- **Who chose:** the issue. This replaces the clock half of an "Owner to confirm" entry in `docs/TODO.md`.

### 3.2 No tolerance for small clock changes
Any time later than now counts as in the future, even by a second. The planner chose this as an `ASSUMED:`, because the issue asks for it and a small step back costs only one extra pull. A tolerance of a few minutes would avoid that pull but add a rule to maintain.

### 3.3 The same rule for the times kept in memory
MILES also remembers its tries in memory, in case one can't be stored. The planner applied the same rule to those as an `ASSUMED:`, so the owner doesn't have to restart MILES to recover.

## 4. Technical notes

### 4.1 Future times are dropped before the later try is chosen
MILES uses the later of the stored and the remembered try. If a future stored time couldn't be overwritten, for example because writing the status failed, it would always win and then be ignored. The real recent try would be hidden and the calendar would be fetched every minute. So future times are removed first.

### 4.2 The clock is read after the times
A pull that begins during the check would otherwise have a time slightly later than "now" and look like a leftover from a wrong clock. Reading the clock last prevents that. A comment in the code says so, because moving the line back would look harmless.

### 4.3 The shown update time isn't corrected
The calendar's status line shows the stored time of the last success. After a clock correction it can show a future time until the next complete pull rewrites it, normally within about a minute. If pulls keep failing, it stays. This was already so before this PR.

## 5. Check before merging
- Nothing blocks the merge. To disagree with an assumption, see §3.2 and §3.3.
- Verify was skipped. While updating the manual test script, Summarize ran all its modes once in the cloud sandbox and every output matched the table. That is not a Verify run, so the rows stay `pending`.
- CI (frontend and backend) passed at 0e66165. In the cloud sandbox only, two `test_outside_socket_connection_is_refused[ipv6-*]` tests fail, because it has no IPv6.

## 6. Docs updated
- `docs/architecture.md`: the "Automatic calendar pulls" row now has the rule for future times.
- `docs/TESTING_AND_EVALUATION.md` §49: the script can set the clock back, and rows 10 to 14 cover this fix.
- `docs/TODO.md`: the implementation already removed the clock half of the scheduler entry. The half about a refused password still waits for the owner. The entry on what the status row can miss now includes §4.3.

## 7. Manual testing for this branch

The setup script and how to read the output are in `docs/TESTING_AND_EVALUATION.md` §49. Run its setup block first. The row numbers are the ones used there. Rows 1, 2, 3 and 9 check that existing behaviour didn't change.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A source that never succeeded is pulled straight after start, then again once its last success is an hour old, not before | `. "$TEMP/miles-pr266/env.sh"; check hourly` | `+0 min, pulls: 1`, `+59 min, pulls: 1`, `+1 min, pulls: 2` | cli | pending |
| 2 | A source that just failed is tried again after 15 minutes, not before | `. "$TEMP/miles-pr266/env.sh"; check failed` | `+0 min, pulls: 1`, `+14 min, pulls: 1`, `+1 min, pulls: 2` | cli | pending |
| 3 | A refused password is tried once per start and once per manual refresh; a refresh that works brings automatic pulls back | `. "$TEMP/miles-pr266/env.sh"; check refused` | `+0 min, pulls: 1`, `+600 min, pulls: 1`, `refresh: True`, `+600 min, pulls: 2`, `restart`, `+600 min, pulls: 3`, `refresh: True`, `+0 min, pulls: 4`, `+60 min, pulls: 5` | cli | pending |
| 9 | The automated tests pass, including that no task starts with nothing set up and that the task is cancelled before the pull thread | `uv run --frozen pytest -q tests/test_calendar_scheduler.py tests/test_calendar_service.py; echo "exit $?"` | Every test passes and the last line is `exit 0` | cli | pending |
| 10 | After the clock is set back 30 days while MILES runs, the source is pulled at once, and then hourly again | `. "$TEMP/miles-pr266/env.sh"; check back` | `+0 min, pulls: 1`, `-43200 min, pulls: 2`, `+59 min, pulls: 2`, `+1 min, pulls: 3` | cli | pending |
| 11 | The same when MILES was closed while the clock was set back | `. "$TEMP/miles-pr266/env.sh"; check back-restart` | `+0 min, pulls: 1`, `restart, -43200 min`, `+0 min, pulls: 2` | cli | pending |
| 12 | When only the last attempt is in the future, a real success less than an hour old still holds the pull back | `. "$TEMP/miles-pr266/env.sh"; check back-success` | `+0 min, pulls: 1`, `+43200 min, pulls: 2` (this one fails), `-43170 min, pulls: 2`, `+29 min, pulls: 2`, `+1 min, pulls: 3` | cli | pending |
| 13 | When only the last success is in the future, a failed attempt still holds the pull back for 15 minutes | `. "$TEMP/miles-pr266/env.sh"; check back-attempt` | `+0 min, pulls: 1`, `-43200 min, pulls: 2` (this one fails), `+14 min, pulls: 2`, `+1 min, pulls: 3` | cli | pending |
| 14 | A refused password still stops automatic pulls after the clock is set back | `. "$TEMP/miles-pr266/env.sh"; check back-refused` | `+0 min, pulls: 1`, `-43200 min, pulls: 1` | cli | pending |

### Verification run
- Skipped (--skip-verify)

## 8. Ready to merge?
Yes. The review approved it in round 1 and every acceptance criterion is met. No further changes suggested.

## Cloud handoff
Issue: #277
PR: #315
Branch: feat/issue-277-calendar-clock-set-back
Base: main
Plan: plan/issue-277-calendar-clock-set-back.md
Reviewed: 91d56164e98e46b78a35deee8e23c6a0efddb4a3
Needs Verify: none
