# Manual Recurring Tasks Testing (dev/test-only)

Covers repeat rules, overdue settings, completing and reopening an occurrence, and catch-up for missed ones, in `miles.tasks.service` and `miles.tasks.catchup` (PR #448, issue #185). Nothing in the app uses them yet, so a small script calls them directly. Other edits, tags and blocks are in [`task-editing.md`](task-editing.md), and the arithmetic of the dates is in [`recurrence-arithmetic.md`](recurrence-arithmetic.md). Catch-up for checklists is in [`checklist-series.md`](checklist-series.md).

Run everything in Git Bash from the worktree root, after `npm run setup`. No row needs the app running. All data is made up, and each run uses its own new database in a temporary folder, which it deletes. Lines from `uv` that start with `warning:` don't matter. Run this block once; it must end with `ready`.

```bash
mkdir -p "${TEMP:-/tmp}/miles-pr448"
cat > "${TEMP:-/tmp}/miles-pr448/run.py" <<'PY'
# Usage: run.py CODE   Runs CODE with the service on a new database.
import os, sys, tempfile
from datetime import date
from pathlib import Path
from sqlalchemy import event
from sqlmodel import Session, select

folder = tempfile.TemporaryDirectory()
os.environ["MILES_DB_PATH"] = str(Path(folder.name, "miles.db"))
os.environ["MILES_PRIVATE_DIR"] = str(Path(folder.name, "private"))
from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.migrate import migrate_to_head
from miles.db.tasks import Task, TaskList, TaskOccurrence
from miles.tasks import service as s
from miles.tasks.catchup import catch_up
from miles.tasks.clock import FixedClock
from miles.tasks.errors import TaskError
from miles.tasks.service import Repeat

migrate_to_head(load_settings())
engine = create_db_engine(load_settings())
db = Session(engine)

def D(day, month=6, year=2031):
    return date(year, month, day)

def edit(task, today, **fields):
    return s.update_task(db, task.id, clock=FixedClock(today), **fields)

def rep(title, due, unit="day", interval=1, **fields):
    "A new task that repeats from `due`."
    task = s.create_inbox_task(db, title)
    return edit(task, due, due_date=due, recurrence=Repeat(unit, interval), **fields)

def tick(task, seen, today):
    "Complete the occurrence due on `seen`, on the day `today`."
    s.complete_task(db, task.id, clock=FixedClock(today), occurrence_due=seen)

def log(task):
    "The task's status and due date, then each closed occurrence: its date, outcome and closing date."
    rows = db.exec(select(TaskOccurrence).where(TaskOccurrence.task_id == task.id))
    rows = sorted(rows, key=lambda r: r.due_date)
    print(f"{task.status} {task.due_date}:", ", ".join(f"{r.due_date:%m-%d} {r.outcome} {r.closed_on:%m-%d}" for r in rows) or "none")

def show():
    "The inbox, each list and the repeating tasks, with stored positions."
    tasks = sorted(db.exec(select(Task)), key=lambda t: (t.position or 0, t.id))
    def line(name, rows):
        print(f"{name}:", *(f"{t.title}={t.position}" for t in rows))
    line("inbox", [t for t in tasks if t.place == "inbox"])
    for l in db.exec(select(TaskList)):
        line(l.name, [t for t in tasks if t.list_id == l.id])
    line("repeating", [t for t in tasks if t.place == "recurring"])

def no(action, *args, **fields):
    "Calls the action and prints how it was refused."
    try:
        action(*args, **fields)
        print("ACCEPTED")
    except TaskError as error:
        print(error.status, error.code, error.detail)

try:
    exec(sys.argv[1])
finally:
    db.close(); engine.dispose(); folder.cleanup()
PY
run() { uv run python "${TEMP:-/tmp}/miles-pr448/run.py" "$1"; }
echo ready
```

`run` is a shell function, so run the block again in a new terminal. `log()` prints one line: the task's status and due date, then every closed occurrence as `date outcome closing-date`. All dates are in 2031 unless shown otherwise. A traceback in any row is a failure. When finished, `rm -rf "${TEMP:-/tmp}/miles-pr448"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Giving a task a rule takes it out of its list and closes the gap. Removing the rule puts it at the end of the inbox, and its closed occurrences are kept | `run $'l = s.create_list(db, "L")\na, b, c = (s.move_task(db, s.create_inbox_task(db, x).id, place="list", list_id=l.id) for x in "abc")\ns.create_inbox_task(db, "x")\nedit(b, D(2), due_date=D(2), recurrence=Repeat("day", 1))\nshow()\ntick(b, D(2), D(2))\nedit(b, D(2), recurrence=None)\nshow()\nlog(b)\nprint(b.recur_unit, b.overdue_policy)'` | 8 lines: `inbox: x=0`, `L: a=0 c=1`, `repeating: b=None`, `inbox: x=0 b=1`, `L: a=0 c=1`, `repeating:`, `open 2031-06-03: 06-02 done 06-02`, `None None` | cli |
| 2 | Late, early and on-time completions move to the first schedule date after both the old due date and today. The task stays open | `run $'for interval, due, today in ((1, D(2), D(5)), (1, D(6), D(5)), (7, D(2), D(2))):\n    t = rep("t", due, "day", interval)\n    tick(t, due, today)\n    log(t)'` | 3 lines: `open 2031-06-06: 06-02 done 06-05`, `open 2031-06-07: 06-06 done 06-05`, `open 2031-06-09: 06-02 done 06-02` | cli |
| 3 | A monthly task on the 31st uses the last day of a short month, then returns to the 31st. Saving an unchanged date keeps that, and a new date restarts the schedule | `run $'t = rep("t", D(31, 1), "month")\ntick(t, D(31, 1), D(2, 2))\nedit(t, D(2, 2), due_date=D(28, 2))\nprint(t.due_date, t.recur_anchor)\ntick(t, D(28, 2), D(28, 2))\nprint(t.due_date, t.recur_anchor)\nedit(t, D(28, 2), due_date=D(5, 4))\nprint(t.due_date, t.recur_anchor)'` | 3 lines: `2031-02-28 2031-01-31`, `2031-03-31 2031-01-31`, `2031-04-05 2031-04-05` | cli |
| 4 | Completing the same occurrence twice records it once. Another date, or none, is refused, and so is an occurrence date on a task that doesn't repeat | `run $'t = rep("t", D(2))\ntick(t, D(2), D(2))\ntick(t, D(2), D(2))\nlog(t)\nno(tick, t, D(9), D(2))\nno(tick, t, None, D(2))\nno(tick, s.create_inbox_task(db, "once"), D(2), D(2))\nlog(t)'` | 5 lines: `open 2031-06-03: 06-02 done 06-02`, `409 stale_occurrence The task has changed. Reload and try again.`, `422 validation_failed Say which date of a repeating task is done.`, `409 stale_occurrence The task has changed. Reload and try again.`, `open 2031-06-03: 06-02 done 06-02` | cli |
| 5 | Completing an occurrence clears the task's block. Closing a missed one keeps it | `run $'t = rep("t", D(2), overdue_policy="skip_to_next")\ns.block_task(db, t.id, "waiting")\ncatch_up(db, D(3))\nlog(t)\nprint(t.blocked_reason)\ntick(t, D(3), D(3))\nprint(t.blocked_reason)'` | 3 lines: `open 2031-06-03: 06-02 missed 06-03`, `waiting`, `None` | cli |
| 6 | Reopening undoes the newest completion, one at a time, and restores its date. With none left it is refused | `run $'t = rep("t", D(2))\ntick(t, D(2), D(2))\ntick(t, D(3), D(3))\nfor _ in range(2):\n    s.reopen_task(db, t.id)\n    log(t)\nno(s.reopen_task, db, t.id)'` | 3 lines: `open 2031-06-03: 06-02 done 06-02`, `open 2031-06-02: none`, `409 nothing_to_reopen There is no completion to undo.` | cli |
| 7 | A missed occurrence can't be reopened, even with a completion before it | `run $'t = rep("t", D(2), overdue_policy="skip_to_next")\ntick(t, D(2), D(2))\ncatch_up(db, D(4))\nno(s.reopen_task, db, t.id)\nlog(t)'` | 2 lines: `409 nothing_to_reopen There is no completion to undo.`, `open 2031-06-04: 06-02 done 06-02, 06-03 missed 06-04` | cli |
| 8 | Reopening after the schedule was changed restores the old date and restarts the schedule from it | `run $'t = rep("t", D(2), "day", 7)\ntick(t, D(2), D(2))\nedit(t, D(2), due_date=D(11))\ns.reopen_task(db, t.id)\nprint(t.due_date, t.recur_anchor)'` | `2031-06-02 2031-06-02` | cli |
| 9 | Catch-up closes three missed periods as three rows, the same whether it runs once or every day. Running it again, or with an earlier date, changes nothing | `run $'a, b = (rep(x, D(1), "day", 3, overdue_policy="skip_to_next") for x in "ab")\ndb.commit()\ncatch_up(db, D(10))\nlog(a)\ndb.rollback()\nfor day in range(1, 11): catch_up(db, D(day))\nlog(b)\nfor day in (10, 1): catch_up(db, D(day))\nlog(b)'` | 3 lines: `open 2031-06-10: 06-01 missed 06-04, 06-04 missed 06-07, 06-07 missed 06-10`, `open 2031-06-10: 06-01 missed 06-04, 06-04 missed 06-07, 06-07 missed 06-10`, `open 2031-06-10: 06-01 missed 06-04, 06-04 missed 06-07, 06-07 missed 06-10` | cli |
| 10 | A weekly occurrence stays open until the day the next one is due | `run $'t = rep("t", D(2), "day", 7, overdue_policy="skip_to_next")\nfor day in (8, 9):\n    catch_up(db, D(day))\n    log(t)'` | 2 lines: `open 2031-06-02: none`, `open 2031-06-09: 06-02 missed 06-09` | cli |
| 11 | Catch-up leaves must do and low gears tasks waiting on their old date | `run $'a = rep("a", D(1))\nb = rep("b", D(1), overdue_policy="low_gears", overdue_gear_max=0)\ncatch_up(db, D(20))\nlog(a)\nlog(b)'` | 2 lines: `open 2031-06-01: none`, `open 2031-06-01: none` | cli |
| 12 | Changing only the rule, only the date or only the overdue setting closes the task's missed occurrences at once. Changing the title doesn't | `run $'a = rep("a", D(9), "day", 7, overdue_policy="skip_to_next")\nedit(a, D(12), title="renamed")\nlog(a)\nedit(a, D(12), recurrence=Repeat("day", 1))\nlog(a)\nb = rep("b", D(9), overdue_policy="skip_to_next")\nedit(b, D(9), due_date=D(7))\nlog(b)\nc = rep("c", D(9))\nedit(c, D(11), overdue_policy="skip_to_next")\nlog(c)'` | 4 lines: `open 2031-06-09: none`, `open 2031-06-12: 06-09 missed 06-10, 06-10 missed 06-11, 06-11 missed 06-12`, `open 2031-06-09: 06-07 missed 06-08, 06-08 missed 06-09`, `open 2031-06-11: 06-09 missed 06-10, 06-10 missed 06-11` | cli |
| 13 | An occurrence date that already has a row: catch-up keeps the row, and completing the date again replaces it | `run $'a = rep("a", D(3), overdue_policy="skip_to_next")\ntick(a, D(3), D(3))\nedit(a, D(5), due_date=D(2))\nlog(a)\nb = rep("b", D(2))\ntick(b, D(2), D(2))\nedit(b, D(5), due_date=D(2))\ntick(b, D(2), D(5))\nlog(b)'` | 2 lines: `open 2031-06-05: 06-02 missed 06-03, 06-03 done 06-03, 06-04 missed 06-05`, `open 2031-06-06: 06-02 done 06-05` | cli |
| 14 | A repeating task is must do unless told otherwise. Low gears needs a level, other settings take none, and leaving low gears drops it | `run $'t = rep("t", D(2))\nprint(t.overdue_policy, t.overdue_gear_max)\nno(edit, t, D(2), overdue_policy="low_gears")\nno(edit, t, D(2), overdue_policy="low_gears", overdue_gear_max=100)\nno(edit, t, D(2), overdue_gear_max=5)\nno(edit, t, D(2), overdue_policy="sometimes")\nedit(t, D(2), overdue_policy="low_gears", overdue_gear_max=99)\nprint(t.overdue_policy, t.overdue_gear_max)\nedit(t, D(2), overdue_policy="must_do")\nprint(t.overdue_policy, t.overdue_gear_max)\nno(edit, s.create_inbox_task(db, "once"), D(2), overdue_policy="must_do")'` | 8 lines: `must_do None`, `422 validation_failed Low gears needs a gear level from 0 to 99.`, `422 validation_failed Low gears needs a gear level from 0 to 99.`, `422 validation_failed Only low gears takes a gear level.`, `422 validation_failed An overdue setting is must do, skip to next or low gears.`, `low_gears 99`, `must_do None`, `409 task_not_recurring Only a repeating task has an overdue setting.` | cli |
| 15 | Only days, months and years from 1 to 999 can be a rule, and a refused rule changes nothing | `run $'t = rep("t", D(2))\nfor unit, interval in (("week", 1), ("day", 0), ("day", 1000)):\n    no(edit, t, D(2), title="new", recurrence=Repeat(unit, interval))\nprint(t.title, t.recur_unit, t.recur_interval)'` | 4 lines: `422 validation_failed A task repeats in days, months or years.`, `422 validation_failed A repeat interval is 1 to 999.`, `422 validation_failed A repeat interval is 1 to 999.`, `t day 1` | cli |
| 16 | A task can't start repeating without a due date, or lose its due date while it repeats. Both refusals change nothing | `run $'a = s.create_inbox_task(db, "a")\nno(edit, a, D(2), title="new", recurrence=Repeat("day", 1))\nb = rep("b", D(2))\nno(edit, b, D(2), title="new", due_date=None)\nlog(b)\nshow()'` | 5 lines: `409 recurring_needs_due_date A repeating task needs a due date.`, `409 recurring_needs_due_date A repeating task needs a due date.`, `open 2031-06-02: none`, `inbox: a=0`, `repeating: b=None` | cli |
| 17 | A subtask, a task with subtasks and a done task can't repeat | `run $'p, d = (s.create_inbox_task(db, x, due_date=D(2)) for x in "pd")\nk = s.create_subtask(db, p.id, "k", due_date=D(2))\ns.complete_task(db, d.id, clock=FixedClock(D(2)))\nfor t in (k, p, d): no(edit, t, D(2), recurrence=Repeat("day", 1))\nshow()'` | 5 lines: `409 subtask_not_recurring A subtask can't repeat.`, `409 parent_not_recurring A task with subtasks can't repeat.`, `409 task_done A done task can't be made to repeat.`, `inbox: p=0 d=1`, `repeating:` | cli |
| 18 | A repeating task can't be put in a list, under a task or back in the inbox by a move, and can't have subtasks | `run $'l = s.create_list(db, "L")\np, r = s.create_inbox_task(db, "p"), rep("r", D(2))\nno(s.move_task, db, r.id, place="list", list_id=l.id)\nno(s.move_task, db, r.id, place="subtask", parent_id=p.id)\nno(s.move_task, db, r.id, place="inbox")\nno(s.create_subtask, db, r.id, "x")\nno(s.move_task, db, p.id, place="subtask", parent_id=r.id)\nshow()'` | 8 lines: `409 recurring_not_listed A repeating task can't be put in a list.`, `409 recurring_not_subtask A repeating task can't be a subtask.`, `409 task_not_movable That task can't be moved.`, `409 recurring_no_subtasks A repeating task can't have subtasks.`, `409 recurring_no_subtasks A repeating task can't have subtasks.`, `inbox: p=0`, `L:`, `repeating: r=None` | cli |
| 19 | The last date the calendar allows can't be completed, because there is no date to move to | `run $'t = rep("t", D(31, 12, 2100))\nno(tick, t, D(31, 12, 2100), D(2))\nlog(t)'` | 2 lines: `409 no_next_date There is no later date to move to.`, `open 2100-12-31: none` | cli |
| 20 | A "skip to next" occurrence reopened after the next one is due is restored, and then closed as missed by the next catch-up | `run $'t = rep("t", D(2), overdue_policy="skip_to_next")\ntick(t, D(2), D(2))\ns.reopen_task(db, t.id)\nlog(t)\ncatch_up(db, D(3))\nlog(t)'` | 2 lines: `open 2031-06-02: none`, `open 2031-06-03: 06-02 missed 06-03` | cli |
| 21 | With nothing to do, catch-up runs two queries (missed occurrences and checklist series) and writes nothing | `run $'rep("a", D(9), overdue_policy="skip_to_next")\nrep("b", D(1))\ndb.commit()\nseen = []\nevent.listen(engine, "before_cursor_execute", lambda c, cur, q, p, ctx, many: seen.append(q.split()[0]))\ncatch_up(db, D(9))\nprint(seen)'` | `['SELECT', 'SELECT']` | cli |
| 22 | Nothing is committed: a rollback undoes a completion and a catch-up | `run $'a, b = rep("a", D(2)), rep("b", D(2), overdue_policy="skip_to_next")\ndb.commit()\ntick(a, D(2), D(2))\ncatch_up(db, D(4))\nlog(a)\nlog(b)\ndb.rollback()\nlog(a)\nlog(b)'` | 4 lines: `open 2031-06-03: 06-02 done 06-02`, `open 2031-06-04: 06-02 missed 06-03, 06-03 missed 06-04`, `open 2031-06-02: none`, `open 2031-06-02: none` | cli |

Random sequences that also set and remove repeat rules are in row 14 of [`task-ordering-service.md`](task-ordering-service.md).
