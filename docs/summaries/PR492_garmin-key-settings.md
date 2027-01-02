# PR #492: Garmin key settings and the key guide

Issue #450, task T1 of #411. Plan: `plan/issue-450-garmin-key-settings.md`. Approved in one review round.

## 1. Criticality
Criticality: med
Rated: a17231b2dcbe466d3d83b01c0f341ad48fc74908

Raised from low by the pipeline's floor: §5.1 lists something nobody could check here, the guide's steps on Garmin's real page.

- Technical risk: low. The PR adds two optional settings that nothing uses yet, following the pattern the Claude and iCloud keys already use. The specific risk is that the Garmin key, which can read health data, gets shown somewhere. Tests prove that printing the settings and a failed start don't show it. One narrow case remains, only on the owner's own screen (§4.1). Reverting puts the code right. A key already in `.env` would just be ignored.
- Design decisions: low. MILES behaves the same with or without the key (§3).
- Considered higher: high (critical criterion, handling of secrets), which doesn't apply because the key is sent nowhere, existing secrets are handled as before, and `.env` stays out of Git. Also med, for a new setting, which doesn't apply because it has no effect yet.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 A place for the key
The later Garmin tasks need a key that only the owner can make. This PR lets the owner put it in `.env` now, so the check against the real service (T4) can run as soon as it exists. There are two new settings: the key, and an optional expiry date. Garmin doesn't tell MILES when a key expires, so the plan is for MILES to assume one year, and the date is only there to correct that. Blank values count as not set. An expiry that isn't a date stops MILES from starting, with a message that names the setting but not what was typed. The code is in `src/miles/config.py`.

### 2.2 The guide
`docs/setup/garmin-key.md` takes the owner from Garmin's page to a restarted MILES in four steps. It warns that the key reads more than runs, and says how to delete it.

### 2.3 Keeping tests away from the real key
Garmin's own tools read variables that start with `GARMIN_`. The test suite now clears those as well as MILES's own settings, so a test can't pick up the owner's key. The fake-Claude start script also ignores both new settings.

### 2.4 Compared with the plan
Built as planned. The master plan has the ML-50 row and a dated entry that replaces "No Garmin data" for runs only.

## 3. Design decisions
None that change how MILES works. The choice to read runs from Garmin was made in #411, and this PR only records it. The planner made one assumption: `ASSUMED:` the ML-50 row says "In progress" and depends on ML-01 (because this is the epic's first task and #411 depends on #2).

## 4. Technical notes

1. **A key pasted on the wrong line can show in one local command.** If the key is on the expiry line, `npm run alembic` prints it in its error on the owner's screen. It would only leak if that text were then shared. `miles serve` and the import command don't show it. This isn't new: a secret pasted on the port line already does the same. It's in `docs/TODO.md`, with the fix.
2. **The key isn't checked for format.** A mistyped key is accepted silently, and nothing will say so until the pull or the check command exists.
3. There is no new dependency, table or route.

## 5. Check before deciding to merge

1. **The guide hasn't been tried on Garmin's real page.** The address, the one-year choice and the expiry display come from Garmin's documentation. The owner will find out when making the first key. It's in `docs/TODO.md`.
2. **Two iCloud tests failed in the local check.** The builder puts that down to the cloud machine's proxy blocking iCloud. CI's backend and frontend jobs passed on the rated commit.

## 6. Docs updated

- `docs/architecture.md`: the settings count and names (by the builder), and when a raw settings error can show a secret.
- `docs/setup/local-setup.md`: the two new settings and the count.
- `docs/setup/garmin-key.md`: what to do when an older `.env` has no Garmin line.
- `docs/TESTING_AND_EVALUATION.md`: the rows below, in section 2.
- `docs/TODO.md`: a new Garmin section with three follow-ups (§4.1, §5.1 and removing "not used yet").

## 7. Manual testing for this branch

Run these in Git Bash from the worktree root after `npm run setup`, with no `.env` there and no `MILES_*` variables set. Use invented values only.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| Garmin settings: not set, and blank or whitespace-only, both count as not set | Run `uv run python -c "from miles.config import load_settings as l; s=l(None); print(s.garmin_api_key, s.garmin_key_expires)"`. Then run the same command with `MILES_GARMIN_API_KEY="  " MILES_GARMIN_KEY_EXPIRES="  "` in front | Both runs print exactly `None None`, no error | cli | ✅ auto: both runs printed `None None`, exit 0 |
| Garmin settings: both are read exactly from a settings file | `printf 'MILES_GARMIN_API_KEY=invented-key-000\nMILES_GARMIN_KEY_EXPIRES=2031-05-04\n' > "$TEMP/miles-450.env"; uv run python -c "import sys; from pathlib import Path; from miles.config import load_settings as l; s=l(Path(sys.argv[1])); print(s.garmin_api_key.get_secret_value(), s.garmin_key_expires)" "$TEMP/miles-450.env"; rm "$TEMP/miles-450.env"` | Prints exactly `invented-key-000 2031-05-04` | cli | ✅ auto: printed `invented-key-000 2031-05-04` |
| Garmin settings: printing the settings never shows the key | `MILES_GARMIN_API_KEY=invented-key-000 uv run python -c "from miles.config import load_settings as l; print(l(None))"` | Output contains `garmin_api_key=SecretStr('**********')` and doesn't contain `invented-key-000` | cli | ✅ auto: output had `garmin_api_key=SecretStr('**********')`, no `invented-key-000` |
| Garmin settings: a key pasted on the expiry line stops the start and isn't shown | `MILES_DB_PATH="$TEMP/miles-450/m.db" MILES_PRIVATE_DIR="$TEMP/miles-450/private" MILES_GARMIN_KEY_EXPIRES=invented-key-000 uv run miles serve; echo "exit=$?"; ls "$TEMP/miles-450"` | `MILES could not start: MILES_GARMIN_KEY_EXPIRES: Input should be a valid date or datetime, invalid character in year`, then `Fix it in .env or in the environment.`, then `exit=1`. `invented-key-000` doesn't appear. `ls` reports that the folder doesn't exist | cli | ✅ auto: both messages as written, `exit=1`, key not shown, `ls` found no folder |
| Tests don't see the developer's Garmin variables | `GARMIN_PERSONAL_API_KEY=invented GARMIN_PERSONAL_API_BASE_URL=http://127.0.0.1:9 MILES_GARMIN_API_KEY=invented MILES_GARMIN_KEY_EXPIRES=2031-01-01 uv run --frozen pytest -q tests/test_isolation.py tests/test_config.py; echo "exit=$?"` | pytest reports no failures (skipped tests and a deprecation warning are fine), and the last line is `exit=0` | cli | ✅ auto: 175 passed, 1 deprecation warning, `exit=0` |

### Verification run
- Commit: e6b8ef6 · Date: 2027-01-02 · Result: PASS
- ✅ 5 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?
Yes. No changes are needed first. Suggested later, outside this PR: the fix in §4.1.

## Cloud handoff
Issue: #450
PR: #492
Branch: feat/issue-450-garmin-key-settings
Base: main
Plan: plan/issue-450-garmin-key-settings.md
Reviewed: e4ae3fc1e69c5f40dd27afd75ea58c13d1506f47
Needs Verify: none
