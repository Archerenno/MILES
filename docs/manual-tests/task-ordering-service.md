# Manual Task Ordering and Service Testing (dev/test-only)

Covers the order of lists and tasks, `miles.tasks.ordering`, and the actions on them, `miles.tasks.service` (PR #390, issue #182). A small script calls them directly; the routes that use them are in [`task-routes.md`](task-routes.md). Editing, tags, completion and blocking are in [`task-editing.md`](task-editing.md), and parents and subtasks in [`task-parents.md`](task-parents.md).

Run everything in Git Bash from the worktree root, after `npm run setup`. No row needs the app running. All data is made up, and each run uses its own new database in a temporary folder, which it deletes. Lines from `uv` that start with `warning:` don't matter. Run this block once; it must end with `ready`.

```bash
mkdir -p "${TEMP:-/tmp}/miles-pr390"
cat > "${TEMP:-/tmp}/miles-pr390/run.py" <<'EOF'
# Usage: run.py CODE   Runs CODE with the service on a new database.
import os, sys, tempfile
from datetime import date, datetime, UTC
from pathlib import Path
from sqlalchemy import event
from sqlmodel import Session, select

folder = tempfile.TemporaryDirectory()
os.environ["MILES_DB_PATH"] = str(Path(folder.name, "miles.db"))
os.environ["MILES_PRIVATE_DIR"] = str(Path(folder.name, "private"))
from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.migrate import migrate_to_head
from miles.db.tasks import Task, TaskList
from miles.tasks import service as s
from miles.tasks.errors import TaskError

migrate_to_head(load_settings())
engine = create_db_engine(load_settings())
db = Session(engine)

def add(title, to=None, **fields):
    "A task in the inbox, or at the end of the list `to`."
    task = s.create_inbox_task(db, title, **fields)
    return s.move_task(db, task.id, place="list", list_id=to.id) if to else task

def done(task):
    task.status, task.completed_at = "done", datetime(2031, 6, 2, tzinfo=UTC)
    db.add(task); db.flush()

def sub(title, parent):
    task = Task(title=title, place="subtask", parent_id=parent.id, position=0)
    db.add(task); db.flush()
    return task

def show():
    "Each container: its rows in order, with their stored positions."
    def line(name, rows, label):
        rows = sorted(rows, key=lambda r: (r.position, r.id))
        print(f"{name}:", *(f"{getattr(r, label)}={r.position}" for r in rows))
    lists, tasks = db.exec(select(TaskList)).all(), db.exec(select(Task)).all()
    line("lists", lists, "name")
    line("inbox", [t for t in tasks if t.place == "inbox"], "title")
    for l in sorted(lists, key=lambda l: l.position):
        line(l.name, [t for t in tasks if t.list_id == l.id], "title")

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
EOF
cat > "${TEMP:-/tmp}/miles-pr390/guard.sh" <<'EOF'
# Usage: guard.sh FILE SOURCE TEST_FILE   Adds FILE, runs the test, removes FILE.
[ ! -e "$1" ] || { echo "STOP: $1 already exists"; exit 1; }
trap 'rm -f "$1"' EXIT
printf '%b\n' "$2" > "$1"
uv run pytest -q "$3" 2>&1 | grep -e "Left contains" -e "^FAILED" -e passed
rm -f "$1"
git status --short src
EOF
run() { uv run python "${TEMP:-/tmp}/miles-pr390/run.py" "$1"; }
echo ready
```

`run` is a shell function, so run the block again in a new terminal. Each printed line of `show()` is one container, with `title=position` for each row in order. Row 13 adds a temporary file under `src/` and removes it again, so run it with no other test run going; a line such as `?? src/...` at the end is a failure. When finished, `rm -rf "${TEMP:-/tmp}/miles-pr390"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | An inbox task moved before the second of three list tasks is second, and both places are numbered from 0 with no gap | `run $'l = s.create_list(db, "L")\na, b, c = (add(x, l) for x in "abc")\nx, y, z = (add(t) for t in "xyz")\ns.move_task(db, y.id, place="list", list_id=l.id, before_id=b.id)\nshow()'` | 3 lines: `lists: L=0`, `inbox: x=0 z=1`, `L: a=0 y=1 b=2 c=3` | cli |
| 2 | A new task goes to the end of the inbox with its title trimmed, and a due date without a type is soft | `run $'add("first")\nt = add("  second  ", due_date=date(2031, 6, 9))\nprint(repr(t.title), t.place, t.position, t.status, t.deadline_type)\nprint(add("third").deadline_type)\nprint(add("fourth", due_date=date(2031, 6, 9), deadline_type="hard").deadline_type)'` | 3 lines: `'second' inbox 1 open soft`, `None`, `hard` | cli |
| 3 | A move to before a task that isn't in the destination is refused and changes nothing | `run $'l = s.create_list(db, "L")\na, b, c = (add(x, l) for x in "abc")\nx = add("x")\nno(s.move_task, x.id, place="list", list_id=l.id, before_id=999)\nno(s.move_task, a.id, place="list", list_id=l.id, before_id=x.id)\nshow()'` | 5 lines: `409 stale_order The order has changed. Reload and try again.`, `409 stale_order The order has changed. Reload and try again.`, `lists: L=0`, `inbox: x=0`, `L: a=0 b=1 c=2` | cli |
| 4 | Tasks and lists can be put first, last or before themselves (which changes nothing) | `run $'l = s.create_list(db, "L")\na, b, c = (add(x, l) for x in "abc")\nm = s.create_list(db, "M")\nn = s.create_list(db, "N")\ns.move_task(db, c.id, place="list", list_id=l.id, before_id=a.id)\ns.move_task(db, a.id, place="list", list_id=l.id)\ns.move_task(db, b.id, place="list", list_id=l.id, before_id=b.id)\ns.move_list(db, n.id, l.id)\nshow()'` | 5 lines: `lists: N=0 L=1 M=2`, `inbox:`, `N:`, `L: c=0 b=1 a=2`, `M:` | cli |
| 5 | A gap or a duplicate put in by hand is repaired by the next change | `run $'l = s.create_list(db, "L")\na, b, c = (add(x, l) for x in "abc")\na.position, b.position, c.position = 4, 4, 9\ndb.flush()\nshow()\ns.move_task(db, c.id, place="list", list_id=l.id, before_id=b.id)\nshow()'` | 6 lines: `lists: L=0`, `inbox:`, `L: a=4 b=4 c=9`, `lists: L=0`, `inbox:`, `L: a=0 c=1 b=2` | cli |
| 6 | A move writes only the rows whose position changed | `run $'l = s.create_list(db, "L")\nts = [add(f"t{i}", l) for i in range(10)]\nwrites = []\nevent.listen(engine, "before_cursor_execute", lambda c, cur, q, p, ctx, many: writes.extend(p if many else [p]) if q.startswith("UPDATE") else None)\ns.move_task(db, ts[9].id, place="list", list_id=l.id, before_id=ts[7].id)\nprint(len(writes), "rows written")\nshow()'` | 4 lines: `3 rows written`, `lists: L=0`, `inbox:`, `L: t0=0 t1=1 t2=2 t3=3 t4=4 t5=5 t6=6 t9=7 t7=8 t8=9`. Before the move, `t9` was at 9 | cli |
| 7 | A list with an open task, or an open subtask, can't be deleted | `run $'l = s.create_list(db, "L")\na = add("a", l)\nno(s.delete_list, l.id)\nkid = sub("kid", a)\ndone(a)\nno(s.delete_list, l.id)\nshow()'` | 5 lines: `409 list_not_empty Finish or move the list's open tasks first.`, `409 list_not_empty Finish or move the list's open tasks first.`, `lists: L=0`, `inbox:`, `L: a=0` | cli |
| 8 | Deleting a list removes its done tasks and their subtasks, returns how many, and closes the gap between the lists | `run $'k, l, m = (s.create_list(db, n) for n in "KLM")\na, b = add("a", l), add("b", l)\nkid = sub("kid", a)\nadd("keep", m)\nfor t in (a, b, kid): done(t)\nprint(s.delete_list(db, l.id))\ndb.expire_all()\nshow()'` | 5 lines: `3`, `lists: K=0 M=1`, `inbox:`, `K:`, `M: keep=0` | cli |
| 9 | Bad titles, notes, dates, types and lengths are refused, and nothing is stored | `run $'for f in ({"title": "  "}, {"title": "x" * 201}, {"notes": "x" * 10001}, {"due_date": date(1999, 12, 31)}, {"deadline_type": "soft"}, {"due_date": date(2031, 6, 9), "deadline_type": "firm"}, {"rough_minutes": 0}, {"rough_minutes": 1441}):\n    no(s.create_inbox_task, **{"title": "ok", **f})\nshow()'` | 10 lines: `422 validation_failed A title needs 1 to 200 characters.`, `422 validation_failed A title needs 1 to 200 characters.`, `422 validation_failed Notes can have at most 10,000 characters.`, `422 validation_failed A due date must be between 2000 and 2100.`, `422 validation_failed A deadline type needs a due date.`, `422 validation_failed A deadline type is hard or soft.`, `422 validation_failed A rough length is 1 to 1440 minutes.`, `422 validation_failed A rough length is 1 to 1440 minutes.`, `lists:`, `inbox:` | cli |
| 10 | List names are trimmed, can't be empty or longer than 80, and can't repeat in another case. A list can change its own case | `run $'l = s.create_list(db, "  Éclair ")\nm = s.create_list(db, "M")\nno(s.create_list, " ")\nno(s.create_list, "x" * 81)\nno(s.create_list, "éCLAIR")\nno(s.rename_list, m.id, "éclair")\ns.rename_list(db, l.id, "ÉCLAIR")\nshow()'` | 8 lines: `422 validation_failed A list name needs 1 to 80 characters.`, `422 validation_failed A list name needs 1 to 80 characters.`, `409 list_name_taken Another list already has that name.`, `409 list_name_taken Another list already has that name.`, `lists: ÉCLAIR=0 M=1`, `inbox:`, `ÉCLAIR:`, `M:` | cli |
| 11 | A subtask can be moved out to the inbox, a destination must be the inbox, one list or one parent, and an unknown id is not found | `run $'l = s.create_list(db, "L")\na = add("a", l)\nkid = sub("kid", a)\ns.move_task(db, kid.id, place="inbox")\nno(s.move_task, a.id, place="list")\nno(s.move_task, a.id, place="inbox", list_id=l.id)\nno(s.move_task, a.id, place="list", list_id=999)\nno(s.delete_task, 999)\nshow()'` | 7 lines: `422 validation_failed Move a task to the inbox, to one list or under one task.`, `422 validation_failed Move a task to the inbox, to one list or under one task.`, `404 not_found That list no longer exists.`, `404 not_found That task no longer exists.`, `lists: L=0`, `inbox: kid=0`, `L: a=0` | cli |
| 12 | Deleting a task closes its gap and takes its subtasks. Nothing is committed: a rollback undoes it all | `run $'l = s.create_list(db, "L")\na, b, c = (add(x, l) for x in "abc")\nsub("kid", a)\ndb.commit()\ns.delete_task(db, a.id)\nshow()\nprint(len(db.exec(select(Task)).all()))\ndb.rollback()\nshow()\nprint(len(db.exec(select(Task)).all()))'` | 8 lines: `lists: L=0`, `inbox:`, `L: b=0 c=1`, `2`, `lists: L=0`, `inbox:`, `L: a=0 b=1 c=2`, `4`. The second half, after the rollback, shows `a` and all four tasks back | cli |
| 13 | Code elsewhere that writes a position fails the guard test | `bash "${TEMP:-/tmp}/miles-pr390/guard.sh" src/miles/tasks/_tmp.py "task.position = 1" tests/test_tasks_position_guard.py` | Names `miles/tasks/_tmp.py:1`. The only `FAILED` line is `test_only_ordering_writes_a_position`. The last line starts `1 failed` | cli |
| 14 | 1,200 random creates (subtasks too), moves (into and out of parents too), deletions, completions, reopens, tag changes, blocks, unblocks, and repeat rules set and removed keep every container, including each parent's subtasks, in the right order from 0, never make a second level, and keep every task's status, tags and block right with no unused tag left, checked after each one | `uv run pytest -q tests/test_tasks_ordering_property.py` | The summary line says `3 passed` and nothing failed | cli |
