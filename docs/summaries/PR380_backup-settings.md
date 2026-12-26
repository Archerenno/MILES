# PR #380: Backup settings: destination, passphrase and keep counts

Issue #364, task T2 of epic #40. Plan: [`plan/issue-364-backup-settings.md`](../../plan/issue-364-backup-settings.md).

## 1. Criticality
Criticality: med

- Technical risk: med. One acceptance criterion, the warning and invented examples in `.env.example`, has no automated test for its wording (row 7). Otherwise the risk is low: the settings are optional or have defaults, nothing uses them yet, and no data is written. Reverting the PR would put everything right.
- Design decisions: low. Users experience no change yet (§3).
- Considered higher: high, because this adds a new secret. It didn't apply: the passphrase uses the same hidden type as the existing secrets, tests check that it stays out of printed settings and errors, and nothing sends or stores it.
- Criteria resting only on testing-table rows: 7

## 2. What was built

### 2.1 Somewhere to say where backups go and how they are locked

MILES will need a folder to put encrypted backups in and a passphrase to encrypt them with. Both can now be given in `.env`, as `MILES_BACKUP_DIR` and `MILES_BACKUP_PASSPHRASE`. Both are unset by default, and an empty or blank line counts as unset. MILES never guesses the folder from the computer's OneDrive setting, so backups can't go to a cloud folder the owner didn't choose.

### 2.2 How many backups to keep

Three counts say how many daily, weekly and monthly backups to keep: 7, 4 and 6 by default. Daily must be at least 1, and the others can be 0. A lower value stops MILES at the start with a message that names the setting, as other bad settings do.

### 2.3 One answer to "are backups on?"

Later tasks all need to know whether backups are set up. `Settings.backup_setup` answers once for all of them: on when folder and passphrase are both set, off when neither is, and incomplete when only one is. Incomplete is separate so that MILES can later point out a half-finished setup.

### 2.4 Compared with the plan

Built as planned. One addition: `tests/test_ai_context.py`, which checks that no setting reaches a Claude request, now uses distinctive keep counts, because single digits such as 7 also occur in ordinary prompt text.

## 3. Design decisions

None that users experience yet. The rules above come from the issue and the epic's scope.

## 4. Technical notes

- **A relative folder is accepted and left as it is.** Other relative paths are resolved against the repo root. Doing that here could put backups inside the repo. The backup run (#368) will refuse a relative folder, and MILES still starts.
- **Quotes can damage a Windows path.** `"C:\new\backups"` in double quotes is read as a different path, because `\n` and `\b` become special characters. Backups would then report a missing folder. The unquoted example is read correctly.
- **`${...}` is expanded in `.env`, even inside single quotes.** A passphrase containing it would differ from the one in the password manager, and backups made with it couldn't be restored with the saved one. `.env.example` warns about this.
- **The blank-value check was renamed** to `_blank_is_unset`, because it now covers five settings. The ML-07 scope still cites the old name.

## 5. Check before merging

- **The settings do nothing yet, but `.env.example` says backups are on when both are set.** Someone who fills them in now gets no backups. `docs/setup/local-setup.md` now says so, and `docs/TODO.md` says when to remove that sentence.
- **ASSUMED:** the keep counts have no upper limit, because neither the issue nor the scope gives one.
- **ASSUMED:** the two settings lists were updated by the implementation rather than at this stage, because the issue names both files.

## 6. Docs updated

- `docs/TODO.md`: removed the finished rename item, and added an "Encrypted backups (ML-21)" section with three follow-ups.
- `docs/setup/local-setup.md`: added the advice on quotes and that backups aren't made yet. The implementation had added the five keys here and in `docs/architecture.md`.
- `docs/TESTING_AND_EVALUATION.md`: added the rows below to section 2.

## 7. Manual testing for this branch

Run in Git Bash from the worktree root after `npm run setup`, with no `.env` and no `MILES_*` variables set. If `TEMP` isn't set, run `export TEMP=/tmp` first. A `warning:` line from uv can be ignored.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Backup settings: off by default with a cloud folder present, and blank values count as not set | Run `OneDrive=/tmp/invented-cloud uv run python -c "from miles.config import load_settings as l; s=l(None); print(s.backup_dir, s.backup_passphrase, s.backup_setup, s.backup_keep_daily, s.backup_keep_weekly, s.backup_keep_monthly)"`. Then run it again with `MILES_BACKUP_DIR="  " MILES_BACKUP_PASSPHRASE="  "` in front | Both runs print exactly `None None off 7 4 6` | cli | pending |
| 2 | Backup settings: an unquoted Windows path and the passphrase are read exactly from a settings file | `printf 'MILES_BACKUP_DIR=C:\\new\\backups\nMILES_BACKUP_PASSPHRASE=invented-example-do-not-use\n' > "$TEMP/miles-364.env"; uv run python -c "import sys; from pathlib import Path; from miles.config import load_settings as l; s=l(Path(sys.argv[1])); print(s.backup_dir, s.backup_passphrase.get_secret_value(), s.backup_setup)" "$TEMP/miles-364.env"; rm "$TEMP/miles-364.env"` | Prints exactly `C:\new\backups invented-example-do-not-use on` | cli | pending |
| 3 | Backup settings: only one of folder and passphrase is incomplete | `C='from miles.config import load_settings as l; print(l(None).backup_setup)'; MILES_BACKUP_DIR=backups uv run python -c "$C"; MILES_BACKUP_PASSPHRASE=invented uv run python -c "$C"; MILES_BACKUP_DIR=backups MILES_BACKUP_PASSPHRASE=invented uv run python -c "$C"` | Prints `incomplete`, `incomplete`, `on` | cli | pending |
| 4 | Backup settings: printing the settings never shows the passphrase, and a relative folder stays relative | `MILES_BACKUP_DIR=backups MILES_BACKUP_PASSPHRASE=invented-example-do-not-use uv run python -c "from miles.config import load_settings as l; print(l(None))"` | Output contains `backup_passphrase=SecretStr('**********')` and `Path('backups')`. It doesn't contain `invented-example-do-not-use` | cli | pending |
| 5 | Backup settings: a keep count below its minimum stops the start, and the passphrase isn't shown | `for v in DAILY=0 WEEKLY=-1 MONTHLY=-1; do env MILES_DB_PATH="$TEMP/miles-364/m.db" MILES_PRIVATE_DIR="$TEMP/miles-364/private" MILES_BACKUP_PASSPHRASE=invented-example-do-not-use "MILES_BACKUP_KEEP_$v" uv run miles serve; echo "exit=$?"; done; ls "$TEMP/miles-364"` | Three times: `MILES could not start: MILES_BACKUP_KEEP_DAILY: Input should be greater than or equal to 1` (then `_WEEKLY` and `_MONTHLY`, each with `0` as the limit), `Fix it in .env or in the environment.` and `exit=1`. `invented-example-do-not-use` doesn't appear. `ls` reports that the folder doesn't exist | cli | pending |
| 6 | Backup settings: a relative folder doesn't stop the start, and isn't created | `W="$TEMP/miles-364"; mkdir -p "$W"; MILES_DB_PATH="$W/m.db" MILES_PRIVATE_DIR="$W/private" MILES_PORT=8794 MILES_BACKUP_DIR=relative-backups MILES_BACKUP_PASSPHRASE=invented uv run miles serve > "$W/serve.log" 2>&1 & P=$!; for i in $(seq 60); do curl -s -o /dev/null http://127.0.0.1:8794/api/health && break; sleep 0.5; done; curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8794/api/health; kill $P; sleep 2; ls -d relative-backups; rm -rf "$TEMP/miles-364"` | `200`, then `ls` reports that `relative-backups` doesn't exist. A shell message about the ended job is fine | cli | pending |
| 7 | Backup settings: `.env.example` warns about the passphrase, with invented examples | `grep -n -A7 "Encrypted backups are on" .env.example` | Eight lines. They include `# A backup can't be restored without this passphrase: keep it in your password manager.` and a warning about quotes, `#`, `${...}` and spaces. The two examples are `C:\Users\example\CloudFolder\miles-backups` and `invented-example-do-not-use`. `MILES_BACKUP_DIR=` and `MILES_BACKUP_PASSPHRASE=` are empty | cli | pending |

### Verification run

- Skipped (this is a cloud session with no browser; `/autoship-land 364 --verify` runs these rows on the laptop, but none of them is required before merging)

## 8. Ready to merge?

Yes. Review approved it in the first round, and the thorough review approved it and confirmed the `.env.example` criterion behind row 7. Running the rows above on the laptop is optional. No further changes suggested.

## Cloud handoff
Issue: #364
PR: #380
Branch: feat/issue-364-backup-settings
Base: main
Plan: plan/issue-364-backup-settings.md
Reviewed: abdf71322a832d15cdc27d86e4a09e6b9b0e1efd
Needs Verify: none
