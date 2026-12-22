# PR #215: calendar packages and a network guard for the tests (issue #156)

Plan: `plan/issue-156-calendar-packages.md`. Epic: #5 (ML-07, calendar), task T2. Review: approved in both rounds (the second after `main` was merged in), nothing declined.

## 1. Criticality
Criticality: med

- Technical risk: med. It adds new third-party dependencies (6 direct, 26 in all), a build setting that `npm run setup` relies on, and a change to the shared test setup. Some acceptance criteria also have no automated test, and there were two review rounds. If it were wrong, the likely damage is a failed setup or failing tests. MILES itself doesn't use the packages yet, so reverting the PR and running `npm run setup` again would put everything right.
- Design decisions: low. The owner sees no change in MILES (§3).
- Considered higher: high, because these packages will later carry calendar sign-ins. It doesn't apply: no credential, personal data or outside connection is involved yet, and a revert leaves no damage.
- Criteria resting only on testing-table rows: 5, 6, 7, 8

## 2. What was built, compared with the plan

The build matches the plan; no divergence was found. Nothing under `src/`, `frontend/` or `.claude/` changes.

### 2.1 The packages the calendar needs

Later tasks will sign in to Google, read iCloud calendars, parse events, expand repeating events and handle named time zones. None of the packages for that was installed, and nobody had tried them on Linux with Python 3.15. This PR adds them all at once, so their number and licences can be judged in one place.

| Package | Used for | Licence |
|---|---|---|
| `google-auth-oauthlib` | Google sign-in | Apache-2.0 |
| `google-auth` | Authorised calls to Google Calendar | Apache-2.0 |
| `caldav` | Reading iCloud calendars | GPL-3.0-or-later or Apache-2.0; used under Apache-2.0 |
| `icalendar` | Parsing events | BSD-2-Clause |
| `recurring-ical-events` | Expanding repeats | LGPL-3.0-or-later |
| `tzdata` | Named time zones on Windows | Apache-2.0 |

The lock file grows from 54 to 80 packages. None was removed and no locked version changed; this was recounted for this summary. `tests/test_calendar_packages.py` checks that the packages import, that Auckland time has the right summer and winter offsets, and that all six are declared. It passes in CI, which covers Linux.

### 2.2 Stopping one package from overwriting another

`caldav` brings in `urllib3-future`, a fork of the common `urllib3` web library. As normally installed, it copies itself over `urllib3` every time Python starts. Google's sign-in traffic would then run on the fork, while the lock file still named the original.

Two settings under `[tool.uv]` in `pyproject.toml` build the fork from source with that behaviour switched off, so both are installed side by side. A test fails if the original is ever replaced.

### 2.3 Tests can only reach this computer

The calendar is the first feature whose tests could contact a real service by mistake, for example if a fake were missing. Now any attempt by the test process to connect to, or look up, another computer fails with `OutsideConnectionRefused`. Connections within this computer still work, because many tests need them.

The error is deliberately not an ordinary network error. Calendar code will treat those as "service unreachable" and carry on, which would hide the missing fake. The guard is in `tests/conftest.py`, with a separate part for Windows, where Python's async connections take another route.

### 2.4 Tests can't see the developer's calendar settings

The new libraries read their own environment variables, such as `GOOGLE_*` and `CALDAV_*`. The test setup now hides these, and `PYTHON_CALDAV*` and `OAUTHLIB_*`, from every test, as it already did for `MILES_*` and `ANTHROPIC_*`.

## 3. Design decisions

None. MILES works exactly as before for the owner.

## 4. Technical notes

### 4.1 Licences

`recurring-ical-events` and `x-wr-timezone`, which it brings in, are LGPL-3.0-or-later. `caldav`, `calendaring-config` and `icalendar-searcher` offer a choice of GPL or Apache-2.0, and the plan uses Apache-2.0. These were outside the approved stack. The owner approved them on 2026-12-19, including the two LGPL ones (comment on issue #156). The PR body still marks them as `ASSUMED:`.

### 4.2 Building `urllib3-future` from source

The owner approved this on 2026-12-19 too. Each computer builds it once during `npm run setup`. The build works on Windows and in CI. If a later version dropped the switch, the fork could replace `urllib3` again; the test in §2.2 would catch that.

### 4.3 What the guard misses

- Programs that a test starts. They do inherit the cleaned environment.
- UDP messages sent without connecting first, and compiled libraries that open their own connections.
- A proxy on this computer. If a developer's `HTTPS_PROXY` points to one, the guard sees a local connection and allows it, and the proxy could pass it on. The PR states this, and it is in `docs/TODO.md` for the owner to decide.
- Name lookups through `socket.gethostbyname`. The lookup itself would leave the computer, though a connection to the result is still refused. A follow-up is in `docs/TODO.md`.

Fakes therefore remain the rule, and the guard is a backstop. The reviewer removed each part of the guard in turn and saw tests fail, so the tests do check it.

### 4.4 The planner's other assumptions

- Name lookups other than `localhost` are refused, not just connections.
- The guard's error is a `RuntimeError`, not an ordinary network error (§2.3), and the name `localhost` counts as this computer.
- Minimum versions are those current on 2026-12-18, and all six packages are declared even where another one brings them in.
- Proxy variables and `NETRC` are not hidden from tests (§4.3).
- The package tests have their own file, `tests/test_calendar_packages.py`.
- No test yet stops other MILES code from importing these packages. Nothing does today, and T4 adds that check.

## 5. Check before merging

1. **`main` has been merged in** (177bdae). The only conflict was in `docs/architecture.md`, "Test isolation" (§6.1). CI passes on the result, and so does the full backend suite on Windows.
2. **Proxy variables (owner, optional, doesn't block):** should tests also hide `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` and `NETRC`? The issue named only four prefixes, so this wasn't done.
3. **After merging, run `npm run setup` once** in each checkout. Until then the new package tests fail there.

The licence and `urllib3-future` questions are answered (§4.1, §4.2).

## 6. Docs updated

- `docs/architecture.md`, "Test isolation": the hidden variables, the guard and its limits.
- `docs/architecture.md`, "Design decisions": what the packages are for, their licences and the owner's approval.
- `README.md`, "Backend conventions": the `urllib3-future` setting, the hidden variables and the guard.
- `docs/TESTING_AND_EVALUATION.md`, section 2: three rows, from rows 1 to 3 of §7. Rows 4 to 8 check this PR only.
- `docs/TODO.md`, "Core platform": the `gethostbyname` gap and the proxy question.

### 6.1 Applied when `main` was merged in

Both edits are to `docs/architecture.md`. They change lines that `main` had rewritten, so they were made in the merge itself.

1. "Test isolation" (the conflict): keep `main`'s whole paragraph, but replace "clears `MILES_*` and `ANTHROPIC_*` variables" with "clears `MILES_*`, `ANTHROPIC_*`, `CALDAV_*`, `PYTHON_CALDAV*`, `OAUTHLIB_*` and `GOOGLE_*` variables". Keep the branch's "As a backstop, ..." paragraph too.
2. "Claude client", "One request per call": replace "`tests/conftest.py` clears only `MILES_*` and `ANTHROPIC_*`: the SDK documents no `CLAUDE_*` variable" with "`tests/conftest.py` clears `MILES_*` and `ANTHROPIC_*` but no `CLAUDE_*` variable: the SDK documents none".

## 7. Manual testing for this branch

Run in Git Bash from the root of this branch's worktree, after `npm run setup`. No server is needed. Define these once per shell:

```bash
PY=.venv/Scripts/python.exe
BASE=$(git merge-base origin/main HEAD)
LOCKDIFF() { "$PY" - "$BASE" <<'EOF'
import subprocess
import sys
import tomllib


def load(ref):
    run = subprocess.run(["git", "show", f"{ref}:uv.lock"], capture_output=True)
    return {p["name"]: p["version"] for p in tomllib.loads(run.stdout.decode())["package"]}


old, new = load(sys.argv[1]), load("HEAD")
print("before", len(old), "after", len(new), "added", len(new.keys() - old.keys()))
print("removed", sorted(old.keys() - new.keys()))
print("changed", [n for n in old if n in new and old[n] != new[n]])
EOF
}
```

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Setup installs the packages and keeps the real `urllib3` | `npm run setup; echo "exit=$?"; "$PY" -c "import urllib3, importlib.metadata as m; print(urllib3.__version__, m.version('urllib3'), m.version('urllib3-future'))"; ls .venv/Lib/site-packages/*.pth; git status --short uv.lock` | `exit=0`. Then `2.8.1 2.8.1 2.25.911`. The only `.pth` file is `miles.pth`. Nothing is printed for `uv.lock` | cli | ✅ auto: exit=0; `2.8.1 2.8.1 2.25.911`; only `miles.pth`; no `uv.lock` change |
| 2 | Tests don't see the developer's calendar variables | `CALDAV_URL=http://example.invalid CALDAV_PASSWORD=invented PYTHON_CALDAV_COMMDUMP=1 OAUTHLIB_INSECURE_TRANSPORT=1 GOOGLE_CLOUD_PROJECT=invented "$PY" -m pytest -q tests/test_isolation.py tests/test_calendar_packages.py; echo "exit=$?"` | All tests pass, none fail, and `exit=0` (a deprecation warning is fine) | cli | ✅ auto: 33 passed, 1 deprecation warning, exit=0 |
| 3 | A test that contacts another computer fails with the guard's error | `printf 'import socket\n\n\ndef test_probe():\n    socket.create_connection(("192.0.2.1", 443), timeout=1)\n' > tests/test_tmp_probe.py; "$PY" -m pytest -q tests/test_tmp_probe.py; rm tests/test_tmp_probe.py` | `1 failed`, and the output contains `OutsideConnectionRefused: tests may only connect to this computer; refused 192.0.2.1:443` | cli | ✅ auto: 1 failed with `OutsideConnectionRefused: tests may only connect to this computer; refused 192.0.2.1:443`; probe file removed |
| 4 | The whole suite still passes with the guard on | `npm run check; echo "exit=$?"` | Lint, format check and typecheck pass, pytest and vitest report no failures, the frontend builds, and the last line is `exit=0` | cli | ✅ auto: exit=0; lint, format and typecheck clean; pytest 2347 passed, 4 skipped; vitest 98 passed; frontend built |
| 5 | The lock file only gains packages | `LOCKDIFF` | `before 54 after 80 added 26`, then `removed []`, then `changed []` | cli | ✅ auto: `before 54 after 80 added 26`, `removed []`, `changed []` |
| 6 | No product, frontend or pipeline file changes | `git diff --name-only "$BASE" HEAD -- src frontend .claude; echo done` | Only `done` | cli | ✅ auto: only `done` |
| 7 | The docs describe the guard, the hidden variables and the packages | `grep -c OutsideConnectionRefused README.md docs/architecture.md; grep -c 'GOOGLE_' README.md docs/architecture.md; grep -c urllib3-future README.md docs/architecture.md; grep -c 'Calendar packages (ML-07)' docs/architecture.md` | Every count is 1 or more | cli | ✅ auto: all seven counts are 1 |
| 8 | The PR lists the licences, the recount and the assumptions | `gh pr view 215 --json body -q .body` | It has a licence table with the six packages, names `recurring-ical-events` and `x-wr-timezone` as LGPL-3.0-or-later, says "54 packages before, 80 after" and "No locked version changed", and has lines starting with `ASSUMED:` | cli | ✅ auto: licence table with the six packages, both LGPL packages named, recount and no-version-change statements, `ASSUMED:` lines present |

### Verification run
- Commit: e058ac5 · Date: 2026-12-22 · Result: PASS
- ✅ 8 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

Once Verify passes. `main` is merged in with the two edits in §6.1, and CI passes on the result. No code change is suggested: the review approved the code, the build matches the plan and the owner has approved the packages. The `gethostbyname` gap can be a follow-up.
