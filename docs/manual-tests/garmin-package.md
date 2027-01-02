# Manual Garmin Package Testing (dev/test-only)

Covers the `miles.garmin` contract, its import guards and the fake provider (PR #491, issue #451). Nothing in the app uses them yet, and nothing here contacts Garmin or needs a key.

Run everything in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. No row needs the app running, and all values are invented. Lines from `uv` that start with `warning:` don't matter. Run this block once; it must end with `ready`.

```bash
mkdir -p "${TEMP:-/tmp}/miles-pr491"
cat > "${TEMP:-/tmp}/miles-pr491/guard.sh" <<'EOS'
# Usage: guard.sh FILE SOURCE   Adds FILE, runs the Garmin guards, removes FILE.
file="$1"; source="$2"
[ ! -e "$file" ] || { echo "STOP: $file already exists"; exit 1; }
trap 'rm -f "$file"' EXIT
printf '%b\n' "$source" > "$file"
uv run pytest -q tests/test_garmin_imports.py 2>&1 | grep -e "Left contains" -e "^FAILED" -e passed
rm -f "$file"
git status --short src
EOS
echo ready
```

Rows 6 to 8 add a temporary file under `src/` and remove it again, so run them one at a time, with no other test run going. They also print any file left changed in `src/`, so a line such as `?? src/...` at the end is a failure. When finished, `rm -rf "${TEMP:-/tmp}/miles-pr491"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | The pull window runs from 90 days back to 1 day ahead, across a leap day and a year change | `uv run python -c $'from datetime import date\nfrom miles.garmin.model import pull_window\nfor d in (date(2031, 4, 30), date(2032, 2, 28), date(2031, 12, 31)):\n    w = pull_window(d)\n    print(w.start, w.end)'` | Three lines: `2031-01-30 2031-05-01`, `2031-11-30 2032-02-29`, `2031-10-02 2032-01-01` | cli |
| 2 | A type that contains `run` is a run, another type isn't, and an unreadable one counts as a run | `uv run python -c $'from miles.garmin.model import counts_as_run\nprint([counts_as_run(k) for k in ("trail_running", "RUNNING", "cycling", "walking", None, " ", 7)])'` | `[True, True, False, False, True, True, True]` | cli |
| 3 | A Garmin error's traceback shows nothing of the error it replaced | `uv run python -c $'from miles.garmin.model import GarminError\ndef fail():\n    raise OSError("-".join(["marker", "value"]))\ntry:\n    fail()\nexcept OSError as e:\n    raise GarminError("unreachable", "OSError", 30) from e' 2>&1 \| tee "${TEMP:-/tmp}/miles-pr491/trace.txt"; grep -c -e marker-value -e "direct cause" "${TEMP:-/tmp}/miles-pr491/trace.txt"` | One traceback ending `miles.garmin.model.GarminError: Garmin request failed (unreachable: OSError)`, then `0` | cli |
| 4 | A Garmin error refuses a value it doesn't expect, without repeating it | `uv run python -c $'from miles.garmin.model import GarminError\nfor args in (("marker", "OSError"), ("rejected", "401 marker"), ("unreachable", "OSError", "marker")):\n    try:\n        GarminError(*args)\n    except ValueError as e:\n        print(e)'` | `unknown Garmin error category`, `error_class must be a class name`, `retry_after must be a whole number of seconds`. `marker` doesn't appear | cli |
| 5 | The fake gives its answers in order, records what was asked, and never makes a run look removed by default | `PYTHONPATH=tests uv run python -c $'from datetime import date\nfrom fake_garmin import FakeGarminProvider\nfrom miles.garmin.model import GarminError, pull_window\nf = FakeGarminProvider([GarminError("key_refused", "HTTPError")], {1: "gone"})\nw = pull_window(date(2031, 6, 15))\ntry:\n    f.pull(w)\nexcept GarminError as e:\n    print(e.category)\nprint(f.pull(w))\nprint(len(f.windows), f.look_up(1), f.look_up(2), f.looked_up)'` | `key_refused`, then `PulledRuns(runs=(), complete=True, skipped=0)`, then `2 gone run [1, 2]` | cli |
| 6 | Garmin code may not import another service package | `bash "${TEMP:-/tmp}/miles-pr491/guard.sh" src/miles/garmin/_tmp.py "import miles.calendar"` | Names `miles/garmin/_tmp.py: miles.calendar`. The only `FAILED` line is `test_garmin_imports_only_the_lower_layers_and_itself_from_miles`. The last line starts `1 failed` | cli |
| 7 | No Garmin code imports `requests` yet. (Once the real session exists, its one module is allowed, and this row still applies to any other) | `bash "${TEMP:-/tmp}/miles-pr491/guard.sh" src/miles/garmin/_tmp.py "import requests"` | Names `miles/garmin/_tmp.py`. The only `FAILED` line is `test_no_garmin_module_imports_requests`. The last line starts `1 failed` | cli |
| 8 | Code that talks to Claude may not import Garmin code | `bash "${TEMP:-/tmp}/miles-pr491/guard.sh" src/miles/ai/_tmp.py "import miles.garmin"` | Names `miles/ai/_tmp.py`. The only `FAILED` line is `test_neither_ai_nor_chat_imports_garmin`. The last line starts `1 failed` | cli |
