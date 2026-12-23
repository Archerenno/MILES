# PR #273: Fake-provider start script for the calendar

Issue #171 (task T17 of epic #5). Plan: `plan/issue-171-fake-provider-start.md`.

## 1. Criticality
Criticality: low

- Technical risk: low. This is a developer tool and its tests; nothing under `src/` or `frontend/` changes. The worst plausible fault is the script running on the owner's real database and filling it with invented events, which reverting the PR would not undo. Three things prevent it: both paths must be named, both must resolve to somewhere inside the computer's temporary folder, and both must be outside the checkout. Tests cover the missing, outside and relative path cases.
- Design decisions: low. None (§3); the product behaves exactly as before.
- Considered higher: med, because the documented Git Bash command is only run by the testing table. It didn't apply: every acceptance criterion in the issue has an automated test, including one that starts the script as a separate process.
- Criteria resting only on testing-table rows: none of the issue's criteria. Row 1 is the only check that the documented command, as typed in Git Bash, works.

## 2. What shipped

### 2.1 A way to see the calendar with data
Until now, seeing the calendar with events in it needed a real calendar account. That made manual checks and screenshots impossible without credentials and private data. `npm run fake-calendar` now starts the real MILES server with two made-up calendars, one for work and one for personal life. Everything after the calendar account is the real code: the pull, the database, the routes and the served UI. No calendar service is contacted.

There are 14 events, seven per calendar, all in the current Monday-to-Sunday week whatever day it is run. They cover the awkward cases a calendar screen must handle: all-day, several days long, crossing midnight, free, tentative, unanswered, a very long title and an empty title. Each pull returns the same events, so refreshing doesn't make them vanish.

The script is `tests/fake_calendar_server.py`, beside the fake-Claude one, so it isn't part of the product. A test fails if anything under `src/` mentions it.

### 2.2 Refusing unsafe places
The script won't start unless `MILES_DB_PATH` and `MILES_PRIVATE_DIR` are both set, and the message names whichever is missing. It also refuses a path outside the temporary folder, and it ignores any Claude key or iCloud password in the environment. It checks the port before writing anything, so a failed start leaves no files.

### 2.3 Compared with the plan
Built as planned, with no divergence. Approved in one review round.

## 3. Design decisions
None. Nothing a user of MILES experiences has changed.

## 4. Technical notes

- **Shared safety checks.** The script reuses `fake_settings` from the fake-Claude script instead of copying it, so a new setting needs adding in one place only.
- **Planner assumptions (`ASSUMED:`), all built as written:**
  - The paths must be in the temporary folder and outside the checkout. The issue only asked for them to be set.
  - "Around today" means the current week, with some events on today itself.
  - The port is a `--port` option, default 8765, as in the fake-Claude script. `MILES_PORT` has no effect.
  - Automatic pulling stays on, so screenshots have data without a refresh.
- **Known gaps, neither blocking (recorded in `docs/TODO.md`):**
  - An impossible port such as `--port 70000` gives a Python traceback instead of a plain message. Nothing is started or written. The fake-Claude script does the same.
  - The checks trust the computer's `TEMP`/`TMP` setting. If that were pointed at a folder holding another checkout, that checkout's files would count as temporary. The fake-Claude script has the same gap.

## 5. Check before merging

- The reviewer could not run the live `npm run fake-calendar` command, because auto mode blocked the combined command. Verify should run row 1 in Git Bash, using temporary paths only.
- There is no calendar screen yet, so the events can only be checked through the API for now.

## 6. Docs updated

- `docs/TESTING_AND_EVALUATION.md`: new §54 with the rows below, linked from "Local verification setup", where the build had already added the start command.
- `docs/architecture.md`: the command table and the note on fake start scripts now cover this one.
- `docs/setup/local-setup.md`: the command is in the list.
- `docs/TODO.md`: the two gaps in §4.

## 7. Manual testing for this branch

Run everything in Git Bash from the worktree root, after `npm run setup`. All paths are temporary and all events invented. Port 8765 must be free before row 1. Leave row 1's server running for rows 2 to 8, then stop it with Ctrl+C and delete the `miles-calendar` folder in the temporary folder. In rows 2 and 3, type `\|` as a plain pipe.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The documented command starts MILES on a temporary folder | In one terminal: `MILES_DB_PATH="$TEMP/miles-calendar/miles.db" MILES_PRIVATE_DIR="$TEMP/miles-calendar/private" npm run fake-calendar`. In another, once it is up: `curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8765/api/health` | The first prints `Invented calendars only. Database: ` with a path ending `miles-calendar\miles.db` inside the computer's temporary folder, then `MILES is at http://127.0.0.1:8765 (Ctrl+C to stop)`. The second prints `200` | cli | ✅ auto: both startup lines, database under `%TEMP%\miles-calendar\miles.db`; health `200` |
| 2 | After a refresh, this week holds all the invented events from both workspaces | `curl -s -w " %{http_code}\n" --json "{}" http://127.0.0.1:8765/api/calendar/refresh; sleep 3; MON=$(date -d "-$(( $(date +%u) - 1 )) days" +%F); END=$(date -d "$MON +7 days" +%F); curl -s "http://127.0.0.1:8765/api/calendar/events?start=$MON&end=$END" > "$TEMP/miles-calendar/week.json"; grep -o '"workspace":"[a-z]*"' "$TEMP/miles-calendar/week.json" \| sort \| uniq -c` | A status body ending `202`, then `7 "workspace":"personal"` and `7 "workspace":"work"` | cli | ✅ auto: status body ending `202`; 7 personal, 7 work |
| 3 | The awkward kinds of event are there | After row 2: `for t in '"title":""' '"shows_as":"free"' '"response":"tentative"' '"response":"needs_action"' '"all_day":true' 'Overnight storm watch' 'while the keeper is away'; do echo "$t $(grep -oF "$t" "$TEMP/miles-calendar/week.json" \| wc -l)"; done` | Seven lines ending `1`, `1`, `1`, `1`, `4`, `1`, `1` in that order | cli | ✅ auto: counts `1`, `1`, `1`, `1`, `4`, `1`, `1` |
| 4 | A second refresh keeps the events | Run row 2's command again | The same output as row 2 | cli | ✅ auto: same as row 2: `202`, 7 personal, 7 work |
| 5 | Without the variables it refuses and names both | `env -u MILES_DB_PATH -u MILES_PRIVATE_DIR npm run fake-calendar; echo "exit $?"` | `error: set MILES_DB_PATH and MILES_PRIVATE_DIR to a place in the temporary folder first`, then a last line `exit 2` | cli | ✅ auto: error named both variables, `exit 2` |
| 6 | With one missing, only that one is named | `env -u MILES_PRIVATE_DIR MILES_DB_PATH="$TEMP/miles-calendar-b/miles.db" npm run fake-calendar; echo "exit $?"; ls -d "$TEMP/miles-calendar-b"` | `error: set MILES_PRIVATE_DIR to a place in the temporary folder first`, then `exit 2`, then `ls` reports no such folder | cli | ✅ auto: error named only `MILES_PRIVATE_DIR`, `exit 2`, no folder |
| 7 | A port in use is reported and nothing is written | With row 1 running: `MILES_DB_PATH="$TEMP/miles-calendar-b/miles.db" MILES_PRIVATE_DIR="$TEMP/miles-calendar-b/private" npm run fake-calendar; echo "exit $?"; ls -d "$TEMP/miles-calendar-b"` | `error: port 8765 on 127.0.0.1 is not available`, then `exit 2`, then `ls` reports no such folder | cli | ✅ auto: port 8765 not available, `exit 2`, no folder |
| 8 | `--port` picks another port | In a third terminal: `MILES_DB_PATH="$TEMP/miles-calendar-c/miles.db" MILES_PRIVATE_DIR="$TEMP/miles-calendar-c/private" npm run fake-calendar -- --port 8799`, then elsewhere `curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8799/api/health`. Stop it with Ctrl+C and delete the `miles-calendar-c` folder | `MILES is at http://127.0.0.1:8799 (Ctrl+C to stop)`, then `200` | cli | ✅ auto: `MILES is at http://127.0.0.1:8799`, health `200`; stopped and folder deleted |
| 9 | The product has no trace of the script | `git grep -n -i -e fake_calendar -e fake-calendar -- src frontend/src; echo "exit $?"` | Only `exit 1` | cli | ✅ auto: no matches, `exit 1` |
| 10 | The automated tests pass, including refusal of a path outside the temporary folder | `uv run --frozen pytest -q tests/test_fake_calendar_server.py; echo "exit $?"` | Every test passes and the last line is `exit 0` | cli | ✅ auto: 25 passed, `exit 0` |

### Verification run
- Commit: 11feaf6 · Date: 2026-12-23 · Result: PASS
- ✅ 10 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?
Yes, once Verify passes. No further changes suggested; the gaps in §4 can wait.
