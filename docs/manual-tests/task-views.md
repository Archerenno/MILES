# Manual Task Views Testing (dev/test-only)

Covers the views of the inbox, a list, repeating tasks and due items, the order of unit tasks, the counts and the tag names in `miles.tasks.queries` (PR #506, issue #186). Nothing in the app uses them yet, so a small script calls them directly. The actions that change tasks are in [`task-editing.md`](task-editing.md), [`task-parents.md`](task-parents.md), [`task-ordering-service.md`](task-ordering-service.md) and [`recurring-tasks.md`](recurring-tasks.md).

Run everything in Git Bash from the worktree root, after `npm run setup`. No row needs the app running. All data is made up, and each run uses its own new database in a temporary folder, which it deletes. Lines from `uv` that start with `warning:` don't matter. Run this block once; it must end with `ready`.

```bash
mkdir -p "${TEMP:-/tmp}/miles-pr506"
cat > "${TEMP:-/tmp}/miles-pr506/run.py" <<'PY'
# Usage: run.py CODE   Runs CODE with the service and the views on a new database.
import os, sys, tempfile, time
from datetime import date
from pathlib import Path
from sqlmodel import Session

folder = tempfile.TemporaryDirectory()
os.environ["MILES_DB_PATH"] = str(Path(folder.name, "miles.db"))
os.environ["MILES_PRIVATE_DIR"] = str(Path(folder.name, "private"))
from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.migrate import migrate_to_head
from miles.db.tasks import Task
from miles.tasks import queries as q, service as s
from miles.tasks.clock import FixedClock
from miles.tasks.errors import TaskError
from miles.tasks.service import Repeat

migrate_to_head(load_settings())
engine = create_db_engine(load_settings())
db = Session(engine)

def D(day):
    return date(2031, 6, day)

def add(title, place=None, **fields):
    "A new task at the end of the inbox, or of the list `place`."
    task = s.create_inbox_task(db, title, **fields)
    if place:
        s.move_task(db, task.id, place="list", list_id=place.id)
    return task

def sub(parent, title, **fields):
    return s.create_subtask(db, parent.id, title, **fields)

def rep(title, due, **fields):
    "A new task that repeats every day from `due`."
    task = add(title)
    return s.update_task(db, task.id, clock=FixedClock(due), due_date=due, recurrence=Repeat("day", 1), **fields)

def done(task):
    s.complete_task(db, task.id, clock=FixedClock(D(3)))

def block(task):
    s.block_task(db, task.id, "waiting")

def checklist(title):
    db.add(Task(title=title, place="checklist", due_date=D(1), deadline_type="soft"))
    db.flush()

def show(tasks):
    "One line: each title, with its subtasks in brackets and * for a task reported as blocked."
    def name(t):
        inner = "(" + " ".join(map(name, t.subtasks)) + ")" if t.subtasks else ""
        return t.title + ("*" if t.is_blocked else "") + inner
    print(" ".join(map(name, tasks)) or "nothing")

def due(day):
    "One line: each due item as title, date and source."
    print(", ".join(f"{i.task.title} {i.due_date:%m-%d} {i.source}" for i in q.due_view(db, D(day))) or "nothing")

def no(action, *args, **fields):
    "Calls the view and prints how it was refused."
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
run() { uv run python "${TEMP:-/tmp}/miles-pr506/run.py" "$1"; }
echo ready
```

`run` is a shell function, so run the block again in a new terminal. `show()` prints one line of titles: a parent's subtasks follow it in brackets, and `*` marks a task reported as blocked (never a done task or a parent). All dates are in June 2031. A traceback in any row is a failure. When finished, `rm -rf "${TEMP:-/tmp}/miles-pr506"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | The inbox and a list show top-level tasks in their own order, with subtasks in order under their parent | `run $'l = s.create_list(db, "L")\na, p, c = (add(x, l) for x in "apc")\nx, y = sub(p, "x"), sub(p, "y")\ns.move_task(db, y.id, place="subtask", parent_id=p.id, before_id=x.id)\ns.move_task(db, c.id, place="list", list_id=l.id, before_id=a.id)\nadd("i")\nshow(q.list_tasks(db, l.id))\nshow(q.inbox_tasks(db))'` | 2 lines: `c a p(y x)`, `i` | cli |
| 2 | A view shows open tasks unless asked for done or all | `run $'a, b = add("a"), add("b")\ndone(a)\nshow(q.inbox_tasks(db))\nfor status in ("done", "all"): show(q.inbox_tasks(db, status=status))'` | 3 lines: `b`, `a`, `a b` | cli |
| 3 | The tag filter ignores case and spaces around the tag. A parent matches by its subtasks' tags, never its own, and keeps all its subtasks | `run $'add("a", tags=["pc"])\nadd("b")\np = add("p")\nsub(p, "x")\nsub(p, "y", tags=["pc"])\no = add("o", tags=["pc"])\nsub(o, "z")\nshow(q.inbox_tasks(db, tag=" PC "))\nshow(q.inbox_tasks(db, tag="none"))'` | 2 lines: `a p(x y)`, `nothing` | cli |
| 4 | The blocked filter matches a parent by its subtasks. One with a blocked and an unblocked subtask is in both answers | `run $'a, b, p = (add(x) for x in "abp")\nblock(a)\nblock(sub(p, "x"))\nsub(p, "y")\nfor value in (True, False): show(q.inbox_tasks(db, blocked=value))'` | 2 lines: `a* p(x* y)`, `b p(x* y)` | cli |
| 5 | The four sorts. By date, a parent counts as its earliest open subtask, its own date is ignored, and undated tasks are last | `run $'add("c")\nadd("B", due_date=D(5))\np = add("p", due_date=D(1))\nsub(p, "x", due_date=D(4))\nadd("a", due_date=D(3))\nfor sort in ("manual", "due", "created", "title"): show(q.inbox_tasks(db, sort=sort))'` | 4 lines: `c B p(x) a`, `a p(x) B c`, `a p(x) B c`, `a B c p(x)` | cli |
| 6 | Filters and a sort work together | `run $'for x, day, tags in (("a", 5, ["pc"]), ("b", 2, ["pc"]), ("c", 1, [])): block(add(x, due_date=D(day), tags=tags))\nadd("d", due_date=D(1), tags=["pc"])\nshow(q.inbox_tasks(db, status="all", tag="pc", blocked=True, sort="due"))'` | `b* a*` | cli |
| 7 | An unknown status, sort or list is refused | `run $'no(q.inbox_tasks, db, status="closed")\nno(q.inbox_tasks, db, sort="size")\nno(q.list_tasks, db, 99)\nno(q.unit_tasks, db, 99)'` | 4 lines: `422 validation_failed A status is open, done or all.`, `422 validation_failed Sort by manual, due, created or title.`, then `404 not_found That list no longer exists.` twice | cli |
| 8 | Repeating tasks come by due date, and the older task first on a tie | `run $'rep("a", D(4)), rep("b", D(2)), rep("c", D(2))\nshow(q.recurring_tasks(db))'` | `b c a` | cli |
| 9 | The due view has inbox and repeating tasks due by the given day, oldest first, with blocked and low gears ones. Nothing from a list or a checklist is in it | `run $'l = s.create_list(db, "L")\nadd("listed", l, due_date=D(1))\nchecklist("check")\nadd("today", due_date=D(3))\nadd("later", due_date=D(4))\nblock(add("stuck", due_date=D(2)))\nrep("low", D(1), overdue_policy="low_gears", overdue_gear_max=2)\ndue(3)\ndue(4)'` | 2 lines: `low 06-01 recurring, stuck 06-02 inbox, today 06-03 inbox`, then the same followed by `, later 06-04 inbox` | cli |
| 10 | In the due view a parent is due on its earliest open subtask's date, whatever its own date says | `run $'p = add("p", due_date=D(1))\nx = sub(p, "x", due_date=D(2))\nsub(p, "y", due_date=D(3))\ndue(3)\ndone(x)\ndue(2)\ndue(3)'` | 3 lines: `p 06-02 inbox`, `nothing`, `p 06-03 inbox` | cli |
| 11 | A list's unit tasks are its open tasks in order, with a parent replaced by its open subtasks. A blocked one keeps its place | `run $'l = s.create_list(db, "L")\nadd("a", l)\np = add("p", l)\nx, y, z = (sub(p, n) for n in "xyz")\nadd("b", l)\ndone(x)\nblock(y)\nshow(q.unit_tasks(db, l.id))'` | `a y* z b` | cli |
| 12 | The counts: a parent with three subtasks is one open task and three unit tasks. Checklist tasks aren't counted | `run $'l = s.create_list(db, "L")\np = add("p", l)\nfor n in "xyz": sub(p, n)\nadd("i", due_date=D(3))\nadd("j")\nrep("r", D(9))\nchecklist("check")\no = q.overview(db, D(3))\nprint(o.inbox_open_count, o.due_count, o.recurring_count)\nfor x in o.lists: print(x.name, x.open_count, x.open_unit_count)'` | 2 lines: `2 1 1`, `L 1 3` | cli |
| 13 | Every tag in use is listed once, in order | `run $'add("a", tags=["pc", "phone"])\nadd("b", tags=["PC", "home"])\nprint(q.tag_names(db))'` | `['home', 'pc', 'phone']` | cli |
| 14 | A list of 500 tasks loads quickly | `run $'l = s.create_list(db, "L")\nfor n in range(500): db.add(Task(title=f"t{n}", place="list", list_id=l.id, position=n))\ndb.commit()\nstart = time.perf_counter()\nrows = q.list_tasks(db, l.id)\nprint(len(rows), time.perf_counter() - start < 0.3)'` | `500 True` | cli |
| 15 | A done task that was once blocked isn't blocked, and as a done subtask it doesn't make its open parent blocked | `run $'p = add("p")\nblock(p)\nx = sub(p, "x")\ndone(x)\ns.delete_task(db, x.id)\nprint(p.status, p.blocked_reason)\nshow(q.inbox_tasks(db, status="done"))\nfor value in (True, False): show(q.inbox_tasks(db, status="all", blocked=value))\no = add("o")\nsub(o, "y")\ns.move_task(db, p.id, place="subtask", parent_id=o.id)\nfor value in (True, False): show(q.inbox_tasks(db, blocked=value))'` | 6 lines: `done waiting`, `p`, `nothing`, `p`, `nothing`, `o(y p)` | cli |
| 16 | A parent's own earlier block is ignored while it has subtasks | `run $'p = add("p", due_date=D(1))\nblock(p)\nshow(q.inbox_tasks(db))\nsub(p, "x", due_date=D(1))\nprint(p.blocked_reason)\nshow(q.inbox_tasks(db))\nshow(i.task for i in q.due_view(db, D(3)))\nfor value in (True, False): show(q.inbox_tasks(db, blocked=value))'` | 6 lines: `p*`, `waiting`, `p(x)`, `p(x)`, `nothing`, `p(x)` | cli |
