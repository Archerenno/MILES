# PR #250: Copy the database before an upgrade changes it

Issue #218 (T30, epic #6). Plan: `plan/issue-218-copy-database-before-upgrade.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. This changes the shared code that runs at every start, and it took 2 review rounds. If it were wrong, MILES could refuse to start, or a copy could be missing or unusable on the day a bad upgrade happens. It only reads the real database, and deletes only files with MILES's exact copy name. Reverting the PR restores the old start behaviour and leaves the database and existing copies as they are.
- Design decisions: med. MILES gains an automatic safety copy, and a failed copy now stops the start (§3.1, §3.2). The way the owner uses MILES day to day is unchanged.
- Considered higher: high, because it protects real data and deletes files. It didn't apply: the PR doesn't change the database itself, the files it deletes are its own surplus copies, and the damage from a bad upgrade would come from that upgrade.
- Criteria resting only on testing-table rows: 7 (the docs say how to go back to a copy)

## 2. What was built

### 2.1 A copy before each upgrade
A new version of MILES sometimes has to change the shape of its database, and does so by itself at start. Until now a wrong change that succeeded couldn't be undone. MILES now checks at start whether a change is pending. If so, it first makes a complete copy beside the database, named `miles.db.before-upgrade-<UTC time>.db`. With nothing pending, or no database yet, it makes no copy.

The copy uses SQLite's own backup feature, which gives a consistent result even if the database is in use. It's written under a temporary name and renamed only when complete, so a half-written file is never mistaken for a copy. The code is `src/miles/db/upgrade_copy.py`, called from `migrate_to_head`, so the window and `miles serve` are both covered.

### 2.2 When the copy fails
A full disk, a folder MILES can't write to or a locked database can stop the copy. MILES then leaves the database alone, says why and what to check, and doesn't start.

### 2.3 Clearing old copies
After an upgrade succeeds, MILES keeps the newest 3 copies and deletes older ones. It recognises its own by the exact name pattern, so a renamed copy or any other file is left alone.

### 2.4 Going back to a copy
`docs/architecture.md` ("Migrations") has the steps. They're done by hand; restoring from the UI belongs to #40.

### 2.5 Differences from the plan
The code matches the plan. The restore steps were planned for this stage but were added earlier, in `4ab447d`, because round 1 of the review declined the PR without them.

## 3. Design decisions

### 3.1 MILES makes its own safety copy at start
It touches the start of MILES, which everything relies on. Before, upgrades ran with nothing to go back to. Now there is a copy from just before each one, with nothing for the owner to do. Chosen by the owner in the issue, as enough protection until encrypted backups (#40).

### 3.2 No copy, no upgrade, no start
MILES refuses to start rather than upgrade unprotected. The owner sees the reason and must fix it first. Chosen by the issue.

### 3.3 Decisions made for you
1. ASSUMED: 3 copies are kept, counting the newest.
2. ASSUMED: only MILES's own start copies; `npm run alembic -- upgrade` doesn't make a copy.
3. ASSUMED: an empty (0-byte) database file counts as no database.
4. ASSUMED: an earlier copy that is byte-for-byte the same as a new one is deleted at once, so retries don't use up the 3 places.
5. ASSUMED: an old copy that can't be deleted is left, and the start continues.

## 4. Technical notes
- **The copies aren't a backup.** They're unencrypted and on the same disk, so losing the disk loses them too. They can't be committed, because `.gitignore` covers their names.
- **A wrong upgrade must be noticed within 3 more upgrades**, or the last copy from before it is gone.
- **Going back loses what was saved after the copy.** It stays only in the database that was moved aside.
- **Disk space:** up to 3 full copies, plus one while upgrading.
- **A killed start can leave a `.partial.db` file.** It's harmless and gitignored, but nothing cleans it up.
- **A locked database delays the failure** by about 13 seconds, instead of hanging the start.
- **No new dependency, setting or database revision.**

## 5. Check before merging
- Whether 3 copies is the right number (§3.3, item 1). It's one constant, so it can change later.
- #99, #227 and #229 were waiting for this PR.

## 6. Docs updated
- `docs/architecture.md`: the restore steps, how the copies behave, and where the code is.
- `README.md`: the "no backup" warnings now describe the copy.
- `docs/TODO.md`: removed the three settled backup items; added the number of copies for the owner to confirm.
- `docs/TESTING_AND_EVALUATION.md`: new section 37.

## 7. Manual testing for this branch

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. Run this block once; it must print `ready`. It makes a new temporary folder with made-up databases, so no row can touch a real one. To repeat a row, run the block again first. Each start uses a free port.

```bash
W="$(cygpath -m "$(mktemp -d "$TEMP/miles-pr250-XXXXXX")")"

cat > "$TEMP/miles-pr250.env" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV
export MILES_PRIVATE_DIR="$W/private"
EOF

cat >> "$TEMP/miles-pr250.env" <<'EOF'
use() { D="$W/$1"; mkdir -p "$D"; export MILES_DB_PATH="$D/miles.db"; }
old() { use "$1"; npm run --silent alembic -- upgrade a9771580536e; note alpha; note beta; }
note() { uv run python "$W/tool.py" note "$1"; }
show() { uv run python "$W/tool.py" show; }
start() { uv run python "$W/tool.py" start; }
locked_start() { uv run python "$W/tool.py" locked; }
EOF

cat > "$W/tool.py" <<'EOF'
# note TEXT: adds a made-up row.  show: describes the database and every copy beside it.
# start: runs the real "miles serve" until it answers or gives up, then stops it.
# locked: the same, while another connection holds the database's write lock.
import os, socket, sqlite3, subprocess, sys, time, urllib.request
from contextlib import closing
from pathlib import Path

db = Path(os.environ["MILES_DB_PATH"])

def describe(path):
    with closing(sqlite3.connect(path)) as c:
        ok = c.execute("PRAGMA integrity_check").fetchone()[0]
        revision = c.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        has = c.execute("SELECT 1 FROM sqlite_master WHERE name = 'note'").fetchone()
        rows = [r[0] for r in c.execute("SELECT body FROM note ORDER BY rowid")] if has else []
        return f"{ok} {revision} {','.join(rows) or '-'}"

def start():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = subprocess.Popen([sys.executable, "-c", "from miles.cli import main; raise SystemExit(main(['serve']))"],
                              env={**os.environ, "MILES_PORT": str(port)}, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True)
    for _ in range(120):
        if server.poll() is not None:
            print(server.stdout.read().strip())
            print("exit", server.returncode)
            return
        try:
            print("started", urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health").read().decode())
            break
        except OSError:
            time.sleep(0.5)
    else:
        print("no answer after 60 seconds")
    server.terminate()
    server.wait()

match sys.argv[1]:
    case "note":
        with closing(sqlite3.connect(db)) as c, c:
            c.execute("CREATE TABLE IF NOT EXISTS note (body TEXT)")
            c.execute("INSERT INTO note VALUES (?)", (sys.argv[2],))
    case "show":
        print("database:", describe(db))
        copies = sorted(db.parent.glob("miles.db.before-upgrade-2*Z.db"))
        for copy in copies:
            print("copy:", describe(copy))
        print("copies:", len(copies))
    case "start":
        start()
    case "locked":
        with closing(sqlite3.connect(db, isolation_level=None)) as c:
            c.execute("BEGIN IMMEDIATE")
            start()
EOF
echo ready
```

- **Every row loads `miles-pr250.env`.** `old NAME` makes a database one revision behind, holding the made-up rows `alpha` and `beta`. `start` runs the real `miles serve` until it answers or gives up, then stops it.
- **`show`** prints, for the database and each copy: SQLite's integrity check, the revision and the made-up rows.
- `e21617475b99` is the newest revision and `a9771580536e` the one before it. Update both when a revision is added.
- **When finished,** delete the `miles-pr250*` items in the temporary folder.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A start with an upgrade pending copies the database first, with the same rows | `. "$TEMP/miles-pr250.env"; old pending; show; start; show; ls "$D"` | `database: ok a9771580536e alpha,beta` and `copies: 0`. Then `started` with `"db_revision":"e21617475b99"`. Then `database: ok e21617475b99 alpha,beta`, `copy: ok a9771580536e alpha,beta` and `copies: 1`. `ls` lists `miles.db` and one `miles.db.before-upgrade-<UTC time>.db` beside it, and no `.partial.db` | cli | ✅ auto: pending start made 1 copy at a9771580536e with alpha,beta; database at e21617475b99; no .partial.db |
| 2 | A start with nothing pending makes no copy | After row 1: `. "$TEMP/miles-pr250.env"; use pending; start; show` | `started` with `"db_revision":"e21617475b99"`, then the same `database:` and `copy:` lines as at the end of row 1, and still `copies: 1` | cli | ✅ auto: nothing pending: started, still copies: 1, same lines |
| 3 | A first start makes no copy, with no file or with an empty one | `. "$TEMP/miles-pr250.env"; use first; start; show; use empty; touch "$MILES_DB_PATH"; start; show` | Twice: `started` with `"db_revision":"e21617475b99"`, `database: ok e21617475b99 -`, `copies: 0` | cli | ✅ auto: no file and empty file both started at e21617475b99, copies: 0 |
| 4 | The last 3 copies are kept, and files MILES didn't make are never deleted | `. "$TEMP/miles-pr250.env"; old prune; echo mine > "$D/miles.db.before-upgrade-mine.db"; echo mine > "$D/old-miles.db.before-upgrade-20000101T000000000000Z.db"; for n in 1 2 3 4 5; do start; npm run --silent alembic -- downgrade -1; note n$n; done; start; show; cat "$D"/*-mine.db "$D"/old-*.db` | `started` six times. Then `database: ok e21617475b99 alpha,beta,n1,n2,n3,n4,n5`, three `copy: ok a9771580536e` lines ending in `n3`, `n4` and `n5` in that order, and `copies: 3`. Then `mine` twice | cli | ✅ auto: 6 starts, 3 copies ending n3, n4, n5; both foreign files still read mine |
| 5 | If the copy fails, the upgrade doesn't run and MILES says why. Once fixed, the next start works | `. "$TEMP/miles-pr250.env"; old denied; MSYS_NO_PATHCONV=1 icacls "$D" /deny "*S-1-1-0:(WD)"; start; show; MSYS_NO_PATHCONV=1 icacls "$D" /remove:d "*S-1-1-0"; start; show` (stops new files being made in that temporary folder, then allows them again) | `MILES could not start: Could not copy the MILES database at <path> before upgrading it, so it was not upgraded: unable to open database file. Check that its folder is writable and has free space, and that no other program is using the database.` and `exit 1`. Then `database: ok a9771580536e alpha,beta` and `copies: 0`. After access is restored: `started` with `"db_revision":"e21617475b99"` and `copies: 1`. `icacls` prints its own lines too | cli | ✅ auto: denied folder gave the stated message, exit 1, database untouched; after restore started with copies: 1 |
| 6 | Starts that keep failing to upgrade don't pile up copies | `. "$TEMP/miles-pr250.env"; old locked; locked_start; locked_start; show; start; show` (the first two starts run while another connection holds the write lock) | Twice: `MILES could not start: Could not set up the MILES database` with `database is locked`, then `exit 1`. Then `database: ok a9771580536e alpha,beta` and `copies: 1`. Then `started` with `"db_revision":"e21617475b99"`, `database: ok e21617475b99 alpha,beta` and `copies: 1` | cli | ✅ auto: both locked starts: database is locked, exit 1, copies: 1; next start upgraded, copies: 1 |
| 7 | The documented steps for going back to a copy work | Follows steps 1 to 3 of "Going back to a copy" in `docs/architecture.md`, then starts MILES without step 4: `. "$TEMP/miles-pr250.env"; old restore; start; note later; mkdir "$W/aside"; for f in "$D"/miles.db "$D"/miles.db-journal "$D"/miles.db-wal "$D"/miles.db-shm; do [ -e "$f" ] && mv "$f" "$W/aside/"; done; cp "$D"/miles.db.before-upgrade-*.db "$MILES_DB_PATH"; show; start; show`. Also read those steps and check that they match | `started` with `"db_revision":"e21617475b99"`. Then the restored `database: ok a9771580536e alpha,beta` (no `later`), its `copy:` line and `copies: 1`. As step 4 warns, the next start upgrades it again: `started` with `"db_revision":"e21617475b99"`, `database: ok e21617475b99 alpha,beta` and `copies: 1` | cli | ✅ auto: restore gave a9771580536e alpha,beta without later; next start upgraded again, copies: 1; doc steps match |
| 8 | The developer's upgrade command makes no copy | `. "$TEMP/miles-pr250.env"; old dev; npm run --silent alembic -- upgrade head; show` | `database: ok e21617475b99 alpha,beta` and `copies: 0` | cli | ✅ auto: upgrade head left database at e21617475b99, copies: 0 |

### Verification run
- Commit: d2673c4 · Date: 2026-12-22 · Result: PASS
- ✅ 8 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?
Yes, once Verify passes. No further changes suggested.
