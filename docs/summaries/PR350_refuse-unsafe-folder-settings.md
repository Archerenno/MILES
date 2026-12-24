# PR #350: Refuse empty or unsafe folder settings

Issue [#310](https://github.com/archerenno/miles/issues/310). Plan: [`plan/issue-310-refuse-unsafe-folder-settings.md`](../../plan/issue-310-refuse-unsafe-folder-settings.md).

## 1. Criticality
Criticality: med

- Technical risk: med. It changes the shared settings and the start of both commands, so a wrong check could stop MILES from opening. Reverting the PR would put that right: the change only refuses starts, and does so before it writes, moves or deletes anything.
- Design decisions: low. Working setups behave as before; only a folder setting that was already a mistake now stops the start (§3.1, §3.2).
- Considered higher: high for technical risk, because the check protects personal data from a public repo. It didn't apply because the PR only adds a refusal: if the check were wrong, the window's data would be no more exposed than it is today. Med for design, because a start that used to work can now be refused, but that only affects a wrong setting.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 An empty folder setting is an error
MILES has two folder settings: where the database is, and where personal files go. A line such as `MILES_PRIVATE_DIR=` with nothing after it used to mean the root of the repo, which is public. Now an empty value, or one of only spaces, is refused with a message that names the setting and says to give it a path or remove it. The rule is in `Settings` (`src/miles/config.py`), so it covers the window, `miles serve`, the import command and the migration command.

### 2.2 The window won't use an unsafe private folder
While the window is open, it keeps browser data in the private folder. It never checked that Git ignores that folder, so a value such as `data/exports` left that data where it could be committed. Bare `miles` now runs the check that the import command already used, and stops with its message plus "Change MILES_PRIVATE_DIR." It also stops if the folder can't be checked. Links are followed first, so a safe-looking link into the repo is caught. The code is `_check_private_folder` in `src/miles/cli.py`.

### 2.3 What stays the same
`miles serve` doesn't use that folder, so it still starts, and Chat still shows its own notice about an unsafe folder.

### 2.4 Compared to the plan
No divergence. One existing import test used an empty value to mean the repo root; it now uses `.`, because empty is refused earlier.

## 3. Design decisions

1. **A wrong private folder stops the window** (starting MILES, a core step, but only with a wrong setting). Before: the window opened and wrote its data there. After: a message in the terminal and no window. The issue chose this. The planner chose the timing, as an `ASSUMED:`: the check runs before the port is bound and the database is upgraded, not just before the window, because a start that will be refused shouldn't change anything.
2. **An empty or blank folder setting is refused everywhere**, including `miles serve`. Before: it silently meant the repo root. The issue chose this.
3. **Only a blank value is refused by the settings** (`ASSUMED:` by the planner). `.` is still accepted, because it was typed on purpose. The window then refuses it as a private folder, and as a database path it fails later with the existing "is a directory" message.
4. **The message says which setting to change** (`ASSUMED:` by the planner), because the shared check's own message doesn't.

## 4. Technical notes

1. **Blank values are caught before they become a path.** Python turns an empty path into `.`, so a later check couldn't tell the two apart.
2. **Risk: a safe folder is refused.** The owner would see the message instead of the window until the setting is changed or the PR reverted. No data is touched. Tests cover an ignored folder in the repo, and other start tests use one outside it.
3. **Risk: an unsafe folder is missed.** The window's data would sit in the repo while MILES runs, as it does today. Known gaps in the shared check, such as another worktree of this repo, are still in `docs/TODO.md`.
4. **`~` still isn't expanded** (out of scope). `~/exports` means a folder called `~` inside the repo, which the window refuses. The `docs/TODO.md` entry is cut down to this point, as the planner assumed.
5. **No new dependency, migration or paid call.**

## 5. Check before merging

1. **Your own `.env`.** If it has `MILES_DB_PATH=` or `MILES_PRIVATE_DIR=` with nothing after it, MILES won't start after this merge. Delete the line or give it a path. A private folder inside the repo must be `private` or be under a folder with that name.
2. **No real window was opened, and nothing was run on Windows.** The builder and the reviewer used Linux, and Verify was skipped. The tests use a stand-in window. Row 7 is the check on Windows.
3. **Review:** 1 round, approved at `e670de0`, nothing declined. The commit after it changes docs only.

## 6. Docs updated

- `docs/architecture.md`: the window now makes the folder check (review's doc fix).
- `docs/extract-package.md`: an empty private folder is refused by the settings (review's doc fix).
- `docs/conventions/backend.md`: blank values, and the window's first check (review's doc fixes).
- `docs/TESTING_AND_EVALUATION.md`: new §62 with the rows below.
- Already in the reviewed commit: `docs/setup/local-setup.md` and `docs/TODO.md`.

## 7. Manual testing for this branch

Run every `cli` row in one Git Bash window (or any bash shell) from the root of a clean worktree, after `npm run setup`. Run this first:

```bash
W="${TEMP:-/tmp}/miles-pr350"; rm -rf "$W"; mkdir -p "$W"
export MILES_DB_PATH="$W/miles.db" MILES_PRIVATE_DIR="$W/private" MILES_PORT=8793
```

The exports keep every row away from a real database. A `warning:` line from uv can be ignored. When finished, run `rm -rf "$W"; unset MILES_DB_PATH MILES_PRIVATE_DIR MILES_PORT`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | An empty or blank database path stops both commands | `for v in "" "  "; do MILES_DB_PATH="$v" uv run miles; echo "exit $?"; MILES_DB_PATH="$v" uv run miles serve; echo "exit $?"; done; ls -A "$W"` | Four times the same three lines: `MILES could not start: MILES_DB_PATH is empty or blank. Give it a path, or remove it to use the default.`, `Fix it in .env or in the environment.` and `exit 1`. `ls` prints nothing. No window opens | cli | pending |
| 2 | An empty or blank private folder stops both commands | `for v in "" "  "; do MILES_PRIVATE_DIR="$v" uv run miles; echo "exit $?"; MILES_PRIVATE_DIR="$v" uv run miles serve; echo "exit $?"; done; ls -A "$W"` | As in row 1, but the message names `MILES_PRIVATE_DIR` | cli | pending |
| 3 | An empty line in the real `.env` is refused too | `[ -e .env ] && echo "STOP: .env exists" \|\| { echo 'MILES_PRIVATE_DIR=' > .env; env -u MILES_PRIVATE_DIR uv run miles serve; echo "exit $?"; rm .env; }` | `MILES could not start: MILES_PRIVATE_DIR is empty or blank. Give it a path, or remove it to use the default.`, `Fix it in .env or in the environment.` and `exit 1` | cli | pending |
| 4 | The window doesn't open, and nothing is written, with a private folder that Git doesn't ignore | `for v in data/exports . private/../data; do MILES_PRIVATE_DIR="$v" uv run miles; echo "exit $?"; done; ls -d data webview; ls -A "$W"; git status --short` | Three times a line that starts with `MILES could not start: private folder`, gives the full path and ends with `is inside the repository but not under a folder named "private"; nothing was read or written. Change MILES_PRIVATE_DIR.`, each followed by `exit 1`. No `MILES database:` line and no window. `ls -d` says `No such file or directory` for `data` and `webview`. The last two commands print nothing (`git status` may list a PR summary that Verify has edited) | cli | pending |
| 5 | `miles serve` still starts with that folder, and doesn't create it | `MILES_PRIVATE_DIR=data/exports uv run miles serve > "$W/serve.log" 2>&1 & P=$!; for i in $(seq 60); do curl -s -o /dev/null http://127.0.0.1:8793/api/health && break; sleep 0.5; done; curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8793/api/health; kill $P; sleep 2; curl -s http://127.0.0.1:8793/api/health \|\| echo stopped; ls -d data` | `200`, then `stopped`, then `ls` says `No such file or directory`. A shell message about the ended job is fine | cli | pending |
| 6 | The import command refuses an empty private folder | `MILES_PRIVATE_DIR= uv run python -m miles.extract notes; echo "exit $?"` | `error: invalid setting MILES_PRIVATE_DIR (check the environment and .env)`, then `exit 2` | cli | pending |
| 7 | The window still opens with an ignored private folder inside the repo | On Windows, open PowerShell in the worktree folder and paste: `$env:MILES_DB_PATH="$env:TEMP\miles-pr350-human\miles.db"; $env:MILES_PRIVATE_DIR="private\pr350"; $env:MILES_PORT="8793"; uv run miles`. When the window shows Home, close it with the X, then run `$LASTEXITCODE; Test-Path private\pr350\webview`. Close the terminal afterwards, so the settings are gone | A window titled `MILES` opens and shows Home (or `The UI isn't built yet` without a build). After closing it: `0`, then `False` | human | 👤 human |

### Verification run
- Skipped (cloud run: /autoship-cloud always skips Verify; it can run on the laptop)

## 8. Ready to merge?

Yes. The acceptance criteria are met and nothing further is suggested. Look at §5.1 first.

## Cloud handoff
Issue: #310
PR: #350
Branch: feat/issue-310-refuse-unsafe-folder-settings
Base: main
Plan: plan/issue-310-refuse-unsafe-folder-settings.md
Reviewed: fb20f42e2f357263d0c204195fd3c3e7e082149d
Needs Verify: none
