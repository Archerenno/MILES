# Manual Checklist Templates and Series Testing (dev/test-only)

Covers checklist templates and series (`miles.tasks.checklists`), generating their occurrences (`miles.tasks.catchup`) and the rules for generated tasks (`miles.tasks.service`) (PR #508, issue #187). Nothing in the app uses them yet, so a small script calls them directly. Catch-up for repeating tasks is in [`recurring-tasks.md`](recurring-tasks.md).

Run everything in Git Bash from the worktree root, after `npm run setup`. No row needs the app running. All data is made up, and each run uses its own new database in a temporary folder, which it deletes. Lines from `uv` that start with `warning:` don't matter. Run this block once; it must end with `ready`.

```bash
mkdir -p "${TEMP:-/tmp}/miles-pr508"
cat > "${TEMP:-/tmp}/miles-pr508/run.py" <<'PY'
# Usage: run.py CODE   Runs CODE with the checklist service on a new database.
import os, sys, tempfile
from datetime import date
from pathlib import Path
from sqlmodel import Session, select

folder = tempfile.TemporaryDirectory()
os.environ["MILES_DB_PATH"] = str(Path(folder.name, "miles.db"))
os.environ["MILES_PRIVATE_DIR"] = str(Path(folder.name, "private"))
from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.checklists import ChecklistOccurrence, ChecklistOccurrenceTask
from miles.db.migrate import migrate_to_head
from miles.db.tasks import Task
from miles.tasks import checklists as c, service as s
from miles.tasks.catchup import catch_up
from miles.tasks.checklists import Item, Section
from miles.tasks.clock import FixedClock
from miles.tasks.errors import TaskError
from miles.tasks.service import Repeat

migrate_to_head(load_settings())
engine = create_db_engine(load_settings())
db = Session(engine)
TREE = [Section("Before", [Item("Read"), Item("Skim", optional=True)]), Section("After", [Item("Exercises")])]

def D(day, month=3, year=2031):
    return date(year, month, day)

def series(template, label="Monday", first=D(3), last=D(31), unit="day", interval=7):
    "A new series, weekly from 3 March 2031 unless told otherwise."
    return c.create_series(db, template.id, label, first_date=first, last_date=last, recurrence=Repeat(unit, interval))

def dates(x):
    "The dates generated for a series, then the date it is generated through."
    rows = db.exec(select(ChecklistOccurrence).where(ChecklistOccurrence.series_id == x.id))
    print(*sorted(f"{r.occurrence_date:%m-%d}" for r in rows), "| through", x.generated_through)

def items(day):
    "Each generated task on a date, in order: position, section, title, ? if optional, status."
    query = select(ChecklistOccurrenceTask, Task).join(Task).join(ChecklistOccurrence).where(ChecklistOccurrence.occurrence_date == day)
    rows = sorted(db.exec(query), key=lambda r: r[0].position)
    print(", ".join(f"{l.position} {l.section_title}/{t.title}{'?' if l.optional else ''} {t.status}" for l, t in rows) or "none")

def task(title):
    "The first generated task with this title."
    return db.exec(select(Task).where(Task.title == title, Task.place == "checklist").order_by(Task.id)).first()

def count():
    "How many tasks and how many occurrences are stored."
    print(len(db.exec(select(Task)).all()), "tasks,", len(db.exec(select(ChecklistOccurrence)).all()), "occurrences")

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
run() { uv run python "${TEMP:-/tmp}/miles-pr508/run.py" "$1"; }
echo ready
```

`run` is a shell function, so run the block again in a new terminal. `dates()` prints the generated dates as `month-day`. `items()` prints one date's tasks in order, with `?` after an optional one. A traceback in any row is a failure. When finished, `rm -rf "${TEMP:-/tmp}/miles-pr508"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A template is stored trimmed and in order, and listed by name whatever the case | `run $'for name in ("lab b", " Lab C ", "Lab A"): t = c.create_template(db, name, TREE)\nprint(*(r.name for r in c.list_templates(db)), sep=", ")\nfor sec in c.get_template(db, t.id).sections: print(sec.title, [(i.title, i.optional) for i in sec.items])'` | 3 lines: `Lab A, lab b, Lab C`, `Before [('Read', False), ('Skim', True)]`, `After [('Exercises', False)]` | cli |
| 2 | A template is replaced as a whole. A refused replacement changes nothing | `run $'t = c.create_template(db, "Lecture", TREE)\nno(c.replace_template, db, t.id, "New", [Section("Fine"), Section(" ")])\nprint(c.get_template(db, t.id).name, len(c.get_template(db, t.id).sections))\nc.replace_template(db, t.id, "New", [Section("Only", [Item("Second"), Item("First")])])\nr = c.get_template(db, t.id)\nprint(r.name, [(q.title, [i.title for i in q.items]) for q in r.sections])'` | 3 lines: `422 validation_failed A section title needs 1 to 80 characters.`, `Lecture 2`, `New [('Only', ['Second', 'First'])]` | cli |
| 3 | Empty or too long names and titles are refused | `run $'for name, tree in ((" ", []), ("n" * 81, []), ("New", [Section("s" * 81)]), ("New", [Section("Fine", [Item("i" * 201)])])): no(c.create_template, db, name, tree)\nprint(len(c.list_templates(db)))'` | 5 lines: `422 validation_failed A template name needs 1 to 80 characters.`, `422 validation_failed A template name needs 1 to 80 characters.`, `422 validation_failed A section title needs 1 to 80 characters.`, `422 validation_failed An item title needs 1 to 200 characters.`, `0` | cli |
| 4 | Two templates, or two series of one template, can't differ only in case. Another template may reuse a label | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\nno(c.create_template, db, "LECTURE")\nno(series, t, "MONDAY")\nu = c.create_template(db, "Lab")\nprint(series(u, "Monday").label)'` | 3 lines: `409 template_name_taken Another template already has that name.`, `409 series_label_taken Another series of this template already has that label.`, `Monday` | cli |
| 5 | A template that a series uses can't be deleted. Without the series it can | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\nno(c.delete_template, db, t.id)\nc.delete_series(db, x.id)\nc.delete_template(db, t.id)\nprint(len(c.list_templates(db)))'` | 2 lines: `409 template_in_use Delete the template's series first.`, `0` | cli |
| 6 | A series with wrong dates or a wrong rule is refused | `run $'t = c.create_template(db, "Lecture", TREE)\nfor bad in ({"first": D(4), "last": D(3)}, {"first": D(31, 12, 1999)}, {"last": D(1, 1, 2101)}, {"unit": "week"}, {"interval": 0}): no(series, t, **bad)\nprint(len(c.list_series(db)))'` | 6 lines: `422 validation_failed A series can't end before it starts.`, `422 validation_failed A series date must be between 2000 and 2100.`, `422 validation_failed A series date must be between 2000 and 2100.`, `422 validation_failed A task repeats in days, months or years.`, `422 validation_failed A repeat interval is 1 to 999.`, `0` | cli |
| 7 | A series that started in the past gets one occurrence for each date up to today, each with a copy of the template | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ncatch_up(db, D(18))\ndates(x)\nitems(D(3))\nitems(D(17))\ncount()'` | 4 lines: `03-03 03-10 03-17 \| through 2031-03-18`, `0 Before/Read open, 1 Before/Skim? open, 2 After/Exercises open`, `0 Before/Read open, 1 Before/Skim? open, 2 After/Exercises open`, `9 tasks, 3 occurrences` | cli |
| 8 | Nothing is generated before the first date, or after the last one | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t, last=D(16))\ncatch_up(db, D(2))\ndates(x)\ncatch_up(db, D(31))\ndates(x)'` | 2 lines: `\| through None`, `03-03 03-10 \| through 2031-03-16` | cli |
| 9 | Running every day gives the same as running once. Running again, or with an earlier date, adds nothing | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ndb.commit()\ncatch_up(db, D(20))\ndates(x)\ndb.rollback()\nfor day in range(1, 21): catch_up(db, D(day))\ndates(x)\nfor day in (20, 5): catch_up(db, D(day))\ndates(x)\ncount()'` | 4 lines: `03-03 03-10 03-17 \| through 2031-03-20`, `03-03 03-10 03-17 \| through 2031-03-20`, `03-03 03-10 03-17 \| through 2031-03-20`, `9 tasks, 3 occurrences` | cli |
| 10 | Editing a template changes only the dates generated afterwards | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ncatch_up(db, D(3))\nc.replace_template(db, t.id, "Lecture", [Section("New", [Item("Quiz")])])\ncatch_up(db, D(10))\nitems(D(3))\nitems(D(10))'` | 2 lines: `0 Before/Read open, 1 Before/Skim? open, 2 After/Exercises open`, `0 New/Quiz open` | cli |
| 11 | An earlier last date keeps what was generated. A later one adds only the new dates | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ncatch_up(db, D(17))\nc.update_series(db, x.id, last_date=D(3))\ncatch_up(db, D(24))\ndates(x)\nc.update_series(db, x.id, last_date=D(31), label="Mondays")\ncatch_up(db, D(24))\ndates(x)\nprint(x.label)'` | 3 lines: `03-03 03-10 03-17 \| through 2031-03-17`, `03-03 03-10 03-17 03-24 \| through 2031-03-24`, `Mondays` | cli |
| 12 | A refused change to a series changes nothing | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\nno(c.update_series, db, x.id, label="New", last_date=D(2))\nno(c.update_series, db, x.id, label=" ")\nprint(x.label, x.last_date)'` | 3 lines: `422 validation_failed A series can't end before it starts.`, `422 validation_failed A series label needs 1 to 80 characters.`, `Monday 2031-03-31` | cli |
| 13 | A monthly series from the 31st uses the last day of a short month, then returns to the 31st | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t, first=D(31, 1), last=D(30, 4), unit="month", interval=1)\ncatch_up(db, D(1, 5))\ndates(x)'` | `01-31 02-28 03-31 04-30 \| through 2031-04-30` | cli |
| 14 | A generated task can be edited, blocked, completed and reopened, and stays in its checklist | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ncatch_up(db, D(3))\nk, clock = task("Read"), FixedClock(D(3))\ns.update_task(db, k.id, clock=clock, title="Read twice")\ns.block_task(db, k.id, "waiting")\nprint(k.blocked_reason)\ns.complete_task(db, k.id, clock=clock)\nitems(D(3))\ns.reopen_task(db, k.id)\nitems(D(3))'` | 3 lines: `waiting`, `0 Before/Read twice done, 1 Before/Skim? open, 2 After/Exercises open`, `0 Before/Read twice open, 1 Before/Skim? open, 2 After/Exercises open` | cli |
| 15 | A generated task can't be moved, repeat, have subtasks or become a subtask | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ncatch_up(db, D(3))\nk, other = task("Read"), s.create_inbox_task(db, "Other")\nno(s.move_task, db, k.id, place="inbox")\nno(s.move_task, db, k.id, place="subtask", parent_id=other.id)\nno(s.move_task, db, other.id, place="subtask", parent_id=k.id)\nno(s.create_subtask, db, k.id, "New")\nno(s.update_task, db, k.id, clock=FixedClock(D(3)), recurrence=Repeat("day", 1))'` | 5 lines: `409 checklist_task_fixed A checklist task can't be moved, repeat or have subtasks.`, `409 checklist_task_fixed A checklist task can't be moved, repeat or have subtasks.`, `409 checklist_task_fixed A checklist task can't be moved, repeat or have subtasks.`, `409 checklist_task_fixed A checklist task can't be moved, repeat or have subtasks.`, `409 checklist_task_fixed A checklist task can't be moved, repeat or have subtasks.` | cli |
| 16 | Deleting a generated task closes the gap it leaves, and the task doesn't come back | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ncatch_up(db, D(3))\ns.delete_task(db, task("Skim").id)\ncatch_up(db, D(4))\nitems(D(3))'` | `0 Before/Read open, 1 After/Exercises open` | cli |
| 17 | Deleting a series deletes its occurrences and tasks, ticked ones too, and reports how many. Other tasks stay | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ny = series(t, "Thursday", first=D(6))\ns.create_inbox_task(db, "Other")\ncatch_up(db, D(10))\ns.complete_task(db, task("Read").id, clock=FixedClock(D(10)))\nprint(c.delete_series(db, x.id))\ncount()\ndates(y)'` | 3 lines: `Deleted(occurrences=2, tasks=6)`, `4 tasks, 1 occurrences`, `03-06 \| through 2031-03-10` | cli |
| 18 | A template without items gives occurrences without tasks | `run $'t = c.create_template(db, "Empty")\nx = series(t)\ncatch_up(db, D(3))\ndates(x)\ncount()'` | 2 lines: `03-03 \| through 2031-03-03`, `0 tasks, 1 occurrences` | cli |
| 19 | A missing template or series is refused | `run $'no(c.get_template, db, 9)\nno(c.delete_series, db, 9)'` | 2 lines: `404 not_found That template no longer exists.`, `404 not_found That series no longer exists.` | cli |
| 20 | Nothing is committed: a rollback undoes a catch-up | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ndb.commit()\ncatch_up(db, D(10))\ncount()\ndb.rollback()\ncount()\ndates(x)'` | 3 lines: `6 tasks, 2 occurrences`, `0 tasks, 0 occurrences`, `\| through None` | cli |
