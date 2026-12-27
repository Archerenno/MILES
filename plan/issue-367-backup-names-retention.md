# Issue #367: Backup file names, set id and the retention rule

## Source
Issue #367 (task T5 of epic #40). [Scope](epics/issue-40-encrypted-backups-restore/scope.md): §3.4 (file name), §3.6, §4 (reliability), risks 16, 19, 21, 47, 48.

## Acceptance criteria
1. Names are `miles-<set id>-<YYYYMMDDTHHMMSSZ>.milesbackup`; making and parsing them round-trips, and anything else is not a match.
2. The set id is eight random hex characters in `<private_dir>/backup-set-id`, created only when asked for and reused afterwards. A malformed file gives a defined result, never another set's id.
3. Listing returns only this set's final-named regular files, newest first, and never opens them.
4. The retention rule is pure and follows scope §3.6: newest file of each of the latest N UTC days, ISO weeks and months that have a backup. The file just written is always kept.
5. Tests cover gaps, several backups a day, year and ISO-week edges, zero weekly or monthly counts, and a clock set back.
6. Pruning deletes only full-name matches of this set, no links, and carries on past a file it can't delete. Files of another set, `.partial` files and unrelated files survive.

Added from the issue's constraints:

7. Reading the set id never creates it.
8. "The folder can't be listed" is distinct from "no backups".
9. A second backup in the same second is a defined failure, never a silent overwrite.

## Approach
- `src/miles/backup/retention.py`: the pure rule (names, counts and the just-written name in; names to delete out). No file access, so it can't delete anything.
- `src/miles/backup/names.py`: making and parsing a name, shared by the two below.
- `src/miles/backup/files.py`: set id, listing, the no-overwrite rename and pruning.
- `src/miles/backup/errors.py`: codes `set_id_invalid`, `destination_unreadable`, `name_taken`.
- Listing uses `os.scandir` and checks the name before the file type, so no file is opened and online-only files stay online (risk 16).
- T6 gives a verified `.partial` file its final name through `give_final_name`, in place of the `os.replace` in scope §3.5 step 6, because `os.replace` overwrites silently.
- The caller runs `check_private_dir` before asking for the set id, as scope §3.5 step 1 does.

## Assumptions
- ASSUMED: A set id file that is malformed, unreadable or unwritable fails with `set_id_invalid` and is left as it is (because replacing it would silently start a new set; the owner can delete it to do that).
- ASSUMED: Surrounding whitespace in the set id file is ignored, and upper-case hex is malformed (because an editor may add a newline, and names are matched exactly).
- ASSUMED: `give_final_name` checks that the name is free and then renames. Windows also refuses an existing target in the rename itself; elsewhere two processes would have to hit the same second between the two steps (because MILES runs one backup at a time, and hard links are not available on every filesystem).
- ASSUMED: If the folder can't be listed while pruning, nothing is deleted and no error is raised (because pruning follows an accepted backup, which it must not turn into a failure).
- ASSUMED: The retention rule never names a file it can't parse, and refuses negative counts (because a mistake here deletes backups).
