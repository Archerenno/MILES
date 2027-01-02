# PR #491: the foundation of the Garmin run pull (#451)

Task T2 of epic #411 (ML-50). Plan: `plan/issue-451-garmin-package-foundation.md`. Approved at the first review round.

## 1. Criticality
Criticality: low
Rated: 91106b18fd54a6d565aed477ba51390fdce0f695

- Technical risk: low. This is a new, separate package that nothing in the running app uses. It stores nothing, contacts nothing and adds no dependency, and every acceptance criterion has an automated test. If something in it is wrong, no user would notice today, and reverting the PR would put things right completely. The only change to existing code is one more allowed name in an import test.
- Design decisions: low. Nothing the owner sees or does changes (§3). The rules it fixes only take effect when later tasks use them.
- Considered higher: med, because later tasks rely on the rule for what counts as a run, and on errors that hide private data (§4.1, §4.2). It didn't apply, because neither runs in the app yet and both are tested.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 The agreement between Garmin and the rest of MILES
Later tasks will fetch runs, store them and show them. They can only be built separately, and without a Garmin key, if they agree first on what a run looks like. `src/miles/garmin/model.py` sets that agreement. A run is an id, a start time and up to seven measurements such as distance, duration and heart rate. It has no place for a name, type or location, so private details can't slip through to storage. A pull also says whether it read everything, because only a full answer may lead MILES to ask whether a missing run was deleted.

### 2.2 Which days are pulled, and what counts as a run
A pull covers 90 days back to 1 day ahead of the owner's date. An activity is a run if Garmin's type for it contains `run`. If the type can't be read, it counts as a run, because the opposite mistake would remove a real run. Both rules live in one place, so the later parts can't disagree.

### 2.3 Errors that can't leak
An error from a network library can hold the key, an access token or an answer with locations in it. `GarminError` replaces it, and carries only one of three fixed categories, the original error's class name and how long Garmin asked MILES to wait. Python normally prints the original error along with its replacement; this one blocks that.

### 2.4 Guards
`tests/test_garmin_imports.py` fails if the package imports another part of MILES that it shouldn't, or the `requests` network library, or if the code that talks to Claude imports the package. Each guard is tested with planted bad imports.

### 2.5 A stand-in for Garmin
`tests/fake_garmin.py` gives later tests prepared answers and errors, records what it was asked and can imitate a slow network.

### 2.6 Compared with the plan
Built as planned, with no divergence. The fake also records which activities were looked up, as the plan said it would.

## 3. Design decisions
None that change how the product works for the owner. The planner filled in these details (each an `ASSUMED:`), which will matter once runs are pulled:

- Letter case is ignored when deciding whether an activity is a run. This can only keep a run, never remove one.
- "Unreadable" means a type that is blank or isn't text.
- The waiting time is a whole number of seconds, 0 or more, or missing. The code that reads Garmin's header does the conversion.
- The fake answers "still a run" for an unknown activity, and a full, empty pull when nothing is prepared. The first can't make a later test remove a run by accident. The second can lead to look-ups, which then answer "still a run".
- "No chat route" means `miles.api.chat`, the only route that talks to Claude.

## 4. Technical notes

### 4.1 A wrong run rule could hide a real run later
Once storing is built (T6), a run wrongly judged to be another activity would disappear from the owner's list. That is why every doubtful case counts as a run.

### 4.2 The error protects tracebacks, not careless code
Code that catches a library's error can still log that error itself. So the convention is to raise `GarminError` outside the block that caught it. T3 has to follow this, and its review should check it.

### 4.3 The Claude guard checks direct imports only
It looks at `miles.ai` and the chat route. A new route that talks to Claude has to be added to it, or run data could reach Claude without a test failing.

### 4.4 The `requests` guard must change in T3
It expects no importer today. T3 adds the real connection and has to name its one module there. This is in `docs/TODO.md`.

### 4.5 Checks in the cloud session
Two iCloud calendar tests fail there, because its network proxy refuses iCloud. They are reported to fail the same way on an untouched `main`. CI passed on the rated commit.

## 5. Anything the human should check
Nothing is needed before merging. If one of the assumptions in §3 looks wrong, it is cheapest to change before T3, T6 and T11 build on it.

## 6. Docs updated
- `docs/conventions/backend.md`: the reviewer's three corrections, which add `miles.garmin` to the import exceptions, and a new "Garmin runs" bullet with the rules later tasks follow.
- `docs/manual-tests/garmin-package.md`: new, the rows in §7 with their setup.
- `docs/TESTING_AND_EVALUATION.md`: new section 71 and its Contents line.
- `docs/TODO.md`: a "Garmin runs (ML-50)" section with the follow-up in §4.4.
- `docs/architecture.md` was already updated by the implementation, and needed nothing more.

## 7. Manual testing for this branch

Run the setup block at the top of `docs/manual-tests/garmin-package.md` once first, in Git Bash from the worktree root. Run rows 6 to 8 one at a time.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The pull window runs from 90 days back to 1 day ahead, across a leap day and a year change | `uv run python -c $'from datetime import date\nfrom miles.garmin.model import pull_window\nfor d in (date(2031, 4, 30), date(2032, 2, 28), date(2031, 12, 31)):\n    w = pull_window(d)\n    print(w.start, w.end)'` | Three lines: `2031-01-30 2031-05-01`, `2031-11-30 2032-02-29`, `2031-10-02 2032-01-01` | cli | ✅ auto: three lines `2031-01-30 2031-05-01`, `2031-11-30 2032-02-29`, `2031-10-02 2032-01-01` |
| 2 | A type that contains `run` is a run, another type isn't, and an unreadable one counts as a run | `uv run python -c $'from miles.garmin.model import counts_as_run\nprint([counts_as_run(k) for k in ("trail_running", "RUNNING", "cycling", "walking", None, " ", 7)])'` | `[True, True, False, False, True, True, True]` | cli | ✅ auto: `[True, True, False, False, True, True, True]` |
| 3 | A Garmin error's traceback shows nothing of the error it replaced | `uv run python -c $'from miles.garmin.model import GarminError\ndef fail():\n    raise OSError("-".join(["marker", "value"]))\ntry:\n    fail()\nexcept OSError as e:\n    raise GarminError("unreachable", "OSError", 30) from e' 2>&1 \| tee "${TEMP:-/tmp}/miles-pr491/trace.txt"; grep -c -e marker-value -e "direct cause" "${TEMP:-/tmp}/miles-pr491/trace.txt"` | One traceback ending `miles.garmin.model.GarminError: Garmin request failed (unreachable: OSError)`, then `0` | cli | ✅ auto: one traceback ending `GarminError: Garmin request failed (unreachable: OSError)`, then `0` |
| 4 | A Garmin error refuses a value it doesn't expect, without repeating it | `uv run python -c $'from miles.garmin.model import GarminError\nfor args in (("marker", "OSError"), ("rejected", "401 marker"), ("unreachable", "OSError", "marker")):\n    try:\n        GarminError(*args)\n    except ValueError as e:\n        print(e)'` | `unknown Garmin error category`, `error_class must be a class name`, `retry_after must be a whole number of seconds`. `marker` doesn't appear | cli | ✅ auto: the three expected messages, no `marker` |
| 5 | The fake gives its answers in order, records what was asked, and never makes a run look removed by default | `PYTHONPATH=tests uv run python -c $'from datetime import date\nfrom fake_garmin import FakeGarminProvider\nfrom miles.garmin.model import GarminError, pull_window\nf = FakeGarminProvider([GarminError("key_refused", "HTTPError")], {1: "gone"})\nw = pull_window(date(2031, 6, 15))\ntry:\n    f.pull(w)\nexcept GarminError as e:\n    print(e.category)\nprint(f.pull(w))\nprint(len(f.windows), f.look_up(1), f.look_up(2), f.looked_up)'` | `key_refused`, then `PulledRuns(runs=(), complete=True, skipped=0)`, then `2 gone run [1, 2]` | cli | ✅ auto: `key_refused`, `PulledRuns(runs=(), complete=True, skipped=0)`, `2 gone run [1, 2]` |
| 6 | Garmin code may not import another service package | `bash "${TEMP:-/tmp}/miles-pr491/guard.sh" src/miles/garmin/_tmp.py "import miles.calendar"` | Names `miles/garmin/_tmp.py: miles.calendar`. The only `FAILED` line is `test_garmin_imports_only_the_lower_layers_and_itself_from_miles`. The last line starts `1 failed` | cli | ✅ auto: named `miles/garmin/_tmp.py: miles.calendar`, only FAILED was the expected test, `1 failed`, `src/` clean |
| 7 | No Garmin code imports `requests` yet. (Once the real session exists, its one module is allowed, and this row still applies to any other) | `bash "${TEMP:-/tmp}/miles-pr491/guard.sh" src/miles/garmin/_tmp.py "import requests"` | Names `miles/garmin/_tmp.py`. The only `FAILED` line is `test_no_garmin_module_imports_requests`. The last line starts `1 failed` | cli | ✅ auto: named `miles/garmin/_tmp.py`, only FAILED was the expected test, `1 failed`, `src/` clean |
| 8 | Code that talks to Claude may not import Garmin code | `bash "${TEMP:-/tmp}/miles-pr491/guard.sh" src/miles/ai/_tmp.py "import miles.garmin"` | Names `miles/ai/_tmp.py`. The only `FAILED` line is `test_neither_ai_nor_chat_imports_garmin`. The last line starts `1 failed` | cli | ✅ auto: named `miles/ai/_tmp.py`, only FAILED was the expected test, `1 failed`, `src/` clean |

### Verification run
- Commit: d2ca3c4 · Date: 2027-01-02 · Result: PASS
- ✅ 8 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?
Ready to merge once Verify has run on the laptop. No further changes suggested.

## Cloud handoff
Issue: #451
PR: #491
Branch: feat/issue-451-garmin-package-foundation
Base: main
Plan: plan/issue-451-garmin-package-foundation.md
Reviewed: 91106b18fd54a6d565aed477ba51390fdce0f695
Needs Verify: none
