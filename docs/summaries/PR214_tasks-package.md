# PR #214: the `miles.tasks` package (issue #180)

Plan: `plan/issue-180-tasks-package.md`. Epic: #6 (ML-05, tasks core), task T2. Review: approved in the first round on 2026-12-18. `main` was then merged in, and that revision was approved in one fresh round.

## 1. Criticality
Criticality: med

- Technical risk: med. This is a small new package that nothing in MILES calls yet. It is med because three acceptance criteria have no automated test that has run (the files that must not change, the docs, and the suite on Windows since the merge), and because it changes the shared test setup in `tests/conftest.py`. The part that matters most is the clock: if it were wrong, later task features would show tasks as due or overdue on the wrong day. It stores nothing and sends nothing, so reverting the PR would put everything right.
- Design decisions: low. The owner sees no change (§3).
- Considered higher: high, because every due-date rule of ML-05 will rest on this clock. It doesn't apply: no real data is touched, a revert leaves no damage, and the owner's picture of MILES doesn't change until tasks themselves work.
- Criteria resting only on testing-table rows: 11, 12, 13

## 2. What was built, compared with the plan

The build matches the plan, which was updated for the merge. The review declined nothing. Four small parts were added, and two automated checks guard them.

### 2.1 One source of "today"

MILES stores times in UTC, and the UTC date can differ from the owner's date for many hours of the day. Task rules that used the UTC date would call a task overdue on the wrong day. `Clock` (`src/miles/tasks/clock.py`) answers "what is today?" with the date in the computer's own time zone, so a new day starts at local midnight. It also gives the current instant in UTC for timestamps. There is no time zone setting; the clock asks the computer each time.

`FixedClock` is a version set by hand that never looks at the real time. Tests use it to say "pretend it is 3 June 2031" and then move to another day. It sits with the product code, not the tests, because a later task passes it to the app.

### 2.2 One task request at a time

Reordering a list means reading the positions and then writing new ones. Two requests doing that at once could spoil the order. The epic's answer is to let only one task request run at a time. `TasksRuntime` (`src/miles/tasks/runtime.py`) holds the lock for this, together with the clock. Nothing takes the lock yet: T11 (#189) connects it to the app.

### 2.3 One kind of error

When a task rule refuses something, it raises `TaskError` (`src/miles/tasks/errors.py`) with a status number, a short code and one fixed sentence. The sentence must never quote what the owner typed. Task logic can therefore report a problem without knowing about web requests; T11 turns the error into MILES's standard error answer.

### 2.4 Two automated guards

These fail the test suite if later work breaks the package's rules:

- **Imports** (`tests/test_tasks_imports.py`): from MILES, task code may use only the settings, the database layer, the activity history and itself. It can't depend on the web layer, the window or another service package such as the calendar or the focus timer, so it can run with no window open.
- **Time** (`tests/test_tasks_time_guard.py`): no task file except the clock may read the system time directly. The two future task route files are covered as soon as they exist.

Both are also tested against deliberately bad code, to show that they do catch it.

### 2.5 What the merge of `main` changed

`main` had gained the activity history, the calendar and the focus timer since the first review. Task code may now import the activity history, as the other services with something to record do, so that completing or missing a task can be recorded later. Nothing uses that yet. The calendar and the focus timer were added to the forbidden cases. The coding conventions had moved out of the README, so this PR's rules moved with them to `docs/conventions/backend.md`, and `README.md` is no longer changed.

## 3. Design decisions

None that the owner can experience. "A day starts at local midnight, in the computer's time zone" was set by the epic scope. This PR builds it, and the owner will first notice it when due dates work.

## 4. Technical notes

### 4.1 The lock can't be taken twice

It is a plain lock because a web request may take it on one worker thread and release it on another, which a re-entrant lock forbids. The cost is that code which already holds it and takes it again would hang, and the owner would see task actions stop responding until MILES restarts. The rule, written in the code, is that only T11's one request step takes it, never the task logic.

### 4.2 Gaps in the time guard

The guard misses `time.time()`, `date.fromtimestamp(...)` and names brought in with `from datetime import *` (all three confirmed by trying them). The reviewer marked this as not blocking. It also skips assignments such as `d = date`, on purpose. If such a read slipped in, a task could use a different "today" from the rest. Nothing does this today. The follow-up is in `docs/TODO.md`.

### 4.3 The planner's assumptions

The plan lists its `ASSUMED:` lines under "Open Questions". None changes visible behaviour or stored data: they cover names, file locations, imports and test details. Two affect later work:

- **`miles.tasks` may not use `miles.privatefiles`**, although every other service package may. The issue doesn't list it and task code reads no file from the private folder. A task that needs it later has to widen the guard on purpose.
- **The few lines that convert to local time are repeated, not shared**, because service packages can't import each other. The plan said to revisit this if a fourth copy appeared. With `main` merged in there are five: the AI budget, the activity history, the calendar, the focus timer and this clock. They agree today. If one were changed alone, two parts of MILES could disagree about which day it is. The follow-up is in `docs/TODO.md`.

### 4.4 Nothing else changes

There is no new dependency, setting, database table or web address. The shared test setup now imports the fixed clock, so an error in that one file would stop the whole backend suite, which would be obvious at once.

## 5. Check before merging

1. **The suite on Windows.** `npm run check` passed after the merge on Linux in the owner's time zone (3705 backend tests passed and 7 skipped; 491 frontend tests passed), and CI is green. It hasn't run on Windows since the merge. Row 13 does that.
2. **The `miles.privatefiles` assumption** (§4.3): confirm that task code should stay without it.

## 6. Manual testing for this branch

Run everything in Git Bash from the worktree root, after `npm run setup`. No row needs the app running, and all values are made up. Lines from `uv` that start with `warning:` don't matter. Run this block once; it must end with `ready`.

```bash
mkdir -p "${TEMP:-/tmp}/miles-pr214"
cat > "${TEMP:-/tmp}/miles-pr214/guard.sh" <<'EOF'
# Usage: guard.sh FILE SOURCE TEST_FILE...   Adds FILE, runs the tests, removes FILE.
file="$1"; source="$2"; shift 2
[ ! -e "$file" ] || { echo "STOP: $file already exists"; exit 1; }
trap 'rm -f "$file"' EXIT
printf '%b\n' "$source" > "$file"
uv run pytest -q "$@" 2>&1 | grep -e "Left contains" -e "^FAILED" -e passed
rm -f "$file"
git status --short src
EOF
echo ready
```

Rows 6 to 10 add a temporary file under `src/` and remove it again, so run them one at a time, with no other test run going. They also print any file left changed in `src/`, so a line such as `?? src/...` at the end is a failure. When finished, `rm -rf "${TEMP:-/tmp}/miles-pr214"`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | "Today" changes at local midnight, not UTC midnight | `uv run python -c $'from datetime import UTC, datetime, timedelta, timezone\nfrom miles.db import base\nfrom miles.tasks.clock import Clock\nc = Clock(timezone(timedelta(hours=13)))\nfor t in ((10, 59, 59), (11, 0, 1), (23, 59, 59)):\n    base.utc_now = lambda: datetime(2031, 6, 2, *t, tzinfo=UTC)\n    print(c.now().isoformat(), c.today())'` | Three lines: `2031-06-02T10:59:59+00:00 2031-06-02`, `2031-06-02T11:00:01+00:00 2031-06-03`, `2031-06-02T23:59:59+00:00 2031-06-03` | cli | ✅ auto: three lines as expected: dates 06-02, 06-03, 06-03 |
| 2 | The normal clock uses the computer's own date | `date +%F; uv run python -c "from miles.tasks.clock import Clock; c = Clock(); print(c.today(), c.now().utcoffset())"` | The first line is the computer's date. The second is the same date, then `0:00:00` | cli | ✅ auto: `date` and clock both 2026-12-25, offset 0:00:00 |
| 3 | The fixed clock gives the date it was set to, and can be moved | `uv run python -c $'from datetime import date\nfrom miles.tasks.clock import FixedClock\nc = FixedClock(date(2031, 6, 3))\nprint(c.today(), c.now().isoformat())\nc.move_to(date(2031, 6, 10))\nprint(c.today(), c.now().isoformat())'` | `2031-06-03 2031-06-03T12:00:00+00:00`, then `2031-06-10 2031-06-10T12:00:00+00:00` | cli | ✅ auto: 2031-06-03, then 2031-06-10, both at 12:00:00+00:00 |
| 4 | Each runtime has its own lock, which keeps others out and can be released by another thread | `uv run python -c $'import threading\nfrom miles.tasks.runtime import TasksRuntime\na, b = TasksRuntime(), TasksRuntime()\nprint(type(a.clock).__name__, a.lock is b.lock)\na.lock.acquire()\nprint(a.lock.locked(), b.lock.locked(), a.lock.acquire(blocking=False))\nt = threading.Thread(target=a.lock.release)\nt.start(); t.join()\nprint(a.lock.locked())'` | `Clock False`, then `True False False`, then `False` | cli | ✅ auto: `Clock False`, `True False False`, `False` |
| 5 | A task error carries its status, code and sentence | `uv run python -c $'from miles.tasks.errors import TaskError\ntry:\n    raise TaskError(409, "stale_order", "Synthetic sentence.")\nexcept TaskError as e:\n    print(e.status, e.code, e.detail)\n    print(e)'` | `409 stale_order Synthetic sentence.`, then `Synthetic sentence.` | cli | ✅ auto: `409 stale_order Synthetic sentence.`, then `Synthetic sentence.` |
| 6 | Task code may not import another service package | `bash "${TEMP:-/tmp}/miles-pr214/guard.sh" src/miles/tasks/_tmp.py "import miles.ai" tests/test_tasks_imports.py tests/test_api_imports.py` | Names `miles/tasks/_tmp.py: miles.ai`. The only `FAILED` line is `test_tasks_imports_only_the_lower_layers_and_itself_from_miles`. The last line starts `1 failed` | cli | ✅ auto: names miles.ai, only the named test FAILED, 1 failed 50 passed, src clean |
| 7 | Task code may not import the private-folder helpers | `bash "${TEMP:-/tmp}/miles-pr214/guard.sh" src/miles/tasks/_tmp.py "import miles.privatefiles" tests/test_tasks_imports.py tests/test_api_imports.py` | Names `miles/tasks/_tmp.py: miles.privatefiles`. The only `FAILED` line is `test_tasks_imports_only_the_lower_layers_and_itself_from_miles`. The last line starts `1 failed` | cli | ✅ auto: names miles.privatefiles, only the named test FAILED, 1 failed 50 passed, src clean |
| 8 | Task code may import the activity history | `bash "${TEMP:-/tmp}/miles-pr214/guard.sh" src/miles/tasks/_tmp.py "from miles.activity.recorder import record" tests/test_tasks_imports.py tests/test_api_imports.py` | One line, with only passes (`51 passed` at the time of writing) and no `failed` | cli | ✅ auto: 51 passed, no failures, src clean |
| 9 | The time guard fails on a task file that reads the date itself | `bash "${TEMP:-/tmp}/miles-pr214/guard.sh" src/miles/tasks/_tmp.py 'from datetime import date\ndate.today()' tests/test_tasks_time_guard.py` | Names `miles/tasks/_tmp.py: datetime.date.today`. The only `FAILED` line is `test_no_guarded_file_reads_the_time`. The last line starts `1 failed` | cli | ✅ auto: names datetime.date.today in tasks/_tmp.py, only the named test FAILED, 1 failed, src clean |
| 10 | The time guard covers a future task route file | `bash "${TEMP:-/tmp}/miles-pr214/guard.sh" src/miles/api/checklists.py 'from datetime import date\ndate.today()' tests/test_tasks_time_guard.py` | Names `miles/api/checklists.py: datetime.date.today`. The only `FAILED` line is `test_no_guarded_file_reads_the_time`. The last line starts `1 failed`. (Once MILES has a real `checklists.py`, it prints `STOP` instead and this row no longer applies) | cli | ✅ auto: names datetime.date.today in api/checklists.py, only the named test FAILED, 1 failed, src clean |
| 11 | No dependency, setting, route or pipeline file changed | `git fetch -q origin; git diff --quiet origin/main...HEAD -- pyproject.toml uv.lock .env.example src/miles/config.py tests/test_config.py src/miles/api .claude && echo unchanged` | Prints `unchanged` | cli | ✅ auto: printed `unchanged` |
| 12 | The docs name the package and say where "today" comes from | `B=docs/conventions/backend.md; A=docs/architecture.md; grep -c '^- ..Today and the clock' $B; grep -c 'guard: .tests/test_tasks_imports.py' $B; grep -c '^. .miles.tasks. .' $A; grep -c 'a .Clock. from .miles.tasks.clock' $A; grep -c '^.miles.tasks. holds the task logic' $A; grep -c '.fixed_clock.' $A` | `1`, six times: the clock rule and the guard in the backend conventions; then the dependency table, "Where code goes", "Service packages" and "Test isolation" in the architecture doc | cli | ✅ auto: `1` printed six times |
| 13 | The whole suite passes on Windows with `main` merged in | On the Windows laptop: `npm run check; echo "exit $?"` | The last line is `exit 0` | cli | ✅ auto: Windows `npm run check` printed `exit 0`: 3708 backend passed, 4 skipped; 491 frontend passed; build ok |

### Verification run

- Commit: 9041e1b · Date: 2026-12-25 · Result: PASS
- ✅ 13 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 7. Docs updated

- `docs/architecture.md`: the package's imports, where its code goes, what it holds, and the `fixed_clock` fixture.
- `docs/conventions/backend.md`: the import rule for `miles.tasks`, and the new "Today and the clock" rule.
- `docs/manual-tests/tasks-package.md`: new, with rows 1 to 10. Rows 11 to 13 check only this PR. It is a file of its own because `docs/TESTING_AND_EVALUATION.md` sends newer features there.
- `docs/TODO.md`: a "Tasks (ML-05)" section with the two follow-ups from §4.2 and §4.3.

## 8. Recommendation

**Ready to merge?** Yes, once rows 11 to 13 have been checked, since nothing else covers those criteria.

**Suggested further changes?** None needed. The two follow-ups in `docs/TODO.md` can wait.

## Cloud handoff
Issue: #180
PR: #214
Branch: feat/issue-180-tasks-package
Base: main
Plan: plan/issue-180-tasks-package.md
Reviewed: 7085244530ceebafbaffdaca5ca8089262f2328a
Needs Verify: 13
