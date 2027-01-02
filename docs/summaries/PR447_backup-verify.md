# PR #447: `miles backup verify`

Issue #371, task T9 of epic #40. Plan: `plan/issue-371-backup-verify.md`. One review round, approved first time.

## 1. Criticality
Criticality: med
Rated: 972bd40316881760cc6068aea4d92dca7d6bcbd0

- Technical risk: med. The command writes unencrypted copies of the owner's data into a temporary folder and must always remove them. It also adds the clean-up that later tasks will use while a command may be running. If this is wrong, plain copies could linger in the private folder (§4.1), or a check could fail or give wrong advice. It touches several modules, and nothing has been run on Windows, where the owner uses it (§4.2). Reverting the PR would put things right: it changes no stored data, the live database is never opened, and at worst a leftover folder has to be deleted by hand.
- Design decisions: med. The owner gets a new command to prove that a passphrase works (§3.1). It is an extra, occasional step beside the main use of MILES.
- Considered higher: high on both axes. Technical: leftover plain files would survive a revert, but they stay inside the private folder, which already holds the same kind of data unencrypted, so nothing reaches a new place. Design: backups as a working feature would be a major new piece, but MILES still makes none, and this only checks a file.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Proving a backup can be opened
An encrypted backup is worthless if the passphrase kept in the password manager is wrong, and nobody finds that out until the day it is needed. `uv run miles backup verify` does a full test restore: it decrypts the backup into a temporary folder, compares every file with the recorded list, checks the database and removes the folder. The live data isn't touched. The checking itself is the routine from PR #407. The command is in `src/miles/cli.py`.

Without a file it takes this install's newest backup from `MILES_BACKUP_DIR`. With a path it checks that file, also on a computer that has never made a backup. It creates no backup identity, database or backup folder.

### 2.2 Handling the passphrase
The passphrase comes from `MILES_BACKUP_PASSPHRASE`, or from a prompt that shows nothing. `--ask-passphrase` always asks. A passphrase typed by mistake as an argument is refused with a fixed message that doesn't repeat it. The file is found before the prompt, so the owner never types a long passphrase only to hear that there is no backup.

### 2.3 Messages that say what to do
Each kind of failure has its own fixed sentence. A wrong passphrase points to the password manager, and a damaged file points to another backup and says another passphrase won't help. No message shows a setting's value or an error's own text. Every failure exits with 1.

### 2.4 Sharing the work folder safely
All plain data of a backup belongs in `backup-work/` in the private folder. MILES will empty that folder at start and at each backup run, and the owner may run this command at the same moment. Without rules, one would delete the other's files. Each command now has a folder of its own and holds a lock while it runs. The clean-up skips the folders of running commands and removes everything else, including what a killed command left. The lock ends with its process, so a crash can't leave it stuck. This is in `src/miles/backup/workfolder.py`.

### 2.5 Compared with the plan
Built as planned. The backup run and the app's start don't exist or don't clean up yet, so their side of the sharing is provided and tested, but not called (§4.1).

## 3. Design decisions

### 3.1 The owner can test-restore a backup
Before, there was no way to check a backup or a passphrase. Now one command does, also while MILES is open. The issue chose this. It touches backups, a safety net beside the core of MILES.

### 3.2 A good check says what it didn't prove
With the passphrase from settings, a good result adds that the copy in the password manager is still unproved and names `--ask-passphrase`. The setup guide uses that option. The planner chose this (`ASSUMED:`), because proving that copy is the point of the command.

### 3.3 No guessing between installs
If this install has no backup identity, the command says so and asks for a file. It doesn't pick another install's backup. The planner chose this (`ASSUMED:`).

### 3.4 What counts as a failure
The planner chose three cases (`ASSUMED:`):
- Ctrl+C exits with 1, because a stopped check proved nothing.
- If plain files can't be removed, the command says so and exits with 1, even when the backup is good.
- Where typing can't be hidden, the command refuses instead of reading the passphrase visibly.

## 4. Technical notes and risks

1. **A killed check leaves plain files for a while.** Closing the terminal by force or a power cut skips the removal. The files stay in the private folder until the next `verify`. T6 and T7 must call `clear_work_folder`, which will also remove them. That was an `ASSUMED:` of the planner, and it's in `docs/TODO.md`.
2. **Nothing has been run on Windows.** This covers the hidden prompt, the lock between processes, long paths and the clean-up of junctions. If one is wrong, the owner would see a failed check or a message about files left behind. CI is Linux only.
3. **Long paths.** Staging makes paths longer, which could pass Windows' limit and fail every check. Unpacking and removal now use the form of path that has no such limit. The final moves of restore (T10) still need it.
4. **An emoji in a typed passphrase** would probably stop the check on Windows with `unexpected error (ValueError)`. This comes from reading the code only.
5. **A second Ctrl+C while Python is closing** can end the command with another failure status or a traceback. No plain files stay.
6. **An unknown option before the word `backup`,** as in `miles --passphrase X backup verify`, still gets the standard error, which repeats `X` (confirmed in review). No such option exists.
7. There is no new package, setting, table or route. `destination_unsafe` is a new failure code, for a backup folder that isn't a full path.

## 5. What to check before merging
1. Run row 13 of §7 on the Windows PC: the hidden prompt and Ctrl+C.
2. Rows 6 to 11 matter most on Windows (§4.2). Verify was skipped here and runs later on the laptop. While this table was written, rows 1 to 12 gave the expected output on Linux.
3. Confirm the choices in §3.2 to §3.4.

## 6. Docs updated
- `docs/setup/backups.md` (new) and `docs/setup/local-setup.md`: the owner's steps, written by the implementation.
- `docs/architecture.md`: the work folder's rules (by the implementation) and the command in the command list.
- `docs/conventions/backend.md`: rules for commands under `miles backup`.
- `docs/TODO.md`: long paths, the backup settings and the advice for a wrong passphrase brought up to date; the Windows run, the clean-up for T6 and T7, and the emoji case added.
- `docs/manual-tests/backup-verify.md` (new) and `docs/TESTING_AND_EVALUATION.md` §71: the script and rows of §7.
- `docs/manual-tests/backup-restore-check.md`: no longer says that nothing uses the check.

## 7. Manual testing for this branch
First run the setup block in `docs/manual-tests/backup-verify.md`, in Git Bash or any bash shell from the worktree root. Run the rows in order in the same window.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The newest backup is checked with the passphrase from the setting, and no plain files stay | `uv run miles backup verify; echo "exit $?"; uv run python "$W/check.py" left` | `Checking the backup. A large one takes a while.`, then `The backup is good: ` with a file name and `made 2031-06-03 03:00 UTC.`, a line ending in `Your data was not touched.`, a line starting `This used MILES_BACKUP_PASSPHRASE.`, `exit 0`, and `work folder: commands.lock` | cli | ✅ auto: good result for the 2031-06-03 03:00 UTC backup, setting line shown, exit 0, only commands.lock |
| 2 | A wrong passphrase and a damaged file get different advice | `MILES_BACKUP_PASSPHRASE=other-invented uv run miles backup verify; echo "exit $?"; uv run miles backup verify "$W/damaged.milesbackup"; echo "exit $?"` | First `MILES could not check the backup: the passphrase doesn't open this backup.` with advice to compare it with the password manager, and a line naming `--ask-passphrase`. Then `MILES could not check the backup: the file is damaged or cut off` and `Another passphrase won't help.` `exit 1` both times. Neither `other-invented` nor `invented-marker-words` is shown | cli | ✅ auto: passphrase advice then damaged-file advice, exit 1 both, neither marker shown |
| 3 | Files that aren't usable are refused in plain words | `uv run miles backup verify "$W/other.txt"; echo "exit $?"; uv run miles backup verify "$W/absent.milesbackup"; echo "exit $?"` | `this file is not a MILES backup.`, then `the backup file or folder is missing or can't be read.` with advice. Each starts with `MILES could not check the backup:` and ends with `exit 1` | cli | ✅ auto: both fixed messages with the prefix, exit 1 both |
| 4 | A missing set id or an unusable backup folder is reported, and nothing is created | `mv "$W/private/backup-set-id" "$W/id"; uv run miles backup verify; ls "$W/private/backup-set-id"; mv "$W/id" "$W/private/backup-set-id"; MILES_BACKUP_DIR=relative-pr447 uv run miles backup verify; ls relative-pr447` | `this install has made no backup yet (it has no backup-set-id).` with advice to give the file's path, and `ls` finds no such file. Then `MILES_BACKUP_DIR must be a full path.`, without `relative-pr447` in that message, and `ls` finds no such folder | cli | ✅ auto: both messages shown, neither path created, relative value not repeated |
| 5 | A passphrase typed as an argument is refused and not repeated, and other commands still name a bad argument | `uv run miles backup verify --passphrase SECRETMARK; echo "exit $?"; uv run miles serve extra; echo "exit $?"` | First `invalid arguments. The passphrase is never one: MILES asks for it.` and `exit 2`, without `SECRETMARK`. Then `unrecognized arguments: extra` and `exit 2` | cli | ✅ auto: fixed refusal without SECRETMARK, then unrecognized arguments: extra, exit 2 both |
| 6 | A stopped check leaves no plain files | `uv run python "$W/check.py" stop` | `MILES could not check the backup: it was stopped, so nothing is proved.`, `exit code: 1`, `work folder: commands.lock` | cli | ✅ auto: stopped message, exit code 1, only commands.lock |
| 7 | A check, another running command, a backup run's files and a clean-up don't disturb each other | `uv run python "$W/check.py" beside` | `check: 0`, `both kept: True`, `run's folder cleared: True`, `command's folder kept: True`, `work folder: commands.lock` | cli | ✅ auto: check 0, both kept, run's folder cleared, command's folder kept, only commands.lock |
| 8 | What a killed check leaves is removed by the next one | `uv run python "$W/check.py" killed` | `left by the killed check: 1`, `next check: 0`, `work folder: commands.lock` | cli | ✅ auto: 1 folder left by the killed check, next check 0, only commands.lock |
| 9 | The command works while MILES is running | `uv run python "$W/check.py" serving` | `before: True`, `check: 0`, `after: True` | cli | ✅ auto: before True, check 0, after True |
| 10 | The clean-up removes a link (on Windows a junction) and not what it leads to | `uv run python "$W/check.py" link` | `work folder: commands.lock`, `target kept: True` | cli | ✅ auto: only commands.lock left, target kept (junction on Windows) |
| 11 | A private file with a long path is restored and removed. Only a run on Windows proves anything | `uv run python "$W/check.py" long` | `length: 250`, a line starting `The backup is good:`, `exit code: 0`, `work folder: commands.lock` | cli | ✅ auto: length 250, backup good, exit code 0, only commands.lock (Windows) |
| 12 | The automated cases pass | `uv run pytest -q tests/test_backup_verify.py tests/test_backup_workfolder.py tests/test_backup_restore.py tests/test_cli.py tests/test_one_click.py` | Every test passes. A few may be skipped | cli | ❌ auto: expected every test to pass, saw test_a_killed_commands_folder_is_removed fail on Windows ([clean-up], [command]: killed command's folder still there); 3 runs: 2, 1, 2 failed, 257-258 passed, 4 skipped |
| 13 | On the Windows PC, the prompt hides what is typed, and Ctrl+C at the prompt stops it | In Git Bash, after the setup block, run `cygpath -w "$W"` to get the folder. Open PowerShell in the worktree root and set the four variables from the block, for example `$env:MILES_BACKUP_DIR = "<folder>\cloud"`. Set `MILES_BACKUP_PASSPHRASE` to `wrong-on-purpose`. Run `uv run miles backup verify --ask-passphrase`, paste `invented-marker-words` and press Enter. Run it again and press Ctrl+C at the prompt, then `echo $LASTEXITCODE` | Nothing shows while pasting. The first run ends with `The backup is good` and without the `This used MILES_BACKUP_PASSPHRASE.` line. The second says `it was stopped, so nothing is proved.`, and the exit code is `1` | human | 👤 human |

### Verification run
- Commit: fac6435 · Date: 2027-01-02 · Result: FAILED
- ✅ 11 · ❌ 1 · 👤 1 (of which 0 were automatable rows that could not run)
- Row 12: `test_a_killed_commands_folder_is_removed` in `tests/test_backup_workfolder.py` fails intermittently on Windows. After the other process is killed, its `command-*` folder is still there. The first run failed both cases; two reruns failed one and both. Row 8, which kills a real check, passed.

## 8. Ready to merge? / Suggested further changes?
Ready to merge once the table has passed on the Windows PC (§5). No further changes are suggested on this branch. The follow-ups in §4 belong to later tasks of the epic.

## Cloud handoff
Issue: #371
PR: #447
Branch: feat/issue-371-backup-verify
Base: main
Plan: plan/issue-371-backup-verify.md
Reviewed: 81348ff08faf402dce43527f3d874cf7d23047f8
Needs Verify: none
