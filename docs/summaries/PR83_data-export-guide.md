# PR #83: The data-export guide and the import command's manual tests

Issue #60, task T8 of epic #4. Plan: `plan/issue-60-data-export-guide.md`. Review: declined once, approved in round 2. Documentation only; no code changes. All example values are invented.

## 1. Criticality
Criticality: med

- Technical risk: med. No code changes, so nothing in MILES can break. Two things lift it above low. The review needed two rounds: the first version would have led the owner to mix old and new exports without any warning (§2.2). And no automated test covers the acceptance criteria, because they are about documents. If a step in the guide is wrong, the owner could end up with incomplete or mixed exports. Reverting the PR corrects the page but not files already replaced. The notes and reminders themselves stay on the phone, so an export can be made again.
- Design decisions: low. Nothing in the app changes. The guide describes a command that already exists and adds working instructions around it (§3.1 to §3.3).
- Considered higher: high for technical risk, because the guide tells the owner to empty an iCloud Drive folder and to replace files in `private/`. It didn't apply: the guide has the owner check for the private copy before emptying the folder, and the Shortcuts only read from Notes and Reminders. What a bad redo could lose is an older snapshot, not the notes or reminders (§5, second point).
- Criteria resting only on testing-table rows: 1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 13, 14, 15, 16, 17, 18, 19

## 2. What was built

### 2.1 A guide for getting the old data out and importing it

The import command was merged in PR #78, but nothing explained how to produce the files it reads. The two iPhone Shortcuts were recorded only as a line in the master plan and a draft in git history.

`docs/setup/data-export.md` now covers the whole job, in the order the owner does it:

- **Notes and Reminders:** how to build each Shortcut, what its text must look like, and which folder the files go in.
- **Course checklist:** downloading each tab of the Google Sheet as CSV, keeping Google's file names.
- **Structured:** putting the export in an archive folder. MILES doesn't read it.
- **Running the import:** one command, what its summary lines mean, and what exit codes 0, 1 and 2 mean.
- **A later catch-up export (#51):** how to bring in newer data without overwriting the first import.

It also warns about the command's less obvious behaviour. The main one: if every notes or reminders file is unreadable, the old staging file is replaced by one with no records, so the original exports must be kept.

The guide says near the top that the two Shortcut recipes weren't tested on a phone.

### 2.2 Keeping old and new exports apart

The Shortcuts save numbered files and never overwrite. If one is run again while the old files are still in iCloud Drive, the new files land beside them. The import can't tell them apart, so old and new notes would be imported together. The first version of the guide missed this, and review round 1 declined it.

The guide now gives a fixed order: check that the previous files are in the private folder, only then empty the iCloud Drive folder, then run the Shortcut again. This order is in the catch-up section and in a "To redo this export" paragraph for Notes and for Reminders.

### 2.3 A permanent manual test for the import command

PR #78's manual rows were deleted with its summary at the merge. The automatic checks on GitHub run on Linux, while the owner uses Windows. Section 15 of `docs/TESTING_AND_EVALUATION.md` now holds nine rows that run the command on Windows with invented data in temporary folders. Six cover its normal behaviour, and three prove warnings that the guide gives.

### 2.4 Smaller changes

- `docs/TODO.md`: the reminder to reuse PR #78's rows is gone, because section 15 uses them. The "first real import" entry now points at the guide and keeps only the checks that matter for the first run.
- `docs/extract-package.md`: one sentence links to the guide.

### 2.5 Compared with the plan

Everything planned is there. Two things were added after review round 1:

- The catch-up list has six steps instead of four. The new ones are checking the previous files and emptying the iCloud Drive folders.
- The Notes and Reminders sections each have a "To redo this export" paragraph.

## 3. Design decisions

None of these changes the app. They decide how the owner handles the one-off import.

### 3.1 A catch-up export gets its own dated folder

- **Component:** the later catch-up import (#51), a one-off.
- **Before:** no document warned that running the plain command on new exports overwrites the first import's results.
- **After:** new files go in a folder such as `private/catch-up-2032-05-20/`, and the import runs on that folder. The first results stay as the baseline to compare against.
- **Who chose:** the epic's scope chose dated folders. The planner chose the example name (ASSUMED).

### 3.2 Redoing an export replaces the old files

- **Component:** the Notes and Reminders exports.
- **Before:** not described.
- **After:** a redo replaces the files in `private/notes/` or `private/reminders/`. The previous export isn't kept.
- **Alternative:** a dated folder for every redo. That is safer, but means more folders and a longer command.
- **Who chose:** the implementation, after review round 1.

### 3.3 The first-import steps live in the guide

- **Component:** project documentation.
- **Before:** the steps were in `docs/TODO.md`.
- **After:** they are in the guide, so they are written down once. The TODO entry goes away after the first import; the guide stays.
- **Who chose:** the planner (ASSUMED).

## 4. Technical notes

- **The recipes are the least certain part.** They follow the epic's scope and the usual names in Apple's Shortcuts app. If an action or variable has another name, the owner will notice while building the Shortcut. If the text layout is wrong, the import lists the files as skipped and returns exit code 1.
- **A mix of old and new files is hard to spot afterwards.** Mixed reminders can give an ambiguous-parent warning, but it doesn't say that two exports were mixed. Mixed notes give no warning. The guide's order of steps is the only protection.
- **Section number 15 may clash** with the open desktop window branch (#27). Whichever merges second renumbers its section.
- **Section 15 must always be run with `--private-dir`.** Without it, the command reads the checkout's own private folder. The section says so.

## 5. Anything the human should check

- **The two Shortcut recipes, on your phone.** Nobody has tried them. Compare them with the Shortcuts you actually used (row 20) and correct the page if they differ. This can be done after the merge.
- **Is replacing the old files right when you redo an export (§3.2)?** The guide has you check that the previous files are in the private folder, but not that the new export is complete before it replaces them. The reviewer suggested adding that check. It is optional and not included (§8).
- **The example values.** The review found only invented ones, but no agent may open your real data to compare. If a title, list name or course code in the guide looks familiar, say so before the merge, because the repo is public.
- **The catch-up folder name,** `private/catch-up-<date>/`. It is only an example, so another name works too.

## 6. Manual testing for this branch

### 6.1 Before the rows

The app doesn't need to be running. Run `npm run setup` first if the worktree has no `.venv` or `frontend/node_modules`. Run everything in one **Git Bash** shell on Windows, from the root of the feature worktree. A `VIRTUAL_ENV ... will be ignored` warning from uv doesn't matter.

All data is invented and goes into new temporary folders. **Never leave out `--private-dir`, and never point it at a real `private/` folder.**

Define these once per shell:

```bash
unset VIRTUAL_ENV
NEW() { D="$(mktemp -d)/exports"; uv run --frozen python tests/build_synthetic_exports.py "$D"; }
RUN() { uv run --frozen python -m miles.extract "$@"; echo "exit $?"; }
G=docs/setup/data-export.md
LINKS() { uv run --frozen python - "$@" <<'PY'
import re, sys
from pathlib import Path

def anchors(path):
    heads = re.findall(r"^#+ (.+)$", path.read_text(encoding="utf-8"), re.M)
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in heads}

bad = 0
for name in sys.argv[1:]:
    page = Path(name)
    links = re.findall(r"\]\(([^)\s]+)\)", page.read_text(encoding="utf-8"))
    for link in [x for x in links if "://" not in x]:
        file, _, anchor = link.partition("#")
        target = page.parent / file if file else page
        if not target.exists() or (anchor and anchor not in anchors(target)):
            bad += 1
            print("broken:", name, ascii(link))
print("broken links:", bad)
PY
}
```

- `NEW` makes a fresh set of invented exports and puts its folder in `$D`. It prints `wrote synthetic exports to <D>`. The expected outputs leave that line out.
- `RUN` runs the import command and prints its exit code.
- `LINKS` checks that every relative link in the given pages leads to an existing file and heading.
- `<D>` stands for that folder's Windows path, and `<repo>` for the worktree's.
- The rows don't depend on each other.

### 6.2 Rows

Rows 1 to 9 are the rows of section 15 in `docs/TESTING_AND_EVALUATION.md`, with the same commands.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The builder script makes a full set, and the command imports all of it | `NEW; RUN --private-dir "$D"; ls "$D"; ls "$D/staging"` | `notes: 10 files, 10 records, 0 skipped, 1 warning -> <D>\staging\notes.json (written)`, then `  encoding_repaired: 1`, `reminders: 5 files, 5 records, 0 skipped, 0 warnings -> <D>\staging\reminders.json (written)`, `checklist: 1 file, 2 courses, 13 items, 0 skipped, 0 warnings -> <D>\staging\checklist.json (written)`, `exit 0`. Then `notes`, `reminders`, `sheets`, `staging`, and `checklist.json`, `notes.json`, `reminders.json` | cli | ✅ auto: all three summary lines `(written)`, `exit 0`, both listings as expected |
| 2 | A second run changes nothing | `NEW; RUN --private-dir "$D" > /dev/null; cksum "$D/staging/"* > "$D/before"; RUN --private-dir "$D"; cksum "$D/staging/"* > "$D/after"; cmp "$D/before" "$D/after" && echo same` | The same summary as the first row, but all three sources end with `(unchanged)`. Then `exit 0` and `same` | cli | ✅ auto: all three sources `(unchanged)`, `exit 0`, `same` |
| 3 | Only the named sources run, in a fixed order and once each; the others' staging is left alone | `NEW; mkdir "$D/staging"; echo old > "$D/staging/reminders.json"; RUN --private-dir "$D" checklist notes checklist; ls "$D/staging"; cat "$D/staging/reminders.json"` | The `notes:` line with `  encoding_repaired: 1`, then one `checklist:` line, both `(written)`. No `reminders:` line. `exit 0`, then `checklist.json`, `notes.json`, `reminders.json`, and last `old` | cli | ✅ auto: one `notes:` and one `checklist:` line, no `reminders:` line, `exit 0`, `old` kept |
| 4 | A removed export is gone from staging after the next run | `NEW; RUN --private-dir "$D" notes; grep -c 'NotesExport-2.txt' "$D/staging/notes.json"; rm "$D/notes/NotesExport-2.txt"; RUN --private-dir "$D" notes; grep -c 'NotesExport-2.txt' "$D/staging/notes.json"` | First `10 files, 10 records`, `exit 0` and `1`. Then `notes: 9 files, 9 records, 0 skipped, 1 warning -> <D>\staging\notes.json (written)`, `  encoding_repaired: 1`, `exit 0` and `0` | cli | ✅ auto: 10 files then `1`; 9 files then `0`; `exit 0` both times |
| 5 | A missing or empty export folder fails only its own source and keeps its old staging | `NEW; mkdir "$D/staging"; echo old > "$D/staging/notes.json"; echo old > "$D/staging/reminders.json"; rm -r "$D/notes"; rm "$D/reminders/"*; RUN --private-dir "$D"; cat "$D/staging/notes.json" "$D/staging/reminders.json"` | `notes: FAILED input folder not found in <D>\notes`, `reminders: FAILED no input files in <D>\reminders`, the `checklist:` line of the first row with `(written)`, `exit 1`, `old`, `old` | cli | ✅ auto: both `FAILED` lines as expected, checklist `(written)`, `exit 1`, `old` twice |
| 6 | Files that can't be understood are left out, listed in staging, and give exit code 1 every time | `NEW; printf 'no title line\n' > "$D/notes/Odd.txt"; printf 'no layout\n' > "$D/reminders/Odd.txt"; RUN --private-dir "$D"; RUN --private-dir "$D"; grep -A5 '"skipped"' "$D/staging/notes.json"; grep -A5 '"skipped"' "$D/staging/reminders.json"` | Both runs: `notes: 11 files, 10 records, 1 skipped, 1 warning`, `  encoding_repaired: 1`, `reminders: 6 files, 5 records, 1 skipped, 0 warnings`, the `checklist:` line of the first row, and `exit 1`. The first run says `(written)`, the second `(unchanged)`. Then two `"skipped"` lists, each with `"file": "Odd.txt"`: the first with `"reason": "missing_header"`, the second with `"reason": "bad_layout"` | cli | ✅ auto: both runs `1 skipped` for notes and reminders and `exit 1`; `missing_header`, then `bad_layout` |
| 7 | If every file is skipped, good staging is replaced by an empty set (a known decision; the guide says to keep the exports) | `NEW; RUN --private-dir "$D" notes; rm "$D/notes/"*; printf 'no title line\n' > "$D/notes/Odd.txt"; RUN --private-dir "$D" notes; grep '"records"' "$D/staging/notes.json"` | The first run has `10 records` and `exit 0`. The second prints `notes: 1 file, 0 records, 1 skipped, 0 warnings -> <D>\staging\notes.json (written)` and `exit 1`. The last line is `  "records": [],` | cli | ✅ auto: 10 records with `exit 0`, then 0 records, 1 skipped with `exit 1`; `"records": [],` |
| 8 | A later export in its own folder leaves the first staging alone | `NEW; RUN --private-dir "$D" > /dev/null; cksum "$D/staging/"* > "$D/before"; C="$D/catch-up-2032-05-20"; mkdir "$C"; cp -r "$D/notes" "$D/reminders" "$C"; rm "$C/notes/NotesExport-2.txt"; RUN --private-dir "$C" notes reminders; cksum "$D/staging/"* > "$D/after"; cmp "$D/before" "$D/after" && echo same; ls "$C/staging"` | `notes: 9 files, 9 records, 0 skipped, 1 warning -> <D>\catch-up-2032-05-20\staging\notes.json (written)`, `  encoding_repaired: 1`, `reminders: 5 files, 5 records, 0 skipped, 0 warnings -> <D>\catch-up-2032-05-20\staging\reminders.json (written)`, `exit 0`, `same`. Then `notes.json`, `reminders.json` | cli | ✅ auto: 9 notes and 5 reminders written to the catch-up staging, `exit 0`, `same` |
| 9 | A folder inside the repo that git doesn't ignore is refused, and nothing is created | `for P in . data/exports; do RUN --private-dir "$P"; done; ls -d staging data; git status --short; echo done` | Twice `error: private folder <path> is inside the repository but not under a folder named "private"; nothing was read or written` and `exit 2`, where `<path>` is `<repo>` and `<repo>\data\exports`. Then two `No such file or directory` errors, for `staging` and `data`. `git status` lists neither (it lists nothing in a clean worktree, or only a PR summary file that Verify has edited). Then `done` | cli | ✅ auto: both paths refused with `exit 2`; no `staging` or `data`; `git status` empty; `done` |
| 10 | The guide's catch-up command works as written from the main folder, with a relative path | `NEW; M="$D/../main"; C=private/catch-up-2032-05-20; mkdir -p "$M/$C"; cp -r "$D/notes" "$D/reminders" "$M/$C"; (cd "$M"; uv run --frozen --project "$OLDPWD" python -m miles.extract notes reminders --private-dir private/catch-up-2032-05-20; echo "exit $?"; ls private "$C/staging")` | `notes: 10 files, 10 records, 0 skipped, 1 warning -> <path>\notes.json (written)`, `  encoding_repaired: 1`, `reminders: 5 files, 5 records, 0 skipped, 0 warnings -> <path>\reminders.json (written)` and `exit 0`, where `<path>` ends in `\main\private\catch-up-2032-05-20\staging`. Then `private:` with only `catch-up-2032-05-20`, and the staging folder with `notes.json` and `reminders.json` | cli | ✅ auto: 10 notes and 5 reminders written under `main\private\catch-up-2032-05-20\staging`, `exit 0`, listings as expected |
| 11 | The two mistakes the guide warns about behave as it says: no source names, and names split around `--private-dir` | `NEW; rm -r "$D/sheets"; RUN --private-dir "$D"; RUN notes --private-dir "$D" reminders` | The `notes:` lines and the `reminders:` line of row 1 with `(written)`, then `checklist: FAILED input folder not found in <D>\sheets` and `exit 1`. Then a text starting `usage: python -m miles.extract`, an error line ending in `unrecognized arguments: reminders`, and `exit 2` | cli | ✅ auto: checklist `FAILED`, `exit 1`; then the usage text, `unrecognized arguments: reminders`, `exit 2` |
| 12 | The guide says the recipes are untested, gives the command's five behaviours, and gives the safe order for a new export | `for S in "weren't tested on a phone" "A folder elsewhere in the repo is refused" "A folder outside the repo is accepted without any check" "is replaced by one with no records" "which takes one folder" "starts from the current folder" "Its old staging file is kept, and the other sources still run" "Only then, empty the two iCloud Drive export folders" "check that the previous files are in"; do grep -cF "$S" "$G"; done` | Nine lines: `1` eight times, then `2` | cli | ✅ auto: `1` eight times, then `2` |
| 13 | The guide has one short numbered list per procedure | `awk '/^## /{h=$0; o[++k]=h} /^[0-9]+\. /{n[h]++} END{for(i=1;i<=k;i++) print n[o[i]], o[i]}' "$G"` | `5 ## Notes (iPhone Shortcut)`, `5 ## Reminders (iPhone Shortcut)`, `4 ## Course checklist (Google Sheets)`, `2 ## Structured`, `4 ## Run the import`, `6 ## A later catch-up export (#51)` | cli | ✅ auto: 6 lines: 5, 5, 4, 2, 4, 6 with the expected headings |
| 14 | Every relative link in the four changed pages opens an existing file and heading | `LINKS "$G" docs/TESTING_AND_EVALUATION.md docs/TODO.md docs/extract-package.md` | Only `broken links: 0` | cli | ✅ auto: only `broken links: 0` |
| 15 | Only documentation changed | `git fetch -q origin main; git diff --name-only origin/main...HEAD` | `docs/TESTING_AND_EVALUATION.md`, `docs/TODO.md`, `docs/extract-package.md`, `docs/setup/data-export.md`, `docs/summaries/PR83_data-export-guide.md`, `plan/issue-60-data-export-guide.md`, and nothing else | cli | ✅ auto: exactly the 6 expected files |
| 16 | The testing document only gained lines, so sections 1 to 14 are unchanged | `git fetch -q origin main; git diff --numstat origin/main...HEAD -- docs/TESTING_AND_EVALUATION.md docs/extract-package.md; grep -c '^## 15\. Manual Import Command Testing' docs/TESTING_AND_EVALUATION.md` | `35`, `0` and the testing document's path; `2`, `0` and `docs/extract-package.md` (the second number is the count of removed lines). Then `1` | cli | ✅ auto: `35 0` and `2 0`, then `1` |
| 17 | The TODO list points at the guide, keeps the first-run checks, and no longer asks for PR #78's rows to be reused | `grep -c 'reuse the manual rows' docs/TODO.md; grep -F 'Owner: do the first real import' docs/TODO.md` | `0`, then one line that contains `Follow "Run the import" in`, `setup/data-export.md`, `5 columns`, `date_unparsed`, `encoding_repaired` and `marks_on_heading_row` | cli | ✅ auto: `0`, then one line with all six expected texts |
| 18 | The years and semester codes in the guide are invented ones in the future | `T="$(mktemp)"; grep -oE -e '\b20[0-9]{2}\b' -e '\b[0-9]{2}S[0-9]\b' "$G" > "$T"; sort -u "$T"` | `2031`, `2032` and `31S2`, and nothing else | cli | ✅ auto: only `2031`, `2032`, `31S2` |
| 19 | The full quality gate passes on Windows | `npm run check; echo "exit $?"` | The last line is `exit 0`, and neither the Python nor the frontend test summary reports a failure | cli | ✅ auto: 611 Python tests passed, 2 skipped; 19 frontend tests passed; last line `exit 0` |
| 20 | The two Shortcut recipes match the real Shortcuts (not an acceptance criterion; the guide says they are untested) | On the iPhone, open the Shortcuts app and the Notes and Reminders export Shortcuts. Compare the actions, the text layout and the save options with the first two sections of `docs/setup/data-export.md`. Don't copy anything from the phone into the repo | The same actions in the same order, the same labels in the same order, and both save options off. If anything differs, correct the guide | human | 👤 human |

### Verification run

- Commit: 43a4c90 · Date: 2026-12-14 · Result: PASS
- ✅ 19 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)

### 6.3 What happens to these rows

**The Finish stage should not copy this table into `docs/TESTING_AND_EVALUATION.md`.** Rows 1 to 9 are already there as section 15, added by this branch. If Verify finds a wrong expected output in one of them, correct it there too. Rows 10 and 11 check behaviour that automated tests cover or that PR #78 verified, and rows 12 to 20 check this PR's documents only. No older section changes.

## 7. Proposed doc changes

To apply at the Finish stage. The PR already contains its documentation, so there is one small addition.

### 7.1 `docs/TODO.md`, "Data extraction (ML-03)"

**Add:**

> - **Owner: check the two Shortcut recipes in [`docs/setup/data-export.md`](setup/data-export.md).** They were written from the scope and weren't tested on a phone. Compare them with the Shortcuts you used, correct the page if they differ, then remove its "Check the two Shortcut recipes first" note. Do this before the catch-up export (#51). (From PR #83.)

## 8. Ready to merge?

**Ready to merge,** once the rows in §6.2 are verified. The guide covers what the issue asks for, and the round 1 problem is fixed.

**Optional further change,** not needed for the merge: in both "To redo this export" paragraphs, tell the owner to check that the new export looks complete, for example by comparing the number of files, before it replaces the old one.
