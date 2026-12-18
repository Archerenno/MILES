# PR #215: calendar packages and a network guard for the tests (issue #156)

Plan: `plan/issue-156-calendar-packages.md`. Epic: #5 (ML-07, calendar), task T2. Review: approved in the first round, nothing declined.

## 1. Criticality
Criticality: med

- Technical risk: med. It adds new third-party dependencies (6 direct, 26 in all), a build setting that `npm run setup` relies on, and a change to the shared test setup. Some acceptance criteria also have no automated test. If it were wrong, the likely damage is a failed setup or failing tests. MILES itself doesn't use the packages yet, so reverting the PR and running `npm run setup` again would put everything right.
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

`recurring-ical-events` and `x-wr-timezone`, which it brings in, are LGPL-3.0-or-later. `caldav`, `calendaring-config` and `icalendar-searcher` offer a choice of GPL or Apache-2.0, and the plan uses Apache-2.0. These are outside the approved stack and recorded as `ASSUMED:`. The owner has been told but hasn't replied, so they are **not approved yet**.

### 4.2 Building `urllib3-future` from source

Each computer builds it once during `npm run setup`. The build works on Windows and in CI. If a later version dropped the switch, the fork could replace `urllib3` again; the test in §2.2 would catch that.

### 4.3 What the guard misses

- Programs that a test starts. They do inherit the cleaned environment.
- UDP messages sent without connecting first, and compiled libraries that open their own connections.
- A proxy on this computer. If a developer's `HTTPS_PROXY` points to one, the guard sees a local connection and allows it, and the proxy could pass it on. The PR states this.
- Name lookups through `socket.gethostbyname`. The lookup itself would leave the computer, though a connection to the result is still refused. `docs/architecture.md` doesn't list this gap (§6).

Fakes therefore remain the rule, and the guard is a backstop. The reviewer removed each part of the guard in turn and saw tests fail, so the tests do check it.

### 4.4 The planner's other assumptions

- Name lookups other than `localhost` are refused, not just connections.
- Minimum versions are those current on 2026-12-18.
- No test yet stops other MILES code from importing these packages. Nothing does today, and T4 adds that check.

## 5. Check before merging

1. **Licences (owner, unanswered):** are the two LGPL packages, and the three GPL-or-Apache packages used under Apache-2.0, acceptable?
2. **`urllib3-future` (owner, unanswered):** is building it from source to keep the original `urllib3` acceptable?
3. **Proxy variables (owner, optional):** should tests also hide `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` and `NETRC`? The issue named only four prefixes, so this wasn't done.
4. **`main` has moved on.** It has changed `README.md` and `docs/architecture.md` since this branch started. Git reports no conflicts, but CI hasn't necessarily run on the combination.
5. **After merging, run `npm run setup` once** in each checkout. Until then the new package tests fail there.

## 6. Proposed doc changes

`README.md` and `docs/architecture.md` are already updated in this PR. For Finish & Cleanup:

- **`docs/architecture.md`, "Test isolation":** add `socket.gethostbyname` and a proxy on this computer to the list of what the guard doesn't cover.
- **`docs/architecture.md`, "Calendar packages (ML-07)":** replace "pending owner review" if the owner has answered by then.
- **`docs/TESTING_AND_EVALUATION.md`:** add rows 1 to 3 of §7 to section 2, "Manual Settings and Test Isolation Testing". They extend the existing row "Tests don't see the developer's Claude variables" and don't replace it. Rows 4 to 8 check this PR only. The plan assumed no new rows, but the skill's running record calls for them.
- **`docs/TODO.md`, new "Calendar (ML-07)" section:**
  - Owner to confirm the calendar packages' licences and the `urllib3-future` setting, if still open. (From PR #215.)
  - Owner to decide whether tests should also hide the proxy variables and `NETRC`. (From PR #215.)
  - Test guard gap: patch `socket.gethostbyname` and its relatives, so those lookups are refused too. (From PR #215's review.)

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
| 1 | Setup installs the packages and keeps the real `urllib3` | `npm run setup; echo "exit=$?"; "$PY" -c "import urllib3, importlib.metadata as m; print(urllib3.__version__, m.version('urllib3'), m.version('urllib3-future'))"; ls .venv/Lib/site-packages/*.pth; git status --short uv.lock` | `exit=0`. Then `2.8.1 2.8.1 2.25.911`. The only `.pth` file is `miles.pth`. Nothing is printed for `uv.lock` | cli | ✅ auto: exit=0; `2.8.1 2.8.1 2.25.911`; only `miles.pth`; `uv.lock` unchanged (the environment was already installed, so `uv sync` only checked it) |
| 2 | Tests don't see the developer's calendar variables | `CALDAV_URL=http://example.invalid CALDAV_PASSWORD=invented PYTHON_CALDAV_COMMDUMP=1 OAUTHLIB_INSECURE_TRANSPORT=1 GOOGLE_CLOUD_PROJECT=invented "$PY" -m pytest -q tests/test_isolation.py tests/test_calendar_packages.py; echo "exit=$?"` | `32 passed` and `exit=0` (a deprecation warning is fine) | cli | ✅ auto: `32 passed, 1 warning`, exit=0; the warning is a deprecation |
| 3 | A test that contacts another computer fails with the guard's error | `printf 'import socket\n\n\ndef test_probe():\n    socket.create_connection(("192.0.2.1", 443), timeout=1)\n' > tests/test_tmp_probe.py; "$PY" -m pytest -q tests/test_tmp_probe.py; rm tests/test_tmp_probe.py` | `1 failed`, and the output contains `OutsideConnectionRefused: tests may only connect to this computer; refused 192.0.2.1:443` | cli | ✅ auto: `1 failed` with `OutsideConnectionRefused: tests may only connect to this computer; refused 192.0.2.1:443` |
| 4 | The whole suite still passes with the guard on | `npm run check; echo "exit=$?"` | Lint, format check and typecheck pass, pytest and vitest report no failures, the frontend builds, and the last line is `exit=0` | cli | ✅ auto: lint, format and typecheck pass; pytest 1014 passed, 3 skipped; vitest 19 passed; frontend built; exit=0 |
| 5 | The lock file only gains packages | `LOCKDIFF` | `before 54 after 80 added 26`, then `removed []`, then `changed []` | cli | ✅ auto: `before 54 after 80 added 26`, `removed []`, `changed []` |
| 6 | No product, frontend or pipeline file changes | `git diff --name-only "$BASE" HEAD -- src frontend .claude; echo done` | Only `done` | cli | ✅ auto: only `done` |
| 7 | The docs describe the guard, the hidden variables and the packages | `grep -c OutsideConnectionRefused README.md docs/architecture.md; grep -c 'GOOGLE_' README.md docs/architecture.md; grep -c urllib3-future README.md docs/architecture.md; grep -c 'Calendar packages (ML-07)' docs/architecture.md` | Every count is 1 or more | cli | ✅ auto: all seven counts are 1 |
| 8 | The PR lists the licences, the recount and the assumptions | `gh pr view 215 --json body -q .body` | It has a licence table with the six packages, names `recurring-ical-events` and `x-wr-timezone` as LGPL-3.0-or-later, says "54 packages before, 80 after" and "No locked version changed", and has lines starting with `ASSUMED:` | cli | ✅ auto: licence table with the six packages, both LGPL packages named, both recount phrases and `ASSUMED:` lines present |

### Verification run
- Commit: a7ec8c5 · Date: 2026-12-18 · Result: PASS
- ✅ 8 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

Yes, on technical grounds: review approved it, CI is green and the build matches the plan. The licence and `urllib3-future` questions (§5, items 1 and 2) are still open with the owner. No further code change is suggested for this PR; the `gethostbyname` gap can be a follow-up.
