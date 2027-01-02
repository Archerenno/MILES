# Manual Parents and Subtasks Testing (dev/test-only)

Covers parents and subtasks in `miles.tasks.service` (PR #435, issue #184). A small script calls them directly; the routes that use some of them are in [`task-routes.md`](task-routes.md). The order of tasks and lists is in [`task-ordering-service.md`](task-ordering-service.md), and editing, tags, completion and blocking are in [`task-editing.md`](task-editing.md).

Run everything in Git Bash from the worktree root, after `npm run setup`. No row needs the app running. All data is made up, and each run uses its own new database in a temporary folder, which it deletes. Lines from `uv` that start with `warning:` don't matter. Run this block once; it must end with `ready`.

```bash
mkdir -p "${TEMP:-/tmp}/miles-pr435"
cat > "${TEMP:-/tmp}/miles-pr435/run.py" <<'PY'
# Usage: run.py CODE   Runs CODE with the service on a new database.
import os, sys, tempfile
from datetime import date, datetime, UTC
from pathlib import Path
from sqlmodel import Session, select

folder = tempfile.TemporaryDirectory()
os.environ["MILES_DB_PATH"] = str(Path(folder.name, "miles.db"))
os.environ["MILES_PRIVATE_DIR"] = str(Path(folder.name, "private"))
from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.migrate import migrate_to_head
from miles.db.tasks import Tag, Task, TaskList
from miles.tasks import service as s
from miles.tasks.clock import FixedClock
from miles.tasks.errors import TaskError

migrate_to_head(load_settings())
engine = create_db_engine(load_settings())
db = Session(engine)
DAY = date(2031, 6, 9)

def add(title, to=None, **fields):
    "A task in the inbox, or at the end of the list `to`."
    task = s.create_inbox_task(db, title, **fields)
    return s.move_task(db, task.id, place="list", list_id=to.id) if to else task

def sub(title, parent, **fields):
    return s.create_subtask(db, parent.id, title, **fields)

def done(task, hour=8):
    s.complete_task(db, task.id, clock=FixedClock(DAY, datetime(2031, 6, 9, hour, tzinfo=UTC)))

def under(task, parent, before=None):
    s.move_task(db, task.id, place="subtask", parent_id=parent.id, before_id=before.id if before else None)

def show():
    "The inbox, each list and each parent, with its rows in order. * is done."
    tasks = sorted(db.exec(select(Task)), key=lambda t: t.position or 0)
    def line(name, rows):
        print(f"{name}:", *(f"{t.title}={t.position}{'*' if t.status == 'done' else ''}" for t in rows))
    line("inbox", [t for t in tasks if t.place == "inbox"])
    for l in sorted(db.exec(select(TaskList)), key=lambda l: l.position):
        line(l.name, [t for t in tasks if t.list_id == l.id])
    for p in sorted(tasks, key=lambda t: t.id):
        if kids := [t for t in tasks if t.parent_id == p.id]:
            line(f"under {p.title}", kids)

def no(action, *args, **fields):
    "Calls the action and prints how it was refused."
    try:
        action(db, *args, **fields)
        print("ACCEPTED")
    except TaskError as error:
        print(error.status, error.code, error.detail)

try:
    exec(sys.argv[1])
finally:
    db.close(); engine.dispose(); folder.cleanup()
PY
run() { uv run python "${TEMP:-/tmp}/miles-pr435/run.py" "$1"; }
echo ready
```

`run` is a shell function, so run the block again in a new terminal. Each line of `show()` is one container, with `title=position` for each row in order and `*` after a done one. A traceback in any row is a failure. When finished, `rm -rf "${TEMP:-/tmp}/miles-pr435"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A parent moved to another list keeps its three subtasks in order. It isn't a unit task, and its subtasks are | `run $'l, m = s.create_list(db, "L"), s.create_list(db, "M")\np = add("p", l)\nkids = [sub(x, p) for x in "abc"]\nadd("q", m)\ns.move_task(db, p.id, place="list", list_id=m.id)\nshow()\nprint(s.is_unit(db, p.id), [s.is_unit(db, k.id) for k in kids])'` | 5 lines: `inbox:`, `L:`, `M: q=0 p=1`, `under p: a=0 b=1 c=2`, `False [True, True, True]` | cli |
| 2 | A parent becomes done when its last open subtask does, with the latest completion time of its subtasks, and opens again when one is reopened | `run $'p = add("p")\na, b = sub("a", p), sub("b", p)\ndone(b, 9)\nprint(p.status, p.completed_at)\ndone(a, 8)\nprint(p.status, p.completed_at)\ns.reopen_task(db, a.id)\nprint(p.status, p.completed_at)'` | 3 lines: `open None`, `done 2031-06-09 09:00:00+00:00`, `open None` | cli |
| 3 | A parent can't be completed, reopened or blocked directly | `run $'p = add("p")\na = sub("a", p)\nno(s.complete_task, p.id, clock=FixedClock(DAY))\nno(s.block_task, p.id, "waiting")\ndone(a)\nno(s.reopen_task, p.id)\nshow()'` | 5 lines: `409 parent_not_completable A parent is done when its subtasks are.`, `409 parent_not_blockable A parent can't be blocked. Block a subtask instead.`, `409 parent_not_completable A parent is done when its subtasks are.`, `inbox: p=0*`, `under p: a=0*` | cli |
| 4 | A new subtask goes to the end and reopens a done parent | `run $'p = add("p")\ndone(sub("a", p))\nshow()\nsub("b", p)\nshow()'` | 4 lines: `inbox: p=0*`, `under p: a=0*`, `inbox: p=0`, `under p: a=0* b=1` | cli |
| 5 | A parent becomes done when its last open subtask is deleted or moved out | `run $'for leave in ("delete", "move"):\n    p = add(leave)\n    a, b = sub("a", p), sub("b", p)\n    done(b)\n    s.delete_task(db, a.id) if leave == "delete" else s.move_task(db, a.id, place="inbox")\nshow()'` | 3 lines: `inbox: delete=0* move=1* a=2`, `under delete: b=0*`, `under move: b=0*` | cli |
| 6 | A subtask can be reordered within its parent and moved before a given subtask of another, and both parents' statuses follow | `run $'p, q = add("p"), add("q")\na, b, c = (sub(x, p) for x in "abc")\nd = sub("d", q)\nunder(c, p, a)\nshow()\nfor t in (a, b, d): done(t)\nunder(c, q, d)\nshow()'` | 6 lines: `inbox: p=0 q=1`, `under p: c=0 a=1 b=2`, `under q: d=0`, `inbox: p=0* q=1`, `under p: a=0* b=1*`, `under q: c=0 d=1*` | cli |
| 7 | A top-level task can be moved under another task, and out again to a list | `run $'l = s.create_list(db, "L")\np, a, z = add("p"), add("a"), add("z")\nunder(a, p)\nshow()\ns.move_task(db, a.id, place="list", list_id=l.id)\nshow()'` | 5 lines: `inbox: p=0 z=1`, `L:`, `under p: a=0`, `inbox: p=0 z=1`, `L: a=0` | cli |
| 8 | A task that loses its last subtask is a unit task again, still has its own date, type, length, tag and block, and can be completed | `run $'p = add("p", due_date=DAY, deadline_type="hard", rough_minutes=45, tags=["desk"])\ns.block_task(db, p.id, "unavailable", tag="desk")\nvalues = lambda: print(s.is_unit(db, p.id), p.status, p.due_date, p.deadline_type, p.rough_minutes, p.blocked_reason, db.get(Tag, p.blocked_tag_id).name)\na = sub("a", p)\nvalues()\ns.delete_task(db, a.id)\nvalues()\ndone(p)\nprint(p.status)'` | 3 lines: `False open 2031-06-09 hard 45 unavailable desk`, `True open 2031-06-09 hard 45 unavailable desk`, `done` | cli |
| 9 | A task that loses its last subtask while done stays done, and can then be reopened directly | `run $'p = add("p")\na = sub("a", p)\ndone(a)\ns.move_task(db, a.id, place="inbox")\nshow()\ns.reopen_task(db, p.id)\nshow()'` | 2 lines: `inbox: p=0* a=1*`, `inbox: p=0 a=1*` | cli |
| 10 | No task can be its own parent or make a second level, and a repeating task can't have subtasks. A refusal changes nothing | `run $'p, q = add("p"), add("q")\na = sub("a", p)\nr = Task(title="r", place="recurring", due_date=DAY, deadline_type="soft", recur_unit="day", recur_interval=1, recur_anchor=DAY, overdue_policy="must_do")\ndb.add(r); db.flush()\nfor t, parent in ((q, q), (p, p), (q, a), (p, a), (q, r), (p, q)):\n    no(s.move_task, t.id, place="subtask", parent_id=parent.id)\nno(s.create_subtask, a.id, "x")\nno(s.create_subtask, r.id, "x")\nshow()'` | 10 lines: `409 task_own_parent A task can't be its own subtask.` twice, `409 parent_is_subtask A subtask can't have subtasks.` twice, `409 recurring_no_subtasks A repeating task can't have subtasks.`, `409 task_has_subtasks A task with subtasks can't become a subtask.`, `409 parent_is_subtask A subtask can't have subtasks.`, `409 recurring_no_subtasks A repeating task can't have subtasks.`, `inbox: p=0 q=1`, `under p: a=0` | cli |
| 11 | Deleting a parent deletes its subtasks and their tags, and returns how many subtasks went. A task without any returns 0 | `run $'p, q = add("p"), add("q")\nsub("a", p, tags=["desk"]); sub("b", p)\nprint(s.delete_task(db, p.id), len(db.exec(select(Tag)).all()))\nshow()\nprint(s.delete_task(db, q.id))'` | 3 lines: `2 0`, `inbox: q=0`, `0` | cli |
| 12 | An unknown parent is not found, a subtask move needs a parent and nothing else, and a bad title is refused without reopening a done parent | `run $'l = s.create_list(db, "L")\np, q = add("p"), add("q")\ndone(p)\nno(s.create_subtask, 999, "x")\nno(s.is_unit, 999)\nno(s.move_task, q.id, place="subtask", parent_id=999)\nno(s.move_task, q.id, place="subtask")\nno(s.move_task, q.id, place="subtask", parent_id=p.id, list_id=l.id)\nno(s.create_subtask, p.id, " ")\nshow()'` | 8 lines: `404 not_found That task no longer exists.` three times, `422 validation_failed Move a task to the inbox, to one list or under one task.` twice, `422 validation_failed A title needs 1 to 200 characters.`, `inbox: p=0* q=1`, `L:` | cli |
| 13 | Nothing is committed: a rollback undoes a new subtask and the parent's change of status | `run $'p = add("p")\ndone(p)\ndb.commit()\nsub("a", p)\nshow()\ndb.rollback()\nshow()'` | 3 lines: `inbox: p=0`, `under p: a=0`, `inbox: p=0*` | cli |

Random sequences of subtask creates, moves and deletions are in row 14 of [`task-ordering-service.md`](task-ordering-service.md).
