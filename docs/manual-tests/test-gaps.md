# Manual Automated-Test Gap Testing (dev/test-only)

Covers the tests added in PR #379 (issue #312). Each row breaks one behaviour in the source, runs the tests that guard it and restores the file, to show that they notice. The tests' guard against outside lookups is in section 2 of [`../TESTING_AND_EVALUATION.md`](../TESTING_AND_EVALUATION.md).

Run everything in Git Bash (or any bash shell) from the worktree root, after `npm run setup`, with no uncommitted changes. The app doesn't need to be running, and all values are made up. Run this block once; it must end with `ready`.

```bash
T="${TEMP:-/tmp}/miles-pr379"; mkdir -p "$T"
cat > "$T/break.py" <<'EOF'
"""break.py FILE OLD NEW TEST [NAME]: swap OLD for NEW, run the tests, restore FILE."""
import os
import re
import subprocess
import sys
from pathlib import Path

file, old, new, test, *name = sys.argv[1:]
path = Path(file)
before = path.read_bytes()
source = before.decode().replace("\r\n", "\n")
if old not in source:
    sys.exit("STOP: the text to change isn't in " + file)
if test.endswith(".ts"):
    command = "npm --prefix frontend run test -- " + test
else:
    command = "uv run --frozen pytest -q " + test + "".join(" -k " + n for n in name)
try:
    path.write_bytes(source.replace(old, new).encode())
    run = subprocess.run(command, shell=True, capture_output=True, timeout=120,
                         env={**os.environ, "COLUMNS": "250"})
finally:
    path.write_bytes(before)
output = re.sub(r"\x1b\[[0-9;]*m", "", (run.stdout + run.stderr).decode("utf-8", "replace"))
for line in output.splitlines():
    if re.match(r"FAILED|\s*FAIL |\d+ (failed|passed)|\s+Tests ", line):
        print(line.strip())
EOF
echo ready
```

Run the rows one at a time, with no other test run going. Every test run must end by itself: a `TimeoutExpired` error means a test hung. A `warning:` line from uv can be ignored. After the last row, `git status --short src frontend` must print nothing. Then run `rm -rf "$T"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A websocket that skips the Host check is noticed | `uv run python "$T/break.py" src/miles/api/host_check.py 'if allowed:' 'if allowed or scope["type"] == "websocket":' tests/test_api_app.py` | The only `FAILED` line names `test_a_websocket_with_a_foreign_host_is_refused`. The last line starts `1 failed` | cli |
| 2 | Trusting `X-Forwarded-Host` or `Forwarded` is noticed | `uv run python "$T/break.py" src/miles/api/host_check.py '        check = Trusted' $'        h = scope.get("headers", [])\n        scope = dict(scope, headers=[(b"host", v.removeprefix(b"host=")) for k, v in h if b"forwarded" in k] + list(h))\n        check = Trusted' tests/test_api_app.py` | Four `FAILED` lines, two each for `test_a_forwarded_local_name_does_not_admit_a_foreign_host` and `test_a_forwarded_foreign_name_does_not_refuse_a_local_host`. The last line starts `4 failed` | cli |
| 3 | Changing a route's own 400 is noticed | `uv run python "$T/break.py" src/miles/api/host_check.py 'await self.app(scope, receive, send)' 'await self.app(scope, receive, lambda m: send(dict(m, status=403) if m.get("status") == 400 else m))' tests/test_api_app.py` | The only `FAILED` line names `test_a_routes_own_400_passes_through_unchanged`. The last line starts `1 failed` | cli |
| 4 | Leaving `/api/activity` out of the Host check is noticed | `uv run python "$T/break.py" src/miles/api/host_check.py 'if allowed:' 'if allowed or scope.get("path") == "/api/activity":' tests/test_api_app.py` | Every `FAILED` line names `test_the_host_check_runs_before_routing` with `/api/activity`. The last line starts `2 failed` | cli |
| 5 | A start that skips the database upgrade fails its test instead of hanging it | `uv run python "$T/break.py" src/miles/cli.py 'migrate_to_head(settings)' 'pass' tests/test_cli.py test_any_other_upgrade_error_shows_only_its_type` | Within a few seconds, one `FAILED` line that names the test and ends with `Failed: built`, then `1 failed` | cli |
| 6 | Renamed iCloud settings fail their test instead of hanging it | `uv run python "$T/break.py" src/miles/config.py icloud_ icloudx_ tests/test_cli.py test_a_bad_icloud_setting_is_named_but_its_value_is_not_shown` | Within a few seconds, one `FAILED` line that names the test and ends with `Failed: accepted`, then `1 failed` | cli |
| 7 | A section open that answers with the database error is noticed | `uv run python "$T/break.py" src/miles/api/activity.py $'    entry = add_entry(session, "section_opened", item=("section", body.section))\n    session.commit()\n' $'    from fastapi import HTTPException\n    try:\n        entry = add_entry(session, "section_opened", item=("section", body.section))\n        session.commit()\n    except Exception as error:\n        raise HTTPException(500, str(error))\n' tests/test_api_activity_section_opens.py` | Two `FAILED` lines: `test_a_storage_failure_is_a_plain_500` and `test_the_exception_of_a_failed_write_shows_no_sent_value`. The last line starts `2 failed` | cli |
| 8 | A database error that shows the values sent is noticed | `uv run python "$T/break.py" src/miles/db/engine.py 'hide_parameters=True' 'hide_parameters=False' tests/test_api_activity_section_opens.py` | The only `FAILED` line names `test_the_exception_of_a_failed_write_shows_no_sent_value`. The last line starts `1 failed` | cli |
| 9 | A budget route that answers with the database error is noticed | `uv run python "$T/break.py" src/miles/api/ai.py '    return budget_response(budget_status(settings, engine))' $'    from fastapi import HTTPException\n    try:\n        return budget_response(budget_status(settings, engine))\n    except Exception as error:\n        raise HTTPException(500, str(error))' tests/test_api_ai.py` | The only `FAILED` line names `test_a_database_error_is_a_plain_500`. The last line starts `1 failed` | cli |
| 10 | A section id with a capital, or longer than 40 characters, is noticed | `for id in Hours aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa; do uv run python "$T/break.py" frontend/src/sections/registry.ts 'id: "hours"' "id: \"$id\"" src/sections/registry.test.ts; done` | Twice: a `FAIL` line with `every section id is 1 to 40 lowercase letters, digits or hyphens`, and `Tests  1 failed \| 2 passed (3)` | cli |
| 11 | Two sections with one id are noticed | `uv run python "$T/break.py" frontend/src/sections/registry.ts 'id: "hours"' 'id: "calendar"' src/sections/registry.test.ts` | A `FAIL` line with `no two sections share an id`, and `Tests  1 failed \| 2 passed (3)` | cli |
| 12 | Two sections with one path are noticed, whatever the letter case or trailing slash | `uv run python "$T/break.py" frontend/src/sections/registry.ts 'path: "/hours"' 'path: "/Calendar/"' src/sections/registry.test.ts` | A `FAIL` line with `no two sections share a path`, and `Tests  1 failed \| 2 passed (3)` | cli |
