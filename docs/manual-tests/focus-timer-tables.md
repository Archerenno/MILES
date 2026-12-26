# Manual Focus Timer Tables Testing (dev/test-only)

Covers the rules the database itself enforces on `work_run`, `work_pause`, `day_off` and `presession_item` (PR #303, issue #286). Every row uses plain SQL; the timer's own rules are in [`focus-timer-runs.md`](focus-timer-runs.md). The general migration checks stay in `docs/TESTING_AND_EVALUATION.md` ("Manual Migration Testing").

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. All data is invented and lives in `$TEMP/miles-pr303`, never in a real database. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "${TEMP:?}")/miles-pr303"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
EOF

cat >> "$W/env.sh" <<'EOF'
unset VIRTUAL_ENV
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
export MILES_DB_PATH="$W/t/miles.db" MILES_PRIVATE_DIR="$W/private"
# try STATEMENT...: a new database at the newest revision, then each statement in
# turn. Prints "ok" or the reason the database refused it.
try() { rm -rf "$W/t"; .venv/Scripts/python "$W/try.py" "$@" | tr -d '\r'; }
EOF

cat > "$W/try.py" <<'EOF'
import os
import sqlite3
import sys
from miles.config import load_settings
from miles.db.migrate import migrate_to_head

migrate_to_head(load_settings())
db = sqlite3.connect(os.environ["MILES_DB_PATH"], isolation_level=None)
db.execute("PRAGMA foreign_keys = ON")
COLUMNS = {
    "run": ("work_run", "started_at, ended_at, end_kind"),
    "pause": ("work_pause", "run_id, kind, started_at, ended_at"),
    "off": ("day_off", "day"),
    "item": ("presession_item", "text, position"),
}
for statement in sys.argv[1:]:
    # "run VALUES" inserts a row; anything else is SQL.
    word, _, rest = statement.partition(" ")
    if word in COLUMNS:
        table, columns = COLUMNS[word]
        statement = (
            f"INSERT INTO {table} (created_at, updated_at, {columns})"
            f" VALUES ('2031-04-07', '2031-04-07', {rest})"
        )
    try:
        rows = db.execute(statement).fetchall()
        print(rows if rows else "ok")
    except sqlite3.IntegrityError as error:
        print("refused:", error)
EOF

. "$W/env.sh" && echo ready
```

In the commands, `run`, `pause`, `off` and `item` are followed by the values of one new row: `run` start, end, how it ended; `pause` run id, kind, start, end; `off` day; `item` text, position. When finished: `rm -rf "$TEMP/miles-pr303"`.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| A second open run is refused, and finished runs never block a new one | `. "$TEMP/miles-pr303/env.sh"; try "run '09:00','10:00','stopped'" "run '10:00','11:00','fixed'" "run '11:00',NULL,NULL" "run '12:00',NULL,NULL" "UPDATE work_run SET ended_at='12:00', end_kind='stopped' WHERE id=3" "run '13:00',NULL,NULL"` | `ok` three times, then `refused: UNIQUE constraint failed: index 'uq_work_run_open'`, then `ok` twice | cli |
| A second open pause in the same run is refused, and finished pauses never block a new one | `. "$TEMP/miles-pr303/env.sh"; try "run '09:00',NULL,NULL" "pause 1,'needs','09:10','09:15'" "pause 1,'off_task','09:20',NULL" "pause 1,'needs','09:30',NULL"` | `ok` three times, then `refused: UNIQUE constraint failed: work_pause.run_id` | cli |
| A run's end time and how it ended are set together | `. "$TEMP/miles-pr303/env.sh"; try "run '09:00','10:00',NULL" "run '09:00',NULL,'stopped'"` | `refused: CHECK constraint failed: ck_work_run_end_together` twice | cli |
| A run can't end before it starts, but may end at the same moment | `. "$TEMP/miles-pr303/env.sh"; try "run '09:00','08:59','stopped'" "run '09:00','09:00','stopped'"` | `refused: CHECK constraint failed: ck_work_run_end_after_start`, then `ok` | cli |
| Unknown kinds, and a pause that ends before it starts or has no run, are refused | `. "$TEMP/miles-pr303/env.sh"; try "run '09:00','10:00','other'" "run '09:00',NULL,NULL" "pause 1,'other','09:10',NULL" "pause 1,'needs','09:10','09:09'" "pause 99,'needs','09:10',NULL"` | In order: `refused: CHECK constraint failed: ck_work_run_end_kind_valid`; `ok`; `refused: CHECK constraint failed: ck_work_pause_kind_valid`; `refused: CHECK constraint failed: ck_work_pause_end_after_start`; `refused: FOREIGN KEY constraint failed` | cli |
| A day can be marked off only once | `. "$TEMP/miles-pr303/env.sh"; try "off '2031-04-07'" "off '2031-04-07'" "off '2031-04-08'"` | `ok`, then `refused: UNIQUE constraint failed: day_off.day`, then `ok` | cli |
| Checklist text must be trimmed and 1 to 200 characters | `. "$TEMP/miles-pr303/env.sh"; try "item '',1" "item ' Fill the bottle',1" "item 'Fill the bottle'\|\|char(10),1" "item printf('%.201c','x'),1" "item printf('%.200c','x'),1" "item 'Fill the bottle',1"` | `refused: CHECK constraint failed: ck_presession_item_text_length` four times, then `ok` twice | cli |
| A deleted row's id isn't used again | `. "$TEMP/miles-pr303/env.sh"; try "off '2031-04-07'" "DELETE FROM day_off" "off '2031-04-08'" "SELECT id, day FROM day_off"` | `ok` three times, then `[(2, '2031-04-08')]` | cli |
| The four tables can be removed and created again, and there is one newest revision | `. "$TEMP/miles-pr303/env.sh"; rm -rf "$W/t"; for c in heads "upgrade head" "downgrade e21617475b99" current "upgrade head" current; do npm run --silent alembic -- $c; done` | `eefb818b2246 (head)`, then `e21617475b99`, then `eefb818b2246 (head)` | cli |
