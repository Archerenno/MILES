# PR #399: Backup file names, set id and the retention rule

Issue #367 (task T5 of epic #40).

## 1. Criticality
Criticality: med
Rated: a38046a5aecbd584b370fb879ff13b6eb7234183

- Technical risk: med. This is the code that will choose which real backups to delete, and a deleted backup doesn't come back when a PR is reverted. But nothing calls it yet, so merging deletes, lists or writes no real file, and reverting puts everything right. It is new feature work inside one package, with every criterion covered by automated tests, and it passed review in one round.
- Design decisions: low. The owner sees no change, because no backup is made yet (§3).
- Considered higher: high, for deleting real data. It doesn't apply while no code path reaches the deletion. It should be considered again for the PR that first lets the app make real backups (after T6).
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Knowing whose backup a file is
The backup folder may be a cloud folder that a second PC, or a developer's copy of MILES, also writes to. Without a way to tell the files apart, one installation could delete another's backups. So each installation gets a random eight-character set id, kept in `backup-set-id` in the private folder, and every backup carries it in its name with the UTC time it was made. The id is made only when a backup asks for it, so just looking (as `miles backup verify` will do) writes nothing. If the file is damaged, MILES stops with `set_id_invalid` and leaves it alone, because quietly making a new id would abandon the old backups (`names.py`, `files.py`).

### 2.2 Listing backups
MILES needs to see which backups exist without opening them, because opening an online-only OneDrive file downloads it. The listing goes by the exact name and set id, and skips links, folders, unfinished `.partial` files and everything else. A folder that can't be read gives `destination_unreadable`, so it never looks like "no backups yet" (`list_backups`).

### 2.3 Deciding what to delete
Old backups have to go, or the folder grows forever. The rule keeps the newest backup of each of the latest days, ISO weeks and months that have one, using the three keep counts, and always the backup just made. Days without a backup use no place, so a holiday doesn't cost old backups. The rule only takes names and returns names. It can't touch a file, which makes it possible to test every date edge directly (`retention.py`). A separate step deletes what the rule names, and carries on if a file is locked (`prune_backups`).

### 2.4 Never overwriting a backup
Two backups in the same second would share a name. The step that gives a finished file its final name refuses a name that is taken (`name_taken`) and keeps both files (`give_final_name`).

### 2.5 Compared with the plan
Built as planned, with no divergence. The plan itself departs from the epic's scope in one place: §3.5 step 6 of the scope names `os.replace`, which overwrites silently, so T6 should use `give_final_name` instead.

## 3. Design decisions
None that the owner experiences yet. The retention rule and the set id come from the epic's scope (§3.6) and the issue. The planner's own choices only fill in details:

- A set id file that is malformed, unreadable or can't be written is an error and is left as it is. The alternative, replacing it, would silently start a new set. The owner can delete the file to do that on purpose.
- Spaces and line ends around the id are ignored. Upper-case letters are refused, because names are matched exactly.
- If the folder can't be listed while pruning, nothing is deleted and no error is raised, so a good backup isn't reported as failed.
- The rule never names a file it can't parse, and refuses negative counts.

## 4. Technical notes

### 4.1 Risks
- **Wrong deletions.** A mistake in the rule would cost the owner old backups once T6 and the app use it. The protections are the exact name match, the set id, always keeping the newest file, and tests for gaps, year and week edges and a clock set back.
- **Future-dated backups crowd out new ones.** I ran the rule on seven files dated a year ahead with counts 7, 4 and 6. Each new daily backup then deleted the previous day's. This follows the scope's rule, which only covers a clock set back. The owner would have one recent backup and the older monthly ones until the wrongly dated files are deleted or their date passes.
- **Same-second rename.** On Linux and macOS, the check for a free name and the rename are two steps, so two processes would have to hit the same second between them to overwrite a file. Windows refuses in the rename itself.

### 4.2 Gotchas
- `set_id_invalid` also covers a failed write, such as a full disk.
- A lost `backup-set-id` starts a new set, and the old set's files are never deleted automatically. That is the safe direction, but the folder grows.
- `give_final_name` leaves the `.partial` file in place when it refuses. T6 has to clean it up.

## 5. Check before deciding to merge
- Is it acceptable that future-dated backups use up the keep counts (§4.1)? It affects nothing until backups run, and is in `docs/TODO.md` for the owner to confirm.
- Not checked on Windows or on a real OneDrive folder. By design nothing is opened, and a test pins that, but that an online-only file is listed and not downloaded was not tried. This can wait until before the first real backup.
- The full `npm run check` passed before a final change that only touched tests. After it, lint, format and the backup tests passed locally, and the reviewer saw both CI jobs pass.

## 6. Docs updated
- `docs/manual-tests/backup-files.md` (new) and `docs/TESTING_AND_EVALUATION.md` §66: the testing rows.
- `docs/architecture.md`, "Where code goes": where naming, listing and deleting live.
- `docs/backup-format.md`: what a backup file is called.
- `docs/TODO.md`: the notes for T6 and the setup guide, the future-date question and the Windows check.

## 7. Manual testing for this branch

Run the setup script at the top of [`docs/manual-tests/backup-files.md`](../manual-tests/backup-files.md) first. It creates `$W/check.py`, which works on invented files in a temporary folder.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A name round-trips, and near misses are not a match | `uv run python "$W/check.py" names` | `miles-0a1b2c3d-20300102T030405Z.milesbackup`, `2030-01-02T03:04:05+00:00`, then `None` three times | cli | ✅ auto: printed the name, `2030-01-02T03:04:05+00:00`, then `None` three times |
| 2 | The set id is made only when asked for, reused, and a malformed file is refused and left alone | `uv run python "$W/check.py" setid` | `None False`, `8 True`, `set_id_invalid not an id` | cli | ✅ auto: `None False`, `8 True`, `set_id_invalid not an id` |
| 3 | Listing gives this set's finished backups, newest first, and tells an empty folder from one it can't list | `uv run python "$W/check.py" listing` | `[] destination_unreadable`, then `['20300503', '20300502', '20300501']` | cli | ✅ auto: `[] destination_unreadable`, then `['20300503', '20300502', '20300501']` |
| 4 | Pruning 120 daily backups with counts 7, 4 and 6 keeps the right ones and spares every other file | `uv run python "$W/check.py" prune` | `20300430 20300429 20300428 20300427 20300426 20300425 20300424 20300421 20300414 20300331 20300228 20300131`, then `True` | cli | ✅ auto: the expected 12 dates from `20300430` to `20300131`, then `True` |
| 5 | The backup just made is kept when the clock went back | `uv run python "$W/check.py" clock` | `True [False, True, True]` | cli | ✅ auto: `True [False, True, True]` |
| 6 | A second backup in the same second never overwrites the first | `uv run python "$W/check.py" same` | `name_taken b'invented' True` | cli | ✅ auto: `name_taken b'invented' True` |
| 7 | The automated cases pass, including links, a file that can't be deleted, week and year edges and opening no file | `uv run pytest -q tests/test_backup_files.py tests/test_backup_retention.py` | Every test passes | cli | ✅ auto: 70 passed, 0 failed (1 dependency deprecation warning) |

### Verification run
- Commit: 427b4e6 · Date: 2026-12-27 · Result: PASS
- ✅ 7 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- Run on Windows with Git Bash, on invented files in a temporary folder. A real OneDrive folder was not tried.

## 8. Ready to merge?
Yes. No further changes are suggested on this branch. The future-date question (§5) can be settled before the app first makes backups.

## Cloud handoff
Issue: #367
PR: #399
Branch: feat/issue-367-backup-names-retention
Base: main
Plan: plan/issue-367-backup-names-retention.md
Reviewed: e36b2652756f0ac81876d75856cd9e793c228371
Needs Verify: none
