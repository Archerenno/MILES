# PR #77: The database can create and upgrade itself

Issue #23, task T4 of epic #19. Plan: `plan/issue-23-alembic-migrations.md`. Review: approved in round 2. Round 1 was declined because a migration that failed partway left the database half-changed.

## 1. Criticality
Criticality: med

- Technical risk: med. This is the shared code that every later change to the database will go through, and it took two review rounds. If it were wrong, a later upgrade could damage or lose the owner's records. No such records exist yet: the only migration so far creates no tables, and nothing runs it at startup until #24. Reverting the PR today would put everything right.
- Design decisions: low. The owner sees no difference (§3).
- Considered higher: high for real data, because migrations will one day run on the owner's real database. It didn't apply: this PR stores and changes no real data, and each later migration gets its own rating.
- Criteria resting only on testing-table rows: 3, 15

## 2. What was built

### 2.1 The database creates itself and stays up to date

MILES could open a database, but nothing created its tables or kept track of which version of them a file had. Alembic, the migration tool already in the approved stack, now does both. Each change to the tables is a small numbered script called a revision, and the database stores the id of the last one applied.

One function, `migrate_to_head(settings)` in `src/miles/db/migrate.py`, does everything needed at first run. It creates the missing folder and database file, then applies every revision the file doesn't have yet. Running it again changes nothing. #24 will call it at startup, so the owner never has to do this by hand.

A second function, `current_revision(engine)`, reads the stored id. #24 needs it for the health page.

### 2.2 The first revision is empty on purpose

The only revision (`0ce10d6767db`, "baseline") creates no tables. It marks the database as managed by Alembic, so the first feature with real data (ML-02, #3) has a starting point.

### 2.3 A failed upgrade leaves nothing behind

By default, SQLite and Alembic save each table change as soon as it's made. A failure halfway would leave the database between two versions, and every later start would fail on the leftovers. Review round 1 caught this.

All waiting revisions now run as one unit. If any step fails, the tables, the rows and the stored id stay exactly as they were. Once the revision is corrected, the next run works.

### 2.4 Clear errors for a bad path

If `MILES_DB_PATH` points somewhere unusable, the caller gets one error type, `DatabaseSetupError`. It names the path, says what went wrong and says to check `MILES_DB_PATH`. It covers a folder that can't be created, a path that is a folder, a file that isn't a database, and a database written by a version of MILES this code doesn't know.

### 2.5 Commands for writing later migrations

`npm run alembic -- <command>` reaches Alembic from the repo root, with the same settings as the app. `revision --autogenerate` compares the code's tables with the database and writes the new revision. The template already has the imports MILES needs, and ruff then tidies the file, so it passes the lint check without extra work.

### 2.6 Compared with the plan

- **All-or-nothing runs and hidden values in errors** were added after review round 1 and are recorded in the plan's "Revision" section.
- **The ruff step uses `--fix-only`** instead of `--fix`, which printed a false "line too long" error that the next step then fixed.
- **The README and `docs/TODO.md` changes aren't made yet.** They are drafted in §7 and applied at the merge stage, so that acceptance criterion is still open.

## 3. Design decisions

None. This is plumbing that the owner doesn't experience until #24 uses it.

## 4. Technical notes

### 4.1 Choices the planner or the implementation made

- **Links between tables aren't enforced during migrations** (ASSUMED, flagged for the owner). To change a table, SQLite has to build a new copy and drop the old one. With enforcement on, dropping the old table could delete the records linked to it. The cost is the first risk in §4.2. The app itself still enforces links.
- **New revisions are tidied by ruff automatically** (ASSUMED, flagged for the owner). The issue doesn't mention it. It affects developers only.
- **`alembic.ini` is for the command line only.** The app builds its configuration in code, so startup doesn't depend on that file. A test checks that both use the same migrations folder.
- **Printing a migration as SQL (`--sql`) is refused** with a clear message, because nothing needs it and it would be untested.
- **No new dependencies or settings.**

### 4.2 Risks for later work

Each of these was reproduced while drafting this summary, except the last two.

- **A migration can leave records pointing at nothing.** If one deletes a parent record, its linked records stay behind and the run still succeeds. The owner could later see entries with missing details. Each migration that changes data can check for this itself, but a single check after every run would be safer (§5).
- **`autocommit_block()` must not be used.** Alembic offers it for commands such as `VACUUM`. Here `VACUUM` still fails, and entering the block saves the earlier steps, so the database is left half-changed.
- **Some errors aren't turned into `DatabaseSetupError`.** A plain Python error inside a migration comes through as it is. The database is still rolled back, but #24 must make sure startup stops on these too.
- **Another app's database is accepted.** If `MILES_DB_PATH` points at a different program's SQLite file, MILES adds its `alembic_version` table to it without warning.
- **Error messages hide only bound values.** Personal data written directly into a migration's SQL text would still appear in an error.
- **Upgrades will be automatic, with no backup,** once #24 calls this at startup. A migration that succeeds but is wrong can't be undone by MILES.
- **One line has no test that depends on it.** Removing `isolation_level = None` breaks nothing today. The reviewer accepted this, because SQLAlchemy recommends it together with the line that is tested.

## 5. What the human should check

None of these blocks the merge.

- **Decide before ML-02 (#3):** should every migration run end with one automatic check for broken links, instead of each migration having to remember its own? The safer choice is the automatic check.
- **Confirm or reject** the automatic ruff step for new revisions. Removing it later is a one-section edit to `alembic.ini`.
- **Not checked by anyone:** a migration on real tables or real data, because there are none yet. Tests and rows use made-up tables. ML-02 is the first real use.

## 6. Manual testing for this branch

### 6.1 Before the rows

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. No row needs the app running. All databases are made up and live in `$TEMP/miles-pr77`.

Run this block once. It must end with `ready`. To repeat any row, run the block again first, then every row in order.

```bash
W="$(cygpath -m "$TEMP")/miles-pr77"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV MILES_PRIVATE_DIR
export MILES_DB_PATH="\$W/default/miles.db"
migrate() { uv run python "\$W/migrate.py" "\$@"; }
show() { uv run python "\$W/show.py"; }
EOF

cat > "$W/migrate.py" <<'EOF'
# Does what the app will do at startup. Optional argument: another migrations folder.
import sys
from pathlib import Path
from miles.config import load_settings
from miles.db import migrate

if len(sys.argv) > 1:
    migrate.MIGRATIONS_DIR = Path(sys.argv[1])
try:
    migrate.migrate_to_head(load_settings())
    print("migrated")
except migrate.DatabaseSetupError as error:
    print("DatabaseSetupError:", error)
EOF

cat > "$W/show.py" <<'EOF'
# Prints the whole database as SQL: tables, rows and revision id.
import os, sqlite3
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
print("\n".join(" ".join(line.split()) for line in db.iterdump()))
EOF

cat > "$W/folders.py" <<'EOF'
# Copies the real migrations folder and adds made-up revisions to the copies.
import shutil, sys
from pathlib import Path
from alembic.script import ScriptDirectory
from miles.db.migrate import MIGRATIONS_DIR

W = Path(sys.argv[1])

def add(folder, name, after, *steps):
    if not (W / folder).exists():
        shutil.copytree(W / "start" if folder != "start" else MIGRATIONS_DIR, W / folder)
    head = f"import sqlalchemy as sa\nfrom alembic import op\nrevision = {name!r}\ndown_revision = {after!r}\ndef upgrade():\n"
    (W / folder / "versions" / f"{name}.py").write_text(head + "".join(f"    {s}\n" for s in steps))

add("start", "start", ScriptDirectory(str(MIGRATIONS_DIR)).get_current_head(),
    'op.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY, label VARCHAR)")',
    'op.execute("CREATE TABLE child (id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES parent (id) ON DELETE CASCADE)")',
    'op.execute("INSERT INTO parent VALUES (1, \'one\')")',
    'op.execute("INSERT INTO child VALUES (10, 1)")')
for folder in ("broken", "fixed"):
    add(folder, "step1", "start", 'op.add_column("parent", sa.Column("first", sa.String))')
second = 'op.add_column("parent", sa.Column("second", sa.String))'
add("broken", "step2", "step1", second, 'op.execute("INSERT INTO missing VALUES (1)")')
add("fixed", "step2", "step1", second)
add("rebuild", "rebuild", "start",
    'with op.batch_alter_table("parent", recreate="always") as batch:',
    '    batch.add_column(sa.Column("extra", sa.String))')
add("secret", "secret", "start",
    'op.get_bind().execute(sa.text("INSERT INTO parent VALUES (1, :label)"), {"label": "made-up-secret"})')
EOF

. "$W/env.sh" && uv run python "$W/folders.py" "$W" && echo ready
```

- **Every row starts by loading `env.sh`.** It goes to the worktree and points `MILES_DB_PATH` at the temporary folder, so no row can touch a real database.
- **`migrate`** does what the app will do at startup. **`show`** prints the whole database.
- **`<temp>`** in an expected output stands for the full Windows path of the `miles-pr77` folder.
- **npm** also prints the command it runs, as lines starting with `>`. Ignore those.
- **When finished:** `rm -rf "$TEMP/miles-pr77"`.

### 6.2 Rows

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | First run creates the missing folders and the database, with no tables except Alembic's own | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/first/deeper/miles.db"; ls "$W/first"; migrate; show` | `ls` says `No such file or directory`. Then `migrated`, then SQL with exactly one `CREATE TABLE` line, for `alembic_version`, and one `INSERT` line with the value `0ce10d6767db` | cli | ✅ auto: `ls` found no folder, then `migrated`; one `CREATE TABLE` (`alembic_version`) and one `INSERT` with `0ce10d6767db` |
| 2 | Running it again changes nothing | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/first/deeper/miles.db"; cp "$MILES_DB_PATH" "$W/copy.db"; migrate; cmp "$MILES_DB_PATH" "$W/copy.db" && echo identical` | `migrated`, then `identical` | cli | ✅ auto: `migrated`, then `identical` |
| 3 | The developer commands work from the repo root | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/cli/miles.db"; npm run alembic -- upgrade head; echo "exit $?"; npm run alembic -- current; npm run alembic -- check; echo "exit $?"; ls "$W/cli"` | `upgrade head` prints nothing of its own, then `exit 0`. `current` prints `0ce10d6767db (head)`. `check` prints `No new upgrade operations detected.`, then `exit 0`. `ls` prints `miles.db` | cli | ✅ auto: upgrade silent with `exit 0`; `0ce10d6767db (head)`; `No new upgrade operations detected.` with `exit 0`; `ls` lists only `miles.db` |
| 4 | The command line finds the migrations from another folder | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/first/deeper/miles.db"; R="$PWD"; cd "$W"; uv run --project "$R" alembic -c "$R/alembic.ini" current; cd "$R"` | Prints `0ce10d6767db (head)` | cli | ✅ auto: printed `0ce10d6767db (head)` from the temporary folder |
| 5 | An upgrade that fails partway leaves the database exactly as it was | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/fail/miles.db"; migrate "$W/start"; show > "$W/before.txt"; migrate "$W/broken"; show > "$W/after.txt"; cmp "$W/before.txt" "$W/after.txt" && echo unchanged; cat "$W/after.txt"` | `migrated`, then an error starting `DatabaseSetupError: Could not set up the MILES database at <temp>\fail\miles.db:` that contains `no such table: missing`, then `unchanged`. The SQL shows `alembic_version` with the value `start`, and `parent` with only the columns `id` and `label` (no `first` or `second`) | cli | ✅ auto: `no such table: missing` error naming the database, then `unchanged`; revision `start`, `parent` has only `id` and `label` |
| 6 | After a failed upgrade, a corrected one runs normally | Right after row 5: `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/fail/miles.db"; migrate "$W/fixed"; show` | `migrated`. The SQL shows `alembic_version` with the value `step2`, `parent` with the columns `id`, `label`, `first` and `second`, and the rows `VALUES(1,'one',NULL,NULL)` in `parent` and `VALUES(10,1)` in `child` | cli | ✅ auto: `migrated`; revision `step2`, `parent` has all four columns, both rows as expected |
| 7 | Rebuilding a table keeps the records linked to it | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/rebuild-db/miles.db"; migrate "$W/start"; migrate "$W/rebuild"; show` | `migrated` twice. The SQL shows `parent` with the columns `id`, `label` and `extra`, and `child` still has its row, `VALUES(10,1)` | cli | ✅ auto: `migrated` twice; `parent` has `id`, `label`, `extra`; `child` still has `VALUES(10,1)` |
| 8 | An error doesn't show the values a migration was saving | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/secret-db/miles.db"; migrate "$W/start"; migrate "$W/secret"` | `migrated`, then a `DatabaseSetupError` that contains `UNIQUE constraint failed: parent.id` and `SQL parameters hidden`. The text `made-up-secret` doesn't appear | cli | ✅ auto: `UNIQUE constraint failed: parent.id` and `SQL parameters hidden` shown; the value appears only as `?` |
| 9 | Clear error when the database's folder can't be created | `. "$TEMP/miles-pr77/env.sh"; echo hello > "$W/blocker"; export MILES_DB_PATH="$W/blocker/miles.db"; migrate; cat "$W/blocker"` | `DatabaseSetupError: Could not set up the MILES database at <temp>\blocker\miles.db: can't create its folder:`, then a Windows error, ending with `Check MILES_DB_PATH.`. The last line is `hello` | cli | ✅ auto: `can't create its folder: [WinError 183] ...`, ending `Check MILES_DB_PATH.`; then `hello` |
| 10 | Clear error when the path is a folder | `. "$TEMP/miles-pr77/env.sh"; mkdir -p "$W/folder"; export MILES_DB_PATH="$W/folder"; migrate; ls -A "$W/folder"; echo done` | `DatabaseSetupError: Could not set up the MILES database at <temp>\folder: the path is a directory, not a file. Check MILES_DB_PATH.`, then `done` with nothing listed before it | cli | ✅ auto: exact error shown, then `done` with nothing listed before it |
| 11 | Clear error when the file isn't a database, and the file is left alone | `. "$TEMP/miles-pr77/env.sh"; echo "made-up text, not a database, long enough to be read as one" > "$W/notes.txt"; export MILES_DB_PATH="$W/notes.txt"; migrate; cat "$W/notes.txt"` | A `DatabaseSetupError` that names `<temp>\notes.txt`, contains `file is not a database` and ends with `Check MILES_DB_PATH.`. The last line is the made-up text, unchanged | cli | ✅ auto: `file is not a database` error naming `notes.txt`, ending `Check MILES_DB_PATH.`; text unchanged |
| 12 | Clear error when the database comes from a version this code doesn't know | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/unknown/miles.db"; migrate "$W/start"; migrate; show` | `migrated`, then `DatabaseSetupError: Could not set up the MILES database at <temp>\unknown\miles.db: Can't locate revision identified by 'start'. Check MILES_DB_PATH.`. The SQL still shows `alembic_version` with the value `start`, and both tables with their rows | cli | ✅ auto: `migrated`, then the exact error; revision still `start`, both tables and rows intact |
| 13 | A new revision is created with one command and is already lint-clean | This uses a copy of the project files, so nothing is added to the repo: `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/new/miles.db"; mkdir -p "$W/project/src/miles"; cp alembic.ini "$W/project/"; cp -r src/miles/migrations "$W/project/src/miles/"; uv run alembic -c "$W/project/alembic.ini" upgrade head; uv run alembic -c "$W/project/alembic.ini" revision --autogenerate -m "probe"; ls "$W/project/src/miles/migrations/versions"; uv run ruff check --config pyproject.toml "$W/project"; uv run ruff format --check --config pyproject.toml "$W/project"; git status --short src` | `Generating ...` ending in `_probe.py ...  done`, then the hooks `ruff_fix` and `ruff_format` each run and end with `done`. `ls` lists `0ce10d6767db_baseline.py` and a file ending `_probe.py` (a `__pycache__` folder may also appear). Then `All checks passed!` and `4 files already formatted`. `git status` prints nothing | cli | ✅ auto: `f482e5df7050_probe.py` generated, both hooks `done`; `All checks passed!`, `4 files already formatted`, `git status` empty |
| 14 | Printing a migration as SQL is refused, and no database is created | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/offline/miles.db"; npm run alembic -- upgrade head --sql; echo "exit $?"; ls "$W/offline"` | `FAILED: MILES migrations run online only (no --sql mode).`, then a non-zero exit code. `ls` says `No such file or directory` | cli | ✅ auto: exact `FAILED:` message, `exit 127`, no `offline` folder created |
| 15 | No dependency, pipeline or frontend file changed | `. "$TEMP/miles-pr77/env.sh"; git diff --stat origin/main...HEAD -- pyproject.toml uv.lock .claude frontend; echo done` | Prints only `done` | cli | ✅ auto: printed only `done` |
| 16 | The full check passes on Windows | `. "$TEMP/miles-pr77/env.sh"; npm run check; echo "exit $?"` (about a minute) | `All checks passed!` from ruff, pytest and vitest each report that all tests passed, Vite reports a build, and the last line is `exit 0` | cli | ✅ auto: ruff `All checks passed!`, pytest 411 passed, vitest 9 passed, Vite built, `exit 0` |
| 17 | No row touched a real database location | After the other rows: `. "$TEMP/miles-pr77/env.sh"; ls private; git status --short` | `ls` says `No such file or directory`. `git status` lists nothing, except this summary file if results have been written to it | cli | ✅ auto: no `private` folder, `git status` empty |

### Verification run
- Commit: a9b9c01 · Date: 2026-12-14 · Result: PASS
- ✅ 17 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

### 6.3 How the rows fit the permanent record

All rows are new. None replaces an existing one. Rows 15 and 17 are for this branch only, and row 16 is already in section 1, so those three aren't kept.

## 7. Proposed doc changes

### 7.1 `README.md`

Add these two bullets to "Backend conventions", after "Tests never see real data":

```markdown
- **Migrations.** Alembic is the only thing that creates or changes schema; never call `create_all` outside tests. The environment and revisions live in `src/miles/migrations/`. The app uses `migrate_to_head(settings)` and `current_revision(engine)` from `miles.db.migrate`. For a new table or column, import the model's module in `miles.db.models`, then run `npm run alembic -- revision --autogenerate -m "..."` and read the result before committing it. `npm run alembic -- upgrade head` prints nothing on success; `npm run alembic -- current` confirms it. **These commands act on the current checkout's configured database: in the main checkout, `upgrade` and `downgrade` change the real `private/miles.db` unless `MILES_DB_PATH` is set to another file first.**
- **Writing a migration.** All pending revisions run in one transaction, so a failed run changes nothing. Don't use `autocommit_block()`: it saves the earlier steps, and `VACUUM` still fails inside it. Foreign keys are off during migrations, because SQLite rebuilds a table to change it and enforcement could delete linked rows. A migration that deletes or moves rows must therefore run `PRAGMA foreign_key_check` itself and raise an error if it returns anything. Pass data as bound values, never inside the SQL text, because errors hide only bound values. `--sql` mode isn't supported.
```

### 7.2 `docs/TODO.md`, section "Core platform (ML-01)"

**Remove** the item "T4 (#23) migration template." This PR does both halves: the template imports `miles.db.base`, and the autogenerate tests run in a subprocess.

**Replace** the item "Empty `MILES_DB_PATH=` points at the repo root folder." with:

```markdown
- **Empty `MILES_DB_PATH=` or `MILES_PRIVATE_DIR=` points at the repo root folder.** Each becomes `Path(".")`, which resolves to the repo root directory. For the database, `migrate_to_head` now stops with a clear error ("the path is a directory, not a file"), but the settings still accept the value. For `MILES_PRIVATE_DIR` nothing stops it, so personal files could be read from and written to the repo root, outside the gitignored folder. Reject both in the `Settings` validator, or handle them with T7's startup errors (#26). The import command (#59) must handle `MILES_PRIVATE_DIR` before it writes any staging file. (From PR #35, PR #62 and PR #77.)
```

**Add:**

```markdown
- **T5 (#24): stop startup on every migration error.** `migrate_to_head` turns database and Alembic errors into `DatabaseSetupError`, but a plain Python error in a migration, or SQLAlchemy's `NoSuchTableError`, comes through as it is. Startup must stop on those too. The database is rolled back either way. (From PR #77.)
- **Owner to decide before ML-02 (#3): check links after every migration run.** Foreign keys are off during migrations, so one that deletes a parent row leaves its linked rows pointing at nothing and still succeeds. Today each data migration must run `PRAGMA foreign_key_check` itself. One check in `src/miles/migrations/env.py`, before the run is committed, would be safer. (From PR #77.)
- **Owner to confirm the ruff hooks in `alembic.ini`.** They tidy each new revision automatically. The issue didn't ask for them. (From PR #77.)
- **A wrong `MILES_DB_PATH` can change another app's database.** If it points at another program's SQLite file, MILES adds an `alembic_version` table to it without warning. Consider refusing a database that has tables but no `alembic_version`. (From PR #77.)
- **Read ML-02's (#3) first generated revision closely.** The baseline is empty, so that is the first use of autogenerate and table rebuilds on real models. (From PR #77.)
- **Test gap: `isolation_level = None` in `create_migration_engine`.** No test fails if it's removed, because the explicit `BEGIN` is enough on the current driver. It's kept because SQLAlchemy recommends the two together. (From PR #77.)
- **T12 (#31) migration docs:** say that migrations run automatically on the real database at startup with no backup (once T5 is merged), that a failed run changes nothing but a successful wrong one can't be undone, and that migrations are online only. Cover the two migration bullets in the README's "Backend conventions". (From PR #77.)
```

### 7.3 `docs/TESTING_AND_EVALUATION.md`

Add a section "Manual Migration Testing (dev/test-only)" with the next free number, and its line in "Contents". Open it with:

```markdown
Covers the migration runner, the Alembic environment and command line, and the empty baseline revision (PR #77, issue #23). The automated tests cover most of this too. CI runs on Linux only, so the rows also confirm it on Windows.
```

Then copy the setup from §6.1 and rows 1 to 14 from §6.2, without the "#" and "Verified" columns. Change "Right after row 5" in row 6 to name that row. Once a later PR adds revisions, the revision ids and the tables listed in rows 1, 3, 4 and 13 will change, so add: "The expected ids are those of the baseline; update them when a revision is added."

"Local verification setup" doesn't change, because the app still has no backend to start.

## 8. Ready to merge?

Yes, once the rows in section 6 pass. No further changes are suggested for this PR. The two open questions in §5 can be answered later, but the one about broken links should be settled before ML-02 (#3) adds the first real table.
