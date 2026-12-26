# Manual Days Off Routes Testing (dev/test-only)

Covers `GET /api/days-off`, `POST /api/days-off` and `POST /api/days-off/remove` (PR #306, issue #291). The Hours section's days off card uses them (PR #333, issue #297). What the database itself refuses is in [`focus-timer-tables.md`](focus-timer-tables.md).

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. Each live row starts the real app on a free port with its own new temporary database, and stops it again. All days are invented and live in new folders under `$TEMP/miles-pr306`, never in a real database. Nothing is deleted. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "${TEMP:?}")/miles-pr306"
mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
EOF

cat >> "$W/env.sh" <<'EOF'
unset VIRTUAL_ENV
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
# start: the app on a new temporary database, in a new folder.
start() {
  T="$(mktemp -d "$W/run.XXXXXX")" || { echo "STOP: no temporary folder"; exit 1; }
  export MILES_DB_PATH="$T/miles.db" MILES_PRIVATE_DIR="$T/private"
  export MILES_PORT="$(.venv/Scripts/python -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])" | tr -d '\r')"
  BASE_URL="http://127.0.0.1:${MILES_PORT:?}"
  .venv/Scripts/miles serve > "$T/app.log" 2>&1 & P=$!
  for i in $(seq 60); do curl -s -o /dev/null "$BASE_URL/api/health" && return; sleep 0.5; done
  echo "did not start"
}
stop() { kill $P; wait $P 2>/dev/null; true; }
# get, mark and remove take START END, and print the reply and its status.
get() { curl -s -w " %{http_code}\n" "$BASE_URL/api/days-off?start=$1&end=$2"; }
send() { curl -s -w " %{http_code}\n" -H "Content-Type: application/json" -d "{\"start\":\"$2\",\"end\":\"$3\"}" "$BASE_URL/api/days-off$1"; }
mark() { send "" "$@"; }
remove() { send /remove "$@"; }
EOF
echo ready
```

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A range is marked in one step, and `GET` gives only the marked days of its range, in order | `. "$TEMP/miles-pr306/env.sh"; start; mark 2041-03-20 2041-03-20; mark 2041-03-17 2041-03-18; get 2041-03-18 2041-03-31; stop` | `{"days":["2041-03-20"]} 200`, `{"days":["2041-03-17","2041-03-18","2041-03-20"]} 200`, `{"days":["2041-03-18","2041-03-20"]} 200` | cli |
| 2 | Marking again, or over a partly marked range, is safe | `. "$TEMP/miles-pr306/env.sh"; start; mark 2041-03-18 2041-03-18; mark 2041-03-17 2041-03-19; mark 2041-03-17 2041-03-19; stop` | `{"days":["2041-03-18"]} 200`, then `{"days":["2041-03-17","2041-03-18","2041-03-19"]} 200` twice | cli |
| 3 | Removing the middle of a range keeps both sides, and removing again is safe | `. "$TEMP/miles-pr306/env.sh"; start; mark 2041-03-17 2041-03-21; remove 2041-03-18 2041-03-20; remove 2041-03-18 2041-03-20; stop` | All five days from `2041-03-17` to `2041-03-21` with `200`, then `{"days":["2041-03-17","2041-03-21"]} 200` twice | cli |
| 4 | Past days can be marked, but the `POST` answers list only today onwards | `. "$TEMP/miles-pr306/env.sh"; start; mark 2020-03-17 2020-03-17; get 2020-03-17 2020-03-17; D=$(date +%F); [ "$(mark $D $D)" = "{\"days\":[\"$D\"]} 200" ] && echo "today only"; stop` | `{"days":[]} 200`, `{"days":["2020-03-17"]} 200`, `today only` | cli |
| 5 | A range holds at most 62 days, on all three routes | `. "$TEMP/miles-pr306/env.sh"; start; mark 2041-05-01 2041-07-01 \| grep -o 2041- \| wc -l; for r in mark remove get; do $r 2041-05-01 2041-07-02; done; stop` | `62`, then three lines, each with `"msg":"A range can hold at most 62 days."`, `"type":"range_too_long"` and `422` | cli |
| 6 | An end before the start, and days outside 1900 to 3000, are refused without repeating them | `. "$TEMP/miles-pr306/env.sh"; start; mark 2041-03-18 2041-03-17; mark 1899-12-31 1899-12-31; mark 3000-01-02 3000-01-02; stop` | Three `422` answers with the types `end_before_start`, `date_too_early` and `date_too_late`, in that order. None contains a day that was sent | cli |
| 7 | A day that isn't strict `YYYY-MM-DD` is refused without repeating it | `. "$TEMP/miles-pr306/env.sh"; start; for d in 2041-3-17 20410317 2041-02-30 ZQ-marker; do mark $d 2041-03-18; get $d 2041-03-18; done; stop` | Eight `422` answers, each with the type `day_format`. None contains the value that was sent | cli |
| 8 | Many requests marking the same days at once all succeed | `. "$TEMP/miles-pr306/env.sh"; start; R=; for i in $(seq 10); do mark 2041-03-17 2041-03-18 > "$T/r$i" & R="$R $!"; done; wait $R; sort "$T"/r* \| uniq -c; get 2041-03-01 2041-03-31; stop` | One line: `10 {"days":["2041-03-17","2041-03-18"]} 200`. Then the same answer once, without the count | cli |
| 9 | A failed commit leaves no lock and no change, and a request that loses a race waits, then succeeds | `uv run pytest -q tests/test_api_days_off.py -k "failed_commit or at_once"` | `3 passed`, and none fail | cli |
| 10 | `GET` without an `end` gives every marked day from `start` onwards, and still refuses a start before 1900 | `. "$TEMP/miles-pr306/env.sh"; start; mark 2041-03-17 2041-03-18; mark 2043-08-02 2043-08-02; for d in 2041-03-18 1899-12-31; do curl -s -w " %{http_code}\n" "$BASE_URL/api/days-off?start=$d"; done; stop` | The two `mark` answers, then `{"days":["2041-03-18","2043-08-02"]} 200`, then a `422` answer with the type `date_too_early` | cli |
| 11 | The architecture page lists the three routes | `grep -oE "(GET\|POST) /api/days-off(/remove)?" docs/architecture.md` | `GET /api/days-off`, `POST /api/days-off` and `POST /api/days-off/remove` | cli |
