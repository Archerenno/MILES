# Manual Pre-Session Checklist Routes Testing (dev/test-only)

Covers the five `/api/presession-items` routes (PR #319, issue #292). The checklist card on the Hours page uses them (PR #340, issue #298); its rows are in [`checklist-editor.md`](checklist-editor.md). What the database itself refuses is in [`focus-timer-tables.md`](focus-timer-tables.md).

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. Each live row starts the real app on a free port with its own new temporary database, and stops it again. All items are invented and live in new folders under `$TEMP/miles-pr319`, never in a real database. Nothing is deleted. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "${TEMP:?}")/miles-pr319"
mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
EOF

cat >> "$W/env.sh" <<'EOF'
unset VIRTUAL_ENV
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
# start: the app on a new temporary database, in a new folder.
# again: the app on the same database.
start() {
  T="$(mktemp -d "$W/run.XXXXXX")" || { echo "STOP: no temporary folder"; exit 1; }
  export MILES_DB_PATH="$T/miles.db" MILES_PRIVATE_DIR="$T/private"
  again
}
again() {
  export MILES_PORT="$(.venv/Scripts/python -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])" | tr -d '\r')"
  BASE_URL="http://127.0.0.1:${MILES_PORT:?}"
  .venv/Scripts/miles serve >> "$T/app.log" 2>&1 & P=$!
  for i in $(seq 60); do curl -s -o /dev/null "$BASE_URL/api/health" && return; sleep 0.5; done
  echo "did not start"
}
stop() { kill $P; wait $P 2>/dev/null; true; }
# Each prints the reply and its status. add and change take the text as JSON escapes.
call() { curl -s -w " %{http_code}\n" -X "$1" -H "Content-Type: application/json" ${3:+-d "$3"} "$BASE_URL/api/presession-items$2"; }
list() { call GET ""; }
add() { call POST "" "{\"text\":\"$1\"}"; }
change() { call PATCH "/$1" "{\"text\":\"$2\"}"; }
remove() { call DELETE "/$1"; }
order() { call POST /order "{\"ids\":[$1]}"; }
EOF
echo ready
```

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A new database has no items; added ones are listed in order, the newest last, and survive a restart | `. "$TEMP/miles-pr319/env.sh"; start; list; add Water; add Phone; stop; again; list; stop` | `{"items":[]} 200`, `{"id":1,"text":"Water"} 200`, `{"id":2,"text":"Phone"} 200`, `{"items":[{"id":1,"text":"Water"},{"id":2,"text":"Phone"}]} 200` | cli |
| 2 | Changing an item trims the new text and keeps its place | `. "$TEMP/miles-pr319/env.sh"; start; add Water; add Phone; change 1 "  Tea \u00a0"; list; stop` | The last two lines are `{"id":1,"text":"Tea"} 200` and `{"items":[{"id":1,"text":"Tea"},{"id":2,"text":"Phone"}]} 200` | cli |
| 3 | A reorder sets the order, and an item added later still goes last | `. "$TEMP/miles-pr319/env.sh"; start; add A; add B; add C; order 3,1,2; add D; list; stop` | After the three adds: `{"items":[{"id":3,"text":"C"},{"id":1,"text":"A"},{"id":2,"text":"B"}]} 200`, `{"id":4,"text":"D"} 200`, then the list in the order `C`, `A`, `B`, `D` with `200` | cli |
| 4 | A reorder with a missing, repeated or unknown id is refused and changes nothing | `. "$TEMP/miles-pr319/env.sh"; start; add A; add B; for o in 2 2,2 2,1,1 2,1,99; do order $o; done; list; stop` | After the two adds, four times `{"detail":"The list has changed. Load it again.","code":"presession_items_changed"} 409`, then `{"items":[{"id":1,"text":"A"},{"id":2,"text":"B"}]} 200` | cli |
| 5 | Delete answers with JSON, and an id that is gone is a 404 | `. "$TEMP/miles-pr319/env.sh"; start; add A; remove 1; remove 1; change 1 B; list; stop` | `{"id":1,"text":"A"} 200`, `{"deleted":true} 200`, twice `{"detail":"No item has this id.","code":"not_found"} 404`, `{"items":[]} 200` | cli |
| 6 | Text of 200 characters is accepted; blank, longer and broken text is refused without repeating it | `. "$TEMP/miles-pr319/env.sh"; start; L=$(printf 'Q%.0s' $(seq 200)); add $L \| grep -o "200$"; add "\u00a0 "; add Q$L; add "QQQ\u0000Q"; list \| grep -o '"id"' \| wc -l; stop` | `200`, then three `422` answers with the types `item_empty`, `item_too_long` and `broken_character`, none containing `QQ`; then `1` | cli |
| 7 | Item text isn't in the app's log | `. "$TEMP/miles-pr319/env.sh"; start; add ZQmarker; change 1 ZQother; add "ZQ\u0000"; stop; grep -c "presession-items" "$T/app.log"; grep -c ZQ "$T/app.log"` | A `200`, a `200` and a `422` answer, then `3`, then `0` | cli |
| 8 | A storage failure on add and on change is a fixed 500, and the text is in neither the answer nor the log | `. "$TEMP/miles-pr319/env.sh"; start; add Water; .venv/Scripts/python -c "import os, sqlite3; c = sqlite3.connect(os.environ['MILES_DB_PATH']); [c.execute(f\"CREATE TRIGGER f{e} BEFORE {e} ON presession_item BEGIN SELECT RAISE(ABORT, 'forced'); END\") for e in ('INSERT', 'DELETE')]; c.execute(\"CREATE TRIGGER fu BEFORE UPDATE OF text ON presession_item BEGIN SELECT RAISE(ABORT, 'forced'); END\"); c.commit()"; add ZQmarker; change 1 ZQmarker; list; stop; grep -o "[a-z_]* failed: .*" "$T/app.log"; grep -c ZQ "$T/app.log"` | `{"id":1,"text":"Water"} 200`, twice `{"detail":"Something went wrong. Try again.","code":"internal_error"} 500`, `{"items":[{"id":1,"text":"Water"}]} 200`, `post_item failed: IntegrityError`, `patch_item failed: IntegrityError`, `0` | cli |
| 9 | Changes that meet each other wait or are refused, a failed commit leaves no lock, and every write uses the commit guard | `uv run pytest -q tests/test_api_presession.py -k "at_once or meets or failed_commit or commit_guard"` | The last line contains `passed` and no `failed` or `error` | cli |
| 10 | The architecture page lists the five routes | `grep -oE "(GET\|POST\|PATCH\|DELETE) /api/presession-items(/order\|/\{id\})?" docs/architecture.md` | `GET /api/presession-items`, `POST /api/presession-items`, `PATCH /api/presession-items/{id}`, `DELETE /api/presession-items/{id}` and `POST /api/presession-items/order` | cli |
