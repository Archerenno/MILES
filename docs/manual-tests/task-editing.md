# Manual Task Editing, Tags, Completion and Blocking Testing (dev/test-only)

Covers editing, tagging, completing, reopening, blocking and unblocking one task in `miles.tasks.service` (PR #405, issue #183). Nothing in the app uses them yet, so a small script calls them directly. The order of tasks and lists is in [`task-ordering-service.md`](task-ordering-service.md), parents and subtasks are in [`task-parents.md`](task-parents.md), and repeating tasks are in [`recurring-tasks.md`](recurring-tasks.md).

Run everything in Git Bash from the worktree root, after `npm run setup`. No row needs the app running. All data is made up, and each run uses its own new database in a temporary folder, which it deletes. Lines from `uv` that start with `warning:` don't matter. Run this block once; it must end with `ready`.

```bash
mkdir -p "${TEMP:-/tmp}/miles-pr405"
cat > "${TEMP:-/tmp}/miles-pr405/run.py" <<'EOF'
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
from miles.db.tasks import Tag, Task, TaskTag
from miles.tasks import service as s
from miles.tasks.clock import FixedClock
from miles.tasks.errors import TaskError

migrate_to_head(load_settings())
engine = create_db_engine(load_settings())
db = Session(engine)
DAY = date(2031, 6, 9)
clock = FixedClock(DAY, datetime(2031, 6, 9, 8, 30, tzinfo=UTC))

def add(title, **fields):
    return s.create_inbox_task(db, title, **fields)

def repeat(title):
    "A repeating task, made by hand."
    task = Task(title=title, place="recurring", due_date=DAY, deadline_type="soft",
                recur_unit="day", recur_interval=1, recur_anchor=DAY, overdue_policy="must_do")
    db.add(task); db.flush()
    return task

def sub(title, parent):
    task = Task(title=title, place="subtask", parent_id=parent.id, position=0)
    db.add(task); db.flush()
    return task

def names(task=None):
    "The names of a task's tags, or of every stored tag."
    query = select(Tag.name)
    if task: query = query.join(TaskTag).where(TaskTag.task_id == task.id)
    return sorted(db.exec(query))

def block(task):
    tag = db.get(Tag, task.blocked_tag_id).name if task.blocked_tag_id else None
    return f"{task.blocked_reason}/{tag}"

def no(action, *args, **fields):
    "Calls the action and prints how it was refused."
    try:
        action(db, *args, **fields)
        print("ACCEPTED")
    except TaskError as error:
        print(error.status, error.code, error.detail)

try:
    exec(sys.argv[1])
    db.commit()
finally:
    db.close(); engine.dispose(); folder.cleanup()
EOF
run() { uv run python "${TEMP:-/tmp}/miles-pr405/run.py" "$1"; }
echo ready
```

`run` is a shell function, so run the block again in a new terminal. A traceback in any row is a failure. When finished, `rm -rf "${TEMP:-/tmp}/miles-pr405"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | An edit changes only the fields it is given. The title is trimmed and notes are kept as typed | `run $'t = add("old", notes="n", rough_minutes=5, tags=["desk"])\ns.update_task(db, t.id, clock=clock, title="  new  ", rough_minutes=30)\nprint(repr(t.title), repr(t.notes), t.rough_minutes, names(t))\ns.update_task(db, t.id, clock=clock, notes=" as typed ")\nprint(repr(t.title), repr(t.notes), t.rough_minutes, names(t))'` | 2 lines: `'new' 'n' 30 ['desk']`, `'new' ' as typed ' 30 ['desk']` | cli |
| 2 | `None` clears notes, rough length and tags, but a title can't be cleared | `run $'t = add("a", notes="n", rough_minutes=5, tags=["desk"])\ns.update_task(db, t.id, clock=clock, notes=None, rough_minutes=None, tags=None)\nprint(repr(t.notes), t.rough_minutes, names(t), names())\nno(s.update_task, t.id, clock=clock, title=None)\nprint(t.title)'` | 3 lines: `'' None [] []`, `422 validation_failed A title needs 1 to 200 characters.`, `a` | cli |
| 3 | A date without a type is soft, a new date keeps a hard type, clearing the type makes it soft, and clearing the date clears both | `run $'t = add("a")\nfor f in ({"due_date": DAY}, {"deadline_type": "hard"}, {"due_date": date(2031, 7, 1)}, {"deadline_type": None}, {"due_date": None}):\n    s.update_task(db, t.id, clock=clock, **f)\n    print(t.due_date, t.deadline_type)'` | 5 lines: `2031-06-09 soft`, `2031-06-09 hard`, `2031-07-01 hard`, `2031-07-01 soft`, `None None` | cli |
| 4 | The first and last allowed dates are accepted and the days outside them are refused | `run $'t = add("a")\nfor d in (date(2000, 1, 1), date(2100, 12, 31)):\n    s.update_task(db, t.id, clock=clock, due_date=d)\n    print(t.due_date)\nfor d in (date(1999, 12, 31), date(2101, 1, 1)):\n    no(s.update_task, t.id, clock=clock, due_date=d)\nprint(t.due_date)'` | 5 lines: `2000-01-01`, `2100-12-31`, `422 validation_failed A due date must be between 2000 and 2100.`, `422 validation_failed A due date must be between 2000 and 2100.`, `2100-12-31` | cli |
| 5 | One bad field refuses the whole edit, good fields included | `run $'t = add("a", tags=["desk"])\nno(s.update_task, t.id, clock=clock, title="b", tags=["phone"], rough_minutes=0)\nno(s.update_task, t.id, clock=clock, title="b", tags=[" "])\nno(s.update_task, t.id, clock=clock, title="b", tags=["x" * 41])\nno(s.update_task, t.id, clock=clock, title="b", deadline_type="hard")\nprint(t.title, names())'` | 5 lines: `422 validation_failed A rough length is 1 to 1440 minutes.`, `422 validation_failed A tag needs 1 to 40 characters.`, `422 validation_failed A tag needs 1 to 40 characters.`, `422 validation_failed A deadline type needs a due date.`, `a ['desk']` | cli |
| 6 | Tags are trimmed, lower-case and shared between tasks, and a new list replaces the old set. A tag nobody uses any more is deleted | `run $'a = add("a", tags=["  Library ", "LIBRARY", "Desk"])\nb = add("b", tags=["library"])\nprint(names(a), names(b), names())\ns.update_task(db, a.id, clock=clock, tags=["Phone"])\nprint(names(a), names(b), names())'` | 2 lines: `['desk', 'library'] ['library'] ['desk', 'library']`, `['phone'] ['library'] ['library', 'phone']` | cli |
| 7 | Deleting a task deletes the last use of its tags and its subtask's, even while both are blocked on them. A shared tag stays | `run $'a = add("a", tags=["desk", "laptop"])\nadd("b", tags=["desk"])\ns.block_task(db, a.id, "unavailable", tag="laptop")\nk = sub("kid", a)\ns.update_task(db, k.id, clock=clock, tags=["phone"])\ns.block_task(db, k.id, "unavailable", tag="phone")\nprint(names())\ns.delete_task(db, a.id)\nprint(names())'` | 2 lines: `['desk', 'laptop', 'phone']`, `['desk']` | cli |
| 8 | Deleting a list deletes the tags only its done tasks had | `run $'l = s.create_list(db, "L")\na = add("a", tags=["desk", "laptop"])\nadd("b", tags=["desk"])\ns.move_task(db, a.id, place="list", list_id=l.id)\ns.complete_task(db, a.id, clock=clock)\nprint(s.delete_list(db, l.id), names())'` | `1 ['desk']` | cli |
| 9 | Completing stores the clock's time and keeps the place. Reopening puts the task back at its old position | `run $'a, b, c = (add(x) for x in "abc")\nshow = lambda: print(b.status, b.completed_at, [t.position for t in (a, b, c)])\ns.complete_task(db, b.id, clock=clock)\nshow()\ns.reopen_task(db, b.id)\nshow()'` | 2 lines: `done 2031-06-09 08:30:00+00:00 [0, 1, 2]`, `open None [0, 1, 2]` | cli |
| 10 | Completing a done task again keeps the first time, and reopening an open one does nothing | `run $'a = add("a")\ns.reopen_task(db, a.id)\nprint(a.status, a.completed_at)\ns.complete_task(db, a.id, clock=clock)\ns.complete_task(db, a.id, clock=FixedClock(date(2031, 7, 1), datetime(2031, 7, 1, tzinfo=UTC)))\nprint(a.status, a.completed_at)'` | 2 lines: `open None`, `done 2031-06-09 08:30:00+00:00` | cli |
| 11 | Each reason blocks a task, a new block replaces the old one, and unblocking clears it without touching the rest | `run $'a = add("a", due_date=DAY, tags=["laptop"])\nfor reason, tag in (("unavailable", " LapTop "), ("purchase", None), ("waiting", None)):\n    s.block_task(db, a.id, reason, tag=tag)\n    print(block(a))\ns.unblock_task(db, a.id)\ns.unblock_task(db, a.id)\nprint(block(a), a.status, a.position, a.due_date, names(a))'` | 4 lines: `unavailable/laptop`, `purchase/None`, `waiting/None`, `None/None open 0 2031-06-09 ['laptop']` | cli |
| 12 | A tag the task doesn't have, an unknown reason, and a missing or extra tag are each refused, and the task stays unblocked | `run $'a = add("a", tags=["laptop"])\nadd("b", tags=["phone"])\nno(s.block_task, a.id, "unavailable", tag="phone")\nno(s.block_task, a.id, "tired")\nno(s.block_task, a.id, "unavailable")\nno(s.block_task, a.id, "purchase", tag="laptop")\nprint(block(a))'` | 5 lines: `409 tag_not_on_task The task doesn't have that tag.`, `422 unknown_blocked_reason A task is blocked as unavailable, purchase or waiting.`, `422 validation_failed Name a tag when, and only when, something is unavailable.`, `422 validation_failed Name a tag when, and only when, something is unavailable.`, `None/None` | cli |
| 13 | Completing a blocked task clears the block, reopening doesn't bring it back, and a done task can't be blocked | `run $'a = add("a", tags=["laptop"])\ns.block_task(db, a.id, "unavailable", tag="laptop")\ns.complete_task(db, a.id, clock=clock)\nprint(a.status, block(a), names(a))\nno(s.block_task, a.id, "waiting")\ns.reopen_task(db, a.id)\nprint(a.status, block(a))'` | 3 lines: `done None/None ['laptop']`, `409 task_done A done task can't be blocked.`, `open None/None` | cli |
| 14 | Taking off the tag a task is blocked on clears the block. Taking off a tag leaves any other reason | `run $'a = add("a", tags=["desk", "laptop"])\ns.block_task(db, a.id, "unavailable", tag="laptop")\ns.update_task(db, a.id, clock=clock, tags=["laptop"])\nprint(block(a), names())\ns.update_task(db, a.id, clock=clock, tags=["desk"])\nprint(block(a), names())\ns.block_task(db, a.id, "purchase")\ns.update_task(db, a.id, clock=clock, tags=[])\nprint(block(a), names())'` | 3 lines: `unavailable/laptop ['laptop']`, `None/None ['desk']`, `purchase/None []` | cli |
| 15 | A repeating task can't be completed without saying which date, reopened with nothing to undo, or left without a due date, but its other fields can be edited | `run $'r = repeat("r")\nno(s.complete_task, r.id, clock=clock)\nno(s.reopen_task, r.id)\nno(s.update_task, r.id, clock=clock, due_date=None)\ns.update_task(db, r.id, clock=clock, title="renamed")\nprint(r.title, r.status, r.due_date)'` | 4 lines: `422 validation_failed Say which date of a repeating task is done.`, `409 nothing_to_reopen There is no completion to undo.`, `409 recurring_needs_due_date A repeating task needs a due date.`, `renamed open 2031-06-09` | cli |
| 16 | An unknown task is not found by any of the five actions | `run $'no(s.update_task, 999, clock=clock, title="x")\nno(s.complete_task, 999, clock=clock)\nno(s.reopen_task, 999)\nno(s.block_task, 999, "waiting")\nno(s.unblock_task, 999)'` | 5 lines, each `404 not_found That task no longer exists.` | cli |
| 17 | Nothing is committed: a rollback undoes an edit, its tags and a completion | `run $'a = add("a", tags=["desk"])\ndb.commit()\ns.update_task(db, a.id, clock=clock, title="b", tags=["phone"])\ns.complete_task(db, a.id, clock=clock)\nprint(a.title, a.status, names())\ndb.rollback()\nprint(a.title, a.status, names())'` | 2 lines: `b done ['phone']`, `a open ['desk']` | cli |
