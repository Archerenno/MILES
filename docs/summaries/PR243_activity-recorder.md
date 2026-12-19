# PR #243: one safe call for recording what happened

Issue #225, task T3 of epic #68 (activity history). Branch `feat/issue-225-activity-recorder`, plan `plan/issue-225-activity-recorder.md`. One review round, approved.

## 1. Criticality
Criticality: med

- Technical risk: low. This is one new module that nothing in the app calls yet, so no real data is written and reverting the PR puts everything back. Once features call it, the worst likely faults are a history entry that goes missing, a short pause after an action, or a database left locked so that the next save fails. Automated tests cover all three. The log line can't carry private text, and that is tested too.
- Design decisions: low. The owner sees no change (§3).
- Considered higher: med, because later features will share this call and its lock handling is delicate. It didn't apply because the module is new, unused and well tested, no existing code changed, and it needed one review round. High for "storing real data for the first time" didn't apply either: nothing is stored until a later task calls it, and the table came with #223.
- Criteria resting only on testing-table rows: none
- Raised from low to med by /autoship: two assumptions change stored data (a crash between the action and the record loses the entry) or add a visible delay (about 0.35 to 0.8 s when the database is locked). The thorough review covers them.

## 2. What was built

### 2.1 The problem

Later features will note in the activity history that something happened, such as a section being opened. That note must never break or noticeably slow the action itself. The existing write, `add_entry`, can't promise this: it raises an error on a bad value, shares the feature's own database session, and leaves the saving to the feature.

### 2.2 How it behaves

A feature finishes and saves its own work, then makes one call: `record` in `src/miles/activity/recorder.py`. The call checks the values with the same rules as `add_entry`, saves one entry separately from the feature's work, and returns the entry's id. If anything goes wrong, it returns `None` and the feature carries on. That covers an unknown kind, a bad value, a damaged or missing table, a database that can't be opened, and a locked database. Only a request to stop the program (Ctrl+C or an exit) still passes through.

### 2.3 Why it can't hang on a locked database

SQLite lets one connection write at a time, and MILES normally waits up to 5 seconds for its turn. That is too long for a side note, so `record` gives SQLite 250 ms in total. The insert and the commit can each have to wait, so the commit gets only what the insert left over. Afterwards the connection gets its normal wait back, because other features will reuse it.

### 2.4 Why it cleans up after itself

When a save fails because another connection is reading, SQLAlchemy considers the transaction finished and rolls nothing back. The connection would return to the shared pool still holding the write lock, and the owner's next save would stall for 5 seconds and fail. `record` therefore rolls back on the underlying connection itself. If that clean-up fails, the connection is thrown away instead of reused, and an entry that was already saved is still reported as saved.

### 2.5 What a failure leaves behind

One warning line, such as `An activity entry was not stored: InvalidEntry`. It names only the type of error, because database errors can contain the owner's note.

### 2.6 Compared with the plan

It was built as planned. Two small details:

- The upper-limit timing tests accept one quick attempt out of three, because a busy machine can only make a call look slower.
- `src/miles/activity/__init__.py` didn't need a change, which the plan allowed for.

`docs/architecture.md`, `README.md` and `docs/TODO.md` were updated in the PR, as the plan required.

## 3. Design decisions

None that change how MILES works for the owner, because nothing calls `record` yet. The planner's assumptions below take effect when later tasks start using it:

- **3.1 The action comes first (stored data).** The entry is saved after the action. A crash between the two loses the entry and keeps the action. The issue set this, along with the 250 ms wait, the single log line, storing the gear exactly as passed, and whole-second durations.
- **3.2 Real delays are longer than 250 ms (user-visible).** The plan measured about 0.35 s behind another unfinished write, and up to about 0.8 s behind an exclusive lock, which MILES holds only for the instant of a commit. `ASSUMED:` by the planner; a stricter limit needs custom lock-polling code.
- **3.3 One wait isn't limited (user-visible).** If all 15 pooled connections are in use, the call can wait up to SQLAlchemy's 30 s for a free one. `ASSUMED:` acceptable for a single user, because the issue rules out changing the engine.
- **3.4 No lapse without a time (stored data).** `record` takes no day, so a lapse whose time isn't known still goes through `add_entry`. `ASSUMED:` by the planner from the scope.
- **3.5 What the log shows (privacy).** The failure line is a warning that names only the exception's class. `ASSUMED:` by the planner from the scope.

## 4. Technical notes

- **4.1 Lost entries are quiet.** A feature that uses a kind missing from `KINDS`, or calls `record` before its own commit, loses the entry with only a log line to show for it. The owner would see a gap in the history. The docs therefore ask for a test that each new kind is stored.
- **4.2 The same lock problem exists elsewhere.** Ordinary sessions in the rest of MILES don't have the clean-up in §2.4. This PR doesn't cause or worsen that. `docs/TODO.md` records it, and a general fix belongs in the engine.
- **4.3 Log handlers (reviewer's note, non-blocking).** A custom log handler that itself raises would let its exception out of `record`. MILES sets up no such handler.
- **4.4 Ctrl+C (reviewer's note, non-blocking).** A Ctrl+C landing exactly inside the clean-up could skip restoring the connection's wait. MILES is being stopped at that point anyway.
- **4.5 Import path.** Callers import from `miles.activity.recorder`; the package doesn't re-export it.
- No dependency, setting, migration or engine change.

## 5. Before merging

- **5.1 Likely merge conflict.** PR #242 (reading the activity history, #226) edits the same parts of `docs/architecture.md` and `README.md`. Whichever merges second must keep both sides.
- **5.2 Nothing else needs checking first.** The assumptions in §3 can be changed later without touching stored data.

## 6. Proposed doc changes

- **`docs/TESTING_AND_EVALUATION.md`:** add section 7 below as a new section, "Manual Activity Recorder Testing (dev/test-only)", with a Contents entry. Number it after the last section at merge time, because PR #242 may add one too. It replaces no existing rows: section 32 covers `add_entry`, which didn't change. "Local verification setup" needs no change.
- **Other permanent docs:** none beyond the edits already in the PR.

## 7. Manual testing for this branch

Nothing in the app calls `record` yet, so a small script does. Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. The app doesn't need to be running. All data is invented. The script always uses a new database inside its own folder, `$TEMP/miles-pr243`, so it can't reach a real one. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "$TEMP")/miles-pr243"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV
export MILES_DB_PATH="\$W/app/miles.db" MILES_PRIVATE_DIR="\$W/private" MILES_PORT=8843
probe() { .venv/Scripts/python -u "\$W/probe.py" "\$@" 2>&1; }
EOF

cat > "$W/probe.py" <<'EOF'
# Calls record() on a new throwaway database next to this script.
# Usage: python probe.py store|refuse|damaged|locked|reader|normal|early
import shutil
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import text
from sqlmodel import Session, select

from miles.activity.entries import add_entry
from miles.activity.recorder import record
from miles.config import Settings
from miles.db import create_db_engine
from miles.db.activity import ActivityEntry
from miles.db.migrate import migrate_to_head

PRIVATE = "Invented private words"
folder = Path(__file__).resolve().parent / "db" / sys.argv[1]
shutil.rmtree(folder, ignore_errors=True)
folder.mkdir(parents=True)
settings = Settings(db_path=folder / "miles.db", private_dir=folder / "private")
migrate_to_head(settings)
engine = create_db_engine(settings)


def rows():
    with Session(engine) as session:
        return list(session.exec(select(ActivityEntry)))


@contextmanager
def held(*statements, release_after=None):
    """Another connection that holds a lock."""
    other = sqlite3.connect(
        settings.db_path, isolation_level=None, check_same_thread=False
    )
    timer = None
    try:
        for statement in statements:
            other.execute(statement).fetchall()
        if release_after:
            timer = threading.Timer(release_after, other.rollback)
            timer.start()
        yield
    finally:
        if timer:
            timer.join()
        other.close()


def store():
    full = record(
        engine, "section_opened", item=("section", "home"), gear="Invented gear",
        reason="no_time", note="Invented note", duration_seconds=90, subsystem_uid="s1",
    )
    small = record(engine, "section_opened")
    print("ids:", full, small)
    for r in rows():
        print(r.id, r.kind, r.item_type, r.item_id, r.gear, r.reason, r.note,
              r.duration_seconds, r.subsystem_uid)


def refuse():
    print("unknown kind:", record(engine, PRIVATE, note=PRIVATE))
    print("blank gear:", record(engine, "section_opened", gear="", note=PRIVATE))
    print("half a second:", record(engine, "section_opened", duration_seconds=0.5))
    print("entries:", len(rows()))


def damaged():
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE activity_entry"))
    print("no table:", record(engine, "section_opened", note=PRIVATE))
    lost = Settings(db_path=folder / "gone" / "miles.db", private_dir=folder)
    print("no folder:", record(create_db_engine(lost), "section_opened", note=PRIVATE))


def locked():
    for lock in ("BEGIN IMMEDIATE", "BEGIN EXCLUSIVE"):
        results, times = [], []
        with held(lock):
            for _ in range(3):
                start = time.monotonic()
                results.append(record(engine, "section_opened"))
                times.append(time.monotonic() - start)
        # A busy machine only adds time, so the quickest of three counts.
        print(lock, results, "quickest under 3 s:", min(times) < 3)
        print("  measured:", " ".join(f"{t:.2f}" for t in times))
    print("entries:", len(rows()))


def reader():
    with held("BEGIN", "SELECT * FROM activity_entry"):
        print("while someone reads:", record(engine, "section_opened"))
        other = sqlite3.connect(settings.db_path, timeout=0, isolation_level=None)
        try:
            other.execute("BEGIN IMMEDIATE")
            print("another writer can start: True")
        except sqlite3.OperationalError as error:
            print("another writer can start: False,", error)
        finally:
            other.close()
    print("entries:", len(rows()))


def normal():
    with held("BEGIN IMMEDIATE"):
        print("during the lock:", record(engine, "section_opened"))
    with held("BEGIN IMMEDIATE", release_after=1), Session(engine) as session:
        add_entry(session, "section_opened", gear="Ordinary save")
        session.commit()
    print("saved after a 1 s lock:", [r.gear for r in rows()])


def early():
    with Session(engine) as session:
        add_entry(session, "section_opened", gear="The action")
        session.flush()
        print("before the action is saved:", record(engine, "section_opened"))
        session.commit()
    print("after the action is saved:", record(engine, "section_opened") is not None)
    print("entries:", [r.gear for r in rows()])


modes = (store, refuse, damaged, locked, reader, normal, early)
{f.__name__: f for f in modes}[sys.argv[1]]()
engine.dispose()
EOF

. "$W/env.sh" && echo ready
```

- Each row makes its own new database, so the rows can run in any order and be repeated.
- `NOT STORED` below stands for a whole line that starts `An activity entry was not stored: `, followed by the name given.
- When finished: `rm -rf "$TEMP/miles-pr243"`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A full entry and a minimal one are saved, and their ids come back | `. "$TEMP/miles-pr243/env.sh"; probe store` | Exactly three lines: `ids: 1 2`, `1 section_opened section home Invented gear no_time Invented note 90 s1`, `2 section_opened None None None None None None None` | cli | ✅ auto: output matched exactly (3 lines) |
| 2 | Bad values store nothing, raise nothing, and log no private text | `. "$TEMP/miles-pr243/env.sh"; probe refuse` | Exactly seven lines: NOT STORED `InvalidEntry`, `unknown kind: None`, NOT STORED `InvalidEntry`, `blank gear: None`, NOT STORED `InvalidEntry`, `half a second: None`, `entries: 0`. No `Traceback` and no `Invented private words` | cli | ✅ auto: 7 lines matched, no Traceback or private text |
| 3 | A missing table or database folder stores nothing, raises nothing, and logs no private text | `. "$TEMP/miles-pr243/env.sh"; probe damaged` | Exactly four lines: NOT STORED `OperationalError`, `no table: None`, NOT STORED `OperationalError`, `no folder: None`. No `Traceback`, no SQL and no `Invented private words` | cli | ✅ auto: 4 lines matched, no Traceback/SQL/private text |
| 4 | A locked database delays the call only briefly, not for the normal 5 seconds | `. "$TEMP/miles-pr243/env.sh"; probe locked` | Six NOT STORED `OperationalError` lines, three before each result. The results are `BEGIN IMMEDIATE [None, None, None] quickest under 3 s: True` and `BEGIN EXCLUSIVE [None, None, None] quickest under 3 s: True`, each followed by a `measured:` line. The last line is `entries: 0`. On a quiet machine the times are roughly 0.3 to 0.9; higher ones are fine while the results say `True` | cli | ✅ auto: all 6 warnings, both True, times 0.34-0.68 s, entries: 0 |
| 5 | A save that fails because someone is reading doesn't leave the database locked | `. "$TEMP/miles-pr243/env.sh"; probe reader` | Exactly four lines: NOT STORED `OperationalError`, `while someone reads: None`, `another writer can start: True`, `entries: 0` | cli | ✅ auto: 4 lines matched, writer can start True |
| 6 | After a failed call, an ordinary save still waits the normal time for a lock | `. "$TEMP/miles-pr243/env.sh"; probe normal` | Exactly three lines: NOT STORED `OperationalError`, `during the lock: None`, `saved after a 1 s lock: ['Ordinary save']` | cli | ✅ auto: 3 lines matched |
| 7 | Called too early, the entry is lost and the action is still saved; called afterwards, it is stored | `. "$TEMP/miles-pr243/env.sh"; probe early` | Exactly four lines: NOT STORED `OperationalError`, `before the action is saved: None`, `after the action is saved: True`, `entries: ['The action', None]` | cli | ✅ auto: 4 lines matched |
| 8 | The automated cases pass, including the shared wait, the failed clean-up, Ctrl+C and the import rules | `. "$TEMP/miles-pr243/env.sh"; uv run pytest -q tests/test_activity_recorder.py tests/test_activity_imports.py` | The last line says `passed` and doesn't mention `failed` or `error`. A warning is fine | cli | ✅ auto: 57 passed, 1 warning |

### Verification run
- Commit: 096a051 · Date: 2026-12-19 · Result: PASS
- ✅ 8 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

**Ready to merge?** Yes, once the rows in section 7 have been run. If PR #242 merges first, merge `main` into this branch and keep both sides of the doc edits (§5.1).

**Suggested further changes?** None for this PR. The wider lock problem (§4.2) is worth its own issue.
