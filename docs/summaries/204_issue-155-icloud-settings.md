# PR #204: iCloud credential settings (issue #155, epic #5 task T1)

## 1. Criticality
Criticality: med

- Technical risk: med. The change touches the one settings object that every MILES start loads, and the setup guide's wording is an acceptance criterion that no automated test covers. If it were wrong, MILES could fail to start, or the owner could follow the guide and find the calendar still "not set up". Reverting the PR would put either right: nothing is stored, sent or migrated.
- Design decisions: low. Nothing reads the two settings yet, so MILES behaves the same with or without them (§3).
- Considered higher: high, because these are credentials. It doesn't apply: no code uses, sends or logs them, they stay in the gitignored `.env`, and tests show that neither value appears when the settings are printed or a start fails.
- Criteria resting only on testing-table rows: 5, 6

## 2. What was built

### 2.1 A place for the iCloud sign-in details

MILES will later read the owner's personal calendar from iCloud, which needs an Apple ID email and an app-specific password. Until now MILES had nowhere to put them. It now accepts both, as `MILES_ICLOUD_USERNAME` and `MILES_ICLOUD_APP_PASSWORD`, from `.env` or the environment.

Both are optional. Left out, blank or only spaces, a value counts as "not set", so copying `.env.example` unchanged can't look like a half-finished setup. This reuses the rule the Claude API key already had. Anything else is kept exactly as typed.

Both are held as secrets: printing the settings shows asterisks, and a failed start names the bad setting without repeating its value. The email is treated this way too, because it is personal data. The code is in `src/miles/config.py`.

### 2.2 A setup guide that works

The guide told the owner to use `ICLOUD_USERNAME` and `ICLOUD_APP_PASSWORD`. MILES only recognises names starting with `MILES_` and skips others silently, so following the guide would have had no effect and given no hint why. The guide (`docs/setup/calendar-credentials.md`) now has the right names, and a new step 4 says to restart MILES after a change and that unknown names are ignored without a warning. Its status is still "deferred".

`.env.example` has both names ready to fill in, so no name is typed by hand. `README.md` and `docs/architecture.md` now list nine settings.

### 2.3 Built vs. planned

No divergence. Everything in the plan was built, with no extra setting and no change to `src/miles/cli.py`. Deciding whether iCloud is "set up" is T7, and the calendar code comes later.

## 3. Design decisions

None that change how MILES works for the owner: the settings have no effect until later tasks read them.

## 4. Technical notes

- **One blank-value rule for three secrets.** The Claude key's validator now also covers the iCloud fields. A mistake in it could make MILES treat a real Claude key as missing, so the tests run the blank and "kept as typed" cases on all three.
- **The validator's name is now narrower than its job.** It is still `_blank_key_is_no_key`, though it also covers a username and password. The plan keeps it because the epic scope and later tasks cite that name. The reviewer noted this as non-blocking.
- **No format check, and no "both or neither" rule.** A mistyped email or password, or only one of the two, is accepted silently for now. T7 will report a missing one, and the calendar provider a wrong one.
- **Planner's additions beyond the issue's list** (`ASSUMED:` in the plan): the `README.md` update, because it stated the old count, and the guide's sentence about ignored names.
- **PR #74 (`planning/session-2`) edits the same guide lines.** A trial merge on 2026-12-18 merged the guide cleanly. That branch does conflict in `plan/epics/issue-5-calendar/scope.md`, a file this PR doesn't change.

## 5. To check before merging

Nothing needs a human check. No row in §7 is `human`.

## 6. Proposed doc changes

For Finish & Cleanup, in `docs/TESTING_AND_EVALUATION.md` section 2 "Manual Settings and Test Isolation Testing":

1. In the intro, after "and the Claude settings (issue #87)", add "and the iCloud settings (PR #204, issue #155)".
2. Add rows 1 to 4 of §7 to its table, without the number and Verified columns. They sit alongside the existing rows and replace none. Rows 5 and 6 check this PR's doc edits once and needn't be kept.

`README.md`, `docs/architecture.md`, `docs/setup/calendar-credentials.md` and `.env.example` are already updated on this branch.

## 7. Manual testing for this branch

Run in Git Bash from the worktree root after `npm run setup`, with no `MILES_*` variables set. All values are invented. The rows use a temporary settings file, so they never read or write `.env`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | iCloud settings: both are read exactly from a settings file | `printf 'MILES_ICLOUD_USERNAME=someone@example.invalid\nMILES_ICLOUD_APP_PASSWORD=abcd-efgh-ijkl-mnop\n' > "$TEMP/miles-155.env"; uv run python -c "import sys; from pathlib import Path; from miles.config import load_settings as l; s=l(Path(sys.argv[1])); print(s.icloud_username.get_secret_value(), s.icloud_app_password.get_secret_value())" "$TEMP/miles-155.env"; rm "$TEMP/miles-155.env"` | Prints exactly `someone@example.invalid abcd-efgh-ijkl-mnop` | cli | ✅ auto: printed exactly `someone@example.invalid abcd-efgh-ijkl-mnop` |
| 2 | iCloud settings: printing the settings shows neither value | `MILES_ICLOUD_USERNAME=someone@example.invalid MILES_ICLOUD_APP_PASSWORD=abcd-efgh-ijkl-mnop uv run python -c "from miles.config import load_settings as l; print(l(None))"` | Output contains `icloud_username=SecretStr('**********')` and `icloud_app_password=SecretStr('**********')`. It contains neither `someone@example.invalid` nor `abcd-efgh-ijkl-mnop` | cli | ✅ auto: both fields shown as `SecretStr('**********')`, neither value in the output |
| 3 | iCloud settings: not set, and blank or whitespace-only, all count as not set | Run `uv run python -c "from miles.config import load_settings as l; s=l(None); print(s.icloud_username, s.icloud_app_password)"`. Then run the same command with `MILES_ICLOUD_USERNAME= MILES_ICLOUD_APP_PASSWORD="   "` in front | Both runs print exactly `None None`, no error | cli | ✅ auto: both runs printed `None None`, exit 0 |
| 4 | iCloud settings: a start stopped by another bad setting shows neither value | `MILES_DB_PATH="$TEMP/miles-155/m.db" MILES_PRIVATE_DIR="$TEMP/miles-155/private" MILES_ICLOUD_USERNAME=someone@example.invalid MILES_ICLOUD_APP_PASSWORD=abcd-efgh-ijkl-mnop MILES_AI_MONTHLY_CAP_NZD=0 uv run miles serve; echo "exit=$?"` | `MILES could not start: MILES_AI_MONTHLY_CAP_NZD: Input should be greater than 0`, then `Fix it in .env or in the environment.`, then `exit=1`. Neither iCloud value appears | cli | ✅ auto: both expected lines, then `exit=1`; neither iCloud value shown |
| 5 | The setup guide has the names MILES reads, the restart step, and is still deferred | `grep -n "ICLOUD_" docs/setup/calendar-credentials.md; grep -c "restart MILES after adding or changing these lines" docs/setup/calendar-credentials.md; grep -c "Status: deferred" docs/setup/calendar-credentials.md` | Four lines, every one with `MILES_ICLOUD_USERNAME` or `MILES_ICLOUD_APP_PASSWORD` (two of each). Then `1`, then `1` | cli | ✅ auto: four lines (11, 12, 30, 31), two of each name, then `1`, `1` |
| 6 | `.env.example` points to the guide, and the docs give nine settings | `grep -B1 "^MILES_ICLOUD_" .env.example; grep -c "It has nine keys" README.md; grep -c "Nine exist" docs/architecture.md; grep -c "MILES_ICLOUD_USERNAME" README.md docs/architecture.md; grep -c "MILES_ICLOUD_APP_PASSWORD" README.md docs/architecture.md` | `MILES_ICLOUD_USERNAME=` and `MILES_ICLOUD_APP_PASSWORD=`, both empty, each under one comment line naming `docs/setup/calendar-credentials.md`. Then `1`, `1`, and four lines each ending in `:1` | cli | ✅ auto: both names empty, each under a comment naming the guide; then `1`, `1` and four `:1` lines |

### Verification run
- Commit: 3c2ecef · Date: 2026-12-18 · Result: PASS
- ✅ 6 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- The UI dev server was not started: every row is `cli` and none uses it.

## 8. Recommendation

**Ready to merge?** Yes, once Verify has passed rows 1 to 6 and the deeper review that med requires is done. Review approved it in one round, and CI passed on `47902f0`.

**Suggested further changes?** None.
