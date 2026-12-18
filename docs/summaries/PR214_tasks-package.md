# PR #214: the `miles.tasks` package (issue #180)

Plan: `plan/issue-180-tasks-package.md`. Epic: #6 (ML-05, tasks core), task T2. Review: approved in the first round.

## 1. Criticality
Criticality: med

- Technical risk: med. This is a small new package that nothing in MILES calls yet. It is med because two acceptance criteria have no automated test (the list of files that must not change, and the docs), and because it changes the shared test setup in `tests/conftest.py`. The part that matters most is the clock: if it were wrong, later task features would show tasks as due or overdue on the wrong day. It stores nothing and sends nothing, so reverting the PR would put everything right.
- Design decisions: low. The owner sees no change (§3).
- Considered higher: high, because every due-date rule of ML-05 will rest on this clock. It doesn't apply: no real data is touched, a revert leaves no damage, and the owner's picture of MILES doesn't change until tasks themselves work.
- Criteria resting only on testing-table rows: 9, 10

## 2. What was built, compared with the plan

The build matches the plan. No divergence was found, and the review declined nothing. Four small parts were added, and two automated checks guard them.

### 2.1 One source of "today"

MILES stores times in UTC, and the UTC date can differ from the owner's date for many hours of the day. Task rules that used the UTC date would call a task overdue on the wrong day. `Clock` (`src/miles/tasks/clock.py`) answers "what is today?" with the date in the computer's own time zone, so a new day starts at local midnight. It also gives the current instant in UTC for timestamps. There is no time zone setting; the clock asks the computer each time.

`FixedClock` is a version set by hand that never looks at the real time. Tests use it to say "pretend it is 3 June 2031" and then move to another day. It sits with the product code, not the tests, because a later task passes it to the app.

### 2.2 One task request at a time

Reordering a list means reading the positions and then writing new ones. Two requests doing that at once could spoil the order. The epic's answer is to let only one task request run at a time. `TasksRuntime` (`src/miles/tasks/runtime.py`) holds the lock for this, together with the clock. Nothing takes the lock yet: T11 (#189) connects it to the app.

### 2.3 One kind of error

When a task rule refuses something, it raises `TaskError` (`src/miles/tasks/errors.py`) with a status number, a short code and one fixed sentence. The sentence must never quote what the owner typed. Task logic can therefore report a problem without knowing about web requests; T11 turns the error into MILES's standard error answer.

### 2.4 Two automated guards

These fail the test suite if later work breaks the package's rules:

- **Imports** (`tests/test_tasks_imports.py`): from MILES, task code may use only the settings, the database layer and itself. It can't depend on the web layer, the window or another service package, so it can run with no window open.
- **Time** (`tests/test_tasks_time_guard.py`): no task file except the clock may read the system time directly. The two future task route files are covered as soon as they exist.

Both are also tested against deliberately bad code, to show that they do catch it.

## 3. Design decisions

None that the owner can experience. "A day starts at local midnight, in the computer's time zone" was set by the epic scope. This PR builds it, and the owner will first notice it when due dates work.

## 4. Technical notes

### 4.1 The lock can't be taken twice

It is a plain lock because a web request may take it on one worker thread and release it on another, which a re-entrant lock forbids. The cost is that code which already holds it and takes it again would hang, and the owner would see task actions stop responding until MILES restarts. The rule, written in the code, is that only T11's one request step takes it, never the task logic.

### 4.2 Gaps in the time guard

The guard misses `time.time()`, `date.fromtimestamp(...)` and names brought in with `from datetime import *`. The reviewer marked this as optional. It also skips assignments such as `d = date`, on purpose. If such a read slipped in, a task could use a different "today" from the rest. Nothing does this today. §7.3 proposes a follow-up.

### 4.3 The planner's assumptions

The plan lists 13 `ASSUMED:` lines. The planner said none changes visible behaviour or stored data, and the diff agrees: they cover names, file locations and test details. Two affect later work:

- `miles.tasks` may not use `miles.privatefiles`, although `miles.ai` may.
- The few lines that convert to local time are repeated in other packages, not shared, because service packages can't import each other.

### 4.4 Nothing else changes

There is no new dependency, setting, database table or web address.

## 5. Check before merging

1. **Conflict with `main` in `README.md`.** PR #149 changed the same part of "Backend conventions": the "API." bullet and the bullets after it. A trial merge shows this is the only conflicting file. Resolve it just before merging, by keeping both sides:
   - The "API." bullet keeps this branch's sentence naming `miles.tasks`, and `main`'s ending about `SettingsDep`, `/docs` and `/redoc`.
   - Both new bullets stay: "API errors." from `main` and "Today and the clock." from this branch.
2. **Run `npm run check` again after resolving it.** CI is green on this branch (backend and frontend), but it hasn't run together with #149.

## 6. Manual testing for this branch

Run everything in Git Bash from the worktree root, after `npm run setup`. No row needs the app running. All values are made up. Rows 6 to 8 create a temporary file in `src/` and delete it again, so run them one at a time, with no other test run going. Afterwards `git status --short src` must print nothing.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | "Today" changes at local midnight, not UTC midnight | `uv run python -c $'from datetime import UTC, datetime, timedelta, timezone\nfrom miles.db import base\nfrom miles.tasks.clock import Clock\nc = Clock(timezone(timedelta(hours=13)))\nfor t in ((10, 59, 59), (11, 0, 1), (23, 59, 59)):\n    base.utc_now = lambda: datetime(2031, 6, 2, *t, tzinfo=UTC)\n    print(c.now().isoformat(), c.today())'` | Three lines: `2031-06-02T10:59:59+00:00 2031-06-02`, `2031-06-02T11:00:01+00:00 2031-06-03`, `2031-06-02T23:59:59+00:00 2031-06-03` | cli | pending |
| 2 | The normal clock uses the computer's own date | `date +%F; uv run python -c "from miles.tasks.clock import Clock; c = Clock(); print(c.today(), c.now().utcoffset())"` | The first line is the computer's date. The second is the same date, then `0:00:00` | cli | pending |
| 3 | The fixed clock gives the date it was set to, and can be moved | `uv run python -c $'from datetime import date\nfrom miles.tasks.clock import FixedClock\nc = FixedClock(date(2031, 6, 3))\nprint(c.today(), c.now().isoformat())\nc.move_to(date(2031, 6, 10))\nprint(c.today(), c.now().isoformat())'` | `2031-06-03 2031-06-03T12:00:00+00:00`, then `2031-06-10 2031-06-10T12:00:00+00:00` | cli | pending |
| 4 | Each runtime has its own lock, which keeps others out and can be released by another thread | `uv run python -c $'import threading\nfrom miles.tasks.runtime import TasksRuntime\na, b = TasksRuntime(), TasksRuntime()\nprint(type(a.clock).__name__, a.lock is b.lock)\na.lock.acquire()\nprint(a.lock.locked(), b.lock.locked(), a.lock.acquire(blocking=False))\nt = threading.Thread(target=a.lock.release)\nt.start(); t.join()\nprint(a.lock.locked())'` | `Clock False`, then `True False False`, then `False` | cli | pending |
| 5 | A task error carries its status, code and sentence | `uv run python -c $'from miles.tasks.errors import TaskError\ntry:\n    raise TaskError(409, "stale_order", "Synthetic sentence.")\nexcept TaskError as e:\n    print(e.status, e.code, e.detail)\n    print(e)'` | `409 stale_order Synthetic sentence.`, then `Synthetic sentence.` | cli | pending |
| 6 | The import guard fails on another service package | `echo "import miles.ai" > src/miles/tasks/_tmp.py; uv run pytest -q tests/test_tasks_imports.py tests/test_api_imports.py 2>&1 \| grep -e "Left contains" -e "^FAILED" -e passed; rm -f src/miles/tasks/_tmp.py` | Names `miles/tasks/_tmp.py: miles.ai`. The only failed test is `test_tasks_imports_only_the_lower_layers_and_itself_from_miles`. Ends with `1 failed, 39 passed` (a warning count and time may follow) | cli | pending |
| 7 | The time guard fails on a task file that reads the date itself | `printf 'from datetime import date\ndate.today()\n' > src/miles/tasks/_tmp.py; uv run pytest -q tests/test_tasks_time_guard.py 2>&1 \| grep -e "Left contains" -e "^FAILED" -e passed; rm -f src/miles/tasks/_tmp.py` | Names `miles/tasks/_tmp.py: datetime.date.today`. The only failed test is `test_no_guarded_file_reads_the_time`. Ends with `1 failed, 16 passed` (a warning count and time may follow) | cli | pending |
| 8 | The time guard covers a future task route file | `printf 'from datetime import date\ndate.today()\n' > src/miles/api/checklists.py; uv run pytest -q tests/test_tasks_time_guard.py 2>&1 \| grep -e "Left contains" -e "^FAILED" -e passed; rm -f src/miles/api/checklists.py` | Names `miles/api/checklists.py: datetime.date.today`. The only failed test is `test_no_guarded_file_reads_the_time`. Ends with `1 failed, 16 passed` (a warning count and time may follow) | cli | pending |
| 9 | No dependency, setting, route or pipeline file changed | `git fetch -q origin; git diff --quiet origin/main...HEAD -- pyproject.toml uv.lock .env.example src/miles/config.py tests/test_config.py src/miles/api .claude && echo unchanged` | Prints `unchanged` | cli | pending |
| 10 | The docs name the package and say where "today" comes from | `grep -c "^- \*\*Today and the clock\.\*\*" README.md; grep -o "miles.tasks. (guard: .tests/test_tasks_imports.py.)" README.md; grep -n "miles.tasks" docs/architecture.md; grep -c "fixed_clock" docs/architecture.md` | First `1`, then one line naming `miles.tasks` and its guard. Then seven numbered lines: the dependency rule, its table (two rows), "Where code goes" (three rows, for a service, today's date and a task error), and "Service packages" (one line). Last, `1` | cli | pending |

`docs/TESTING_AND_EVALUATION.md` has no rows for this behaviour yet, so Finish adds a new section and replaces nothing.

## 7. Proposed doc changes

Drafted here, applied by Finish & Cleanup.

### 7.1 Already in this PR

The issue asked for the `README.md` and `docs/architecture.md` changes, so they are on the branch. They need only the conflict resolution in §5.

### 7.2 `docs/TESTING_AND_EVALUATION.md`

Add a section "Manual Tasks Package Testing (dev/test-only)" and its line in "Contents". `main` ends at section 20 today, so it would be 21; use the next free number at merge time. Open it with: "Covers the `miles.tasks` package (PR #214, issue #180): its clock, lock, error type and two guards. Nothing in the app uses them yet." Then add the instructions and rows 1 to 8 from §6. Leave out rows 9 and 10, which check only this PR. "Local verification setup" doesn't change.

### 7.3 `docs/TODO.md`

Add under a new heading "Tasks (ML-05)":

> - **Gaps in the tasks time guard.** `tests/test_tasks_time_guard.py` doesn't report `time.time()`, `date.fromtimestamp(...)` or names brought in with `from datetime import *`. Nothing in `miles.tasks` uses them. Add them when the guard is next changed. (From PR #214's review.)

## 8. Recommendation

**Ready to merge?** Yes, once Verify has passed the rows in §6, the README conflict is resolved as in §5, and `npm run check` passes on the result.

**Suggested further changes?** None needed. Closing the time guard's gaps (§4.2) is optional and can wait.
