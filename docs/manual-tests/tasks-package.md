# Manual Tasks Package Testing (dev/test-only)

Covers the `miles.tasks` package (PR #214, issue #180): its clock, lock, error type and two guards. The task routes use the clock, lock and error type ([`task-routes.md`](task-routes.md)).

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

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | "Today" changes at local midnight, not UTC midnight | `uv run python -c $'from datetime import UTC, datetime, timedelta, timezone\nfrom miles.db import base\nfrom miles.tasks.clock import Clock\nc = Clock(timezone(timedelta(hours=13)))\nfor t in ((10, 59, 59), (11, 0, 1), (23, 59, 59)):\n    base.utc_now = lambda: datetime(2031, 6, 2, *t, tzinfo=UTC)\n    print(c.now().isoformat(), c.today())'` | Three lines: `2031-06-02T10:59:59+00:00 2031-06-02`, `2031-06-02T11:00:01+00:00 2031-06-03`, `2031-06-02T23:59:59+00:00 2031-06-03` | cli |
| 2 | The normal clock uses the computer's own date | `date +%F; uv run python -c "from miles.tasks.clock import Clock; c = Clock(); print(c.today(), c.now().utcoffset())"` | The first line is the computer's date. The second is the same date, then `0:00:00` | cli |
| 3 | The fixed clock gives the date it was set to, and can be moved | `uv run python -c $'from datetime import date\nfrom miles.tasks.clock import FixedClock\nc = FixedClock(date(2031, 6, 3))\nprint(c.today(), c.now().isoformat())\nc.move_to(date(2031, 6, 10))\nprint(c.today(), c.now().isoformat())'` | `2031-06-03 2031-06-03T12:00:00+00:00`, then `2031-06-10 2031-06-10T12:00:00+00:00` | cli |
| 4 | Each runtime has its own lock, which keeps others out and can be released by another thread | `uv run python -c $'import threading\nfrom miles.tasks.runtime import TasksRuntime\na, b = TasksRuntime(), TasksRuntime()\nprint(type(a.clock).__name__, a.lock is b.lock)\na.lock.acquire()\nprint(a.lock.locked(), b.lock.locked(), a.lock.acquire(blocking=False))\nt = threading.Thread(target=a.lock.release)\nt.start(); t.join()\nprint(a.lock.locked())'` | `Clock False`, then `True False False`, then `False` | cli |
| 5 | A task error carries its status, code and sentence | `uv run python -c $'from miles.tasks.errors import TaskError\ntry:\n    raise TaskError(409, "stale_order", "Synthetic sentence.")\nexcept TaskError as e:\n    print(e.status, e.code, e.detail)\n    print(e)'` | `409 stale_order Synthetic sentence.`, then `Synthetic sentence.` | cli |
| 6 | Task code may not import another service package | `bash "${TEMP:-/tmp}/miles-pr214/guard.sh" src/miles/tasks/_tmp.py "import miles.ai" tests/test_tasks_imports.py tests/test_api_imports.py` | Names `miles/tasks/_tmp.py: miles.ai`. The only `FAILED` line is `test_tasks_imports_only_the_lower_layers_and_itself_from_miles`. The last line starts `1 failed` | cli |
| 7 | Task code may not import the private-folder helpers | `bash "${TEMP:-/tmp}/miles-pr214/guard.sh" src/miles/tasks/_tmp.py "import miles.privatefiles" tests/test_tasks_imports.py tests/test_api_imports.py` | Names `miles/tasks/_tmp.py: miles.privatefiles`. The only `FAILED` line is `test_tasks_imports_only_the_lower_layers_and_itself_from_miles`. The last line starts `1 failed` | cli |
| 8 | Task code may import the activity history | `bash "${TEMP:-/tmp}/miles-pr214/guard.sh" src/miles/tasks/_tmp.py "from miles.activity.recorder import record" tests/test_tasks_imports.py tests/test_api_imports.py` | One line, with only passes (`51 passed` at the time of writing) and no `failed` | cli |
| 9 | The time guard fails on a task file that reads the date itself | `bash "${TEMP:-/tmp}/miles-pr214/guard.sh" src/miles/tasks/_tmp.py 'from datetime import date\ndate.today()' tests/test_tasks_time_guard.py` | Names `miles/tasks/_tmp.py: datetime.date.today`. The only `FAILED` line is `test_no_guarded_file_reads_the_time`. The last line starts `1 failed` | cli |
| 10 | The time guard covers a future task route file | `bash "${TEMP:-/tmp}/miles-pr214/guard.sh" src/miles/api/checklists.py 'from datetime import date\ndate.today()' tests/test_tasks_time_guard.py` | Names `miles/api/checklists.py: datetime.date.today`. The only `FAILED` line is `test_no_guarded_file_reads_the_time`. The last line starts `1 failed`. (Once MILES has a real `checklists.py`, it prints `STOP` instead and this row no longer applies) | cli |
