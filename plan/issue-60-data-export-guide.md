# Owner's data-export guide and manual testing for the import command

Issue #60, task T8 of epic #4 (ML-03). Depends on #59, merged as PR #78. Scope: `plan/epics/issue-4-one-off-data-extraction/scope.md` (§2.5, §2.6, §2.7, §2.9, §3.3, §3.10, §4 items 4 and 5, hazards 1, 4, 21, 33, 35).

## Problem statement

The import command exists, but nothing tells the owner how to produce the exports it reads, where each one goes, or what its summary and exit codes mean. The recipes for the two iPhone Shortcuts are recorded only as one line in `plan/MASTER_PLAN.md` and a draft in git history. A later catch-up export (#51) can overwrite the first staging files if it is run the default way, and no document warns about that.

The command also has no permanent manual-testing section. The 23 rows that proved it were in PR #78's summary, which was deleted at the merge. CI runs on Linux only, so the Windows run has to be a manual row.

This task writes the guide and the testing section. It is docs only.

## Requirements

### Functional

1. A new file `docs/setup/data-export.md`, in the style of `docs/setup/calendar-credentials.md`, covers as short numbered lists:
   1. the Notes Shortcut, saving one `.txt` per note into `private/notes/`;
   2. the Reminders Shortcut, saving one `.txt` per open reminder into `private/reminders/`;
   3. the sheet download, one CSV per tab with Google's file name, into `private/sheets/`;
   4. placing the Structured export untouched in `private/archive/structured/`;
   5. running `uv run python -m miles.extract`, what the summary and exit codes mean, and where staging is written;
   6. a later catch-up export in its own dated folder, run with `--private-dir`.
2. The guide says that the Shortcut steps are written from the scope and were not tested on a phone, so the owner should check them against the Shortcuts actually used.
3. The guide states these behaviours of the merged command exactly as they are (all checked against `src/miles/extract/__main__.py` and by running the command, see "Design notes"):
   - A `--private-dir` folder inside the repo that isn't in or under a folder named exactly `private` is refused with exit code 2, and nothing is read or written. A folder outside the repo is accepted with no check.
   - If every notes file or every reminders file is skipped, that source's staging file is overwritten with an empty set of records. So the original exports must be kept.
   - `--private-dir` takes one path, and source names must be together (`notes --private-dir X checklist` is refused).
   - A relative `--private-dir` starts from the current folder.
   - A failed source keeps its old staging file, and the other sources still run.
4. `docs/TESTING_AND_EVALUATION.md` gets a new section 15 with `cli` rows that build synthetic exports with `tests/build_synthetic_exports.py` into a temporary folder and run the command with `--private-dir`. It has the six rows the issue names (full run, re-run unchanged, named source, removed file, missing folder, skipped file) and three rows that back the guide's warnings (see "Proposed implementation"). The contents list gets entry 15.
5. `docs/TODO.md`: the entry "#60: reuse the manual rows from PR #78" is removed, and the entry "Owner: do the first real import" is shortened to point at the guide (see below).
6. `docs/extract-package.md` gets one sentence in "The import command" that links to the guide.
7. `README.md` is not changed.

### Non-functional

- **Privacy (hard rule 1, hazard 1).** Every example value is invented: titles, list names, tags, course codes, file names, dates and folder names. The executor never opens, lists or quotes anything under a `private/` folder or a real `.env`. The guide says never to paste export content or staging files into chat, issues or PRs.
- **Fast manual steps (hard rule 7, scope §4 item 4).** Each procedure is one numbered list of at most seven steps. The import is one command with no arguments. The owner types nothing that MILES already knows: folder names are fixed, Google's file names are kept, and the catch-up command is given in full with only the date to change. There is no UI, so keyboard shortcuts and the action registry don't apply.
- **Windows (scope §4 item 5).** Every manual row runs as written in Git Bash on Windows, in a temporary folder, never against a real `private/`.
- **Quality gate.** `npm run check` passes. `ruff format --check` also reads Python code blocks in Markdown. The new text has only `bash`, `powershell` and plain blocks, so add no Python block.
- No code changes. `src/`, `tests/`, `pyproject.toml`, `uv.lock` and `.claude/` are untouched.

## Proposed implementation

Four files change. One is new.

| File | Change |
|---|---|
| `docs/setup/data-export.md` | New. The guide |
| `docs/TESTING_AND_EVALUATION.md` | New section 15 and its contents entry |
| `docs/TODO.md` | Remove one entry, shorten one |
| `docs/extract-package.md` | One sentence with a link to the guide |

### 1. `docs/setup/data-export.md`

Title: `# Data export and import (ML-03)`. Follow `calendar-credentials.md`: a short opening, a "what goes where" table, then one `##` section per procedure with a numbered list. Use the content below. Wording may be tightened, but keep every fact and don't add steps.

**Opening.** Say what the guide is for: getting Apple Notes, Apple Reminders, the course checklist and the Structured export into the private folder, then running the import once. Then two notes:

- Everything goes in the gitignored `private/` folder of the main MILES folder. Never paste an export, a staging file or their content into chat, issues, PRs, code or tests.
- The two Shortcut recipes were written from the project's planning notes and weren't tested on a phone. Check them against the Shortcuts you actually used and correct this page if they differ.

**Table.**

| What | Where |
|---|---|
| Notes, one `.txt` per note | `private/notes/` |
| Open reminders, one `.txt` per reminder | `private/reminders/` |
| Checklist, one `.csv` per tab | `private/sheets/` |
| Structured export, as it is | `private/archive/structured/` |
| Staging files (written by the import) | `private/staging/` |

**`## Notes (iPhone Shortcut)`**

1. In the Shortcuts app, make a new Shortcut. Add **Find Notes** with no filter and the limit off.
2. Add **Repeat with Each** over the found notes.
3. Inside the repeat, add a **Text** action with this content, where each `<...>` is the note's variable of that name:

   ```
   # <Name>
   Folder: <Folder>
   Created: <Creation Date>
   Modified: <Last Modified Date>

   <Body>
   ```

4. Still inside the repeat, add **Save File**: save the text to a new iCloud Drive folder as `NotesExport.txt`, with "Ask Where to Save" and "Overwrite If File Exists" off. Shortcuts then numbers the files itself (`NotesExport-2.txt` and so on).
5. Run it. Copy all the `.txt` files from iCloud Drive into `private/notes/` on the PC, without renaming them.

Then one line of facts the importer depends on: line 1 must start with `# `, or the file is skipped. Dates must look like `3 Jun 2031 at 7:02 PM`; any other form is kept out with a `date_unparsed` warning. A note with no body is fine.

**`## Reminders (iPhone Shortcut)`**

1. Make a new Shortcut. Add **Find Reminders** where **Is Completed** is false, with the limit off.
2. Add **Repeat with Each** over the found reminders.
3. Inside the repeat, add one **Text** action with exactly these eight lines, in this order:

   ```
   === REMINDER
   List: <List>
   Title: <Title>
   Due: <Due Date>
   Created: <Creation Date>
   Tags: <Tags>
   Parent: <Parent Reminder>
   Notes: <Notes>
   ```

4. Still inside the repeat, add **Save File**: save the text to a new iCloud Drive folder as `RemindersExport.txt`, with "Ask Where to Save" and "Overwrite If File Exists" off, so each reminder gets its own numbered file.
5. Run it. Copy all the `.txt` files into `private/reminders/` on the PC, without renaming them.

Then the facts: the first line and the order of the seven labels are fixed, and a file that differs is skipped (`bad_layout`). A label stays even when its value is blank. The number in each file name carries the order of the reminders, which is why the files must not be renamed. Repeat settings, priority, flags and due times aren't in the export.

**`## Course checklist (Google Sheets)`**

1. Open the sheet and select a tab.
2. Choose **File → Download → Comma-separated values (.csv)**. It downloads the current tab only.
3. Repeat for each tab.
4. Move the files into `private/sheets/`, keeping the names Google gave them, such as `Example checklist - 31S2 - Example.csv`.

Then the facts: the import reads only the file with the latest semester code, the part of the name like `31S2`. The older files are kept as an archive. If a tab is downloaded twice, delete the extra copy (for example one ending in ` (1).csv`), because two files with the latest code make the checklist fail.

**`## Structured`**

1. Export the history from the Structured app.
2. Put the file, unchanged, in `private/archive/structured/`.

One line: MILES doesn't read it. It is kept for later.

**`## Run the import`**

1. Open PowerShell in the main MILES folder, with `main` checked out and up to date.
2. Run:

   ```powershell
   uv run python -m miles.extract
   ```

3. Read the summary. There is one line per source, then one line per kind of warning. Invented example:

   ```
   notes: 12 files, 12 records, 0 skipped, 1 warning -> C:\...\private\staging\notes.json (written)
     encoding_repaired: 1
   reminders: 8 files, 8 records, 0 skipped, 0 warnings -> C:\...\private\staging\reminders.json (written)
   checklist: 1 file, 2 courses, 13 items, 0 skipped, 0 warnings -> C:\...\private\staging\checklist.json (written)
   ```

4. Run `git status`. It must list nothing from `private/`.

Below the list:

- Where staging goes: `private/staging/notes.json`, `reminders.json` and `checklist.json`. `(written)` means the file was created or replaced, `(unchanged)` that it already held exactly this. Running again is safe.
- `<name>: FAILED <reason> in <folder>` means that source wasn't imported. Its old staging file is kept, and the other sources still run. For example, `input folder not found` and `no input files` mean the export isn't where the table says.
- A skipped file is one the import couldn't understand. The console shows only the count. The names are in the `skipped` list of the staging file.
- The exit code table, with `$LASTEXITCODE` as the way to see it in PowerShell:

  | Exit code | Meaning |
  |---|---|
  | 0 | Every source was imported and no file was skipped. Warnings are allowed |
  | 1 | A source failed, or a file was skipped |
  | 2 | Refused: wrong arguments, settings, `.env` or folder. Nothing was read or written |

- To run one source again, name it: `uv run python -m miles.extract notes`. The names are `notes`, `reminders` and `checklist`.
- **Keep the original exports.** Staging has no backup. If every notes file, or every reminders file, is skipped, that staging file is replaced by one with no records. Put the right exports back and run again.
- The summary holds no text from the exports, so it is safe to paste into an issue, apart from the paths, which include the Windows user name.
- For the first import only, `docs/TODO.md` ("Data extraction (ML-03)") lists what to check in the results.

**`## A later catch-up export (#51)`**

Open with the reason: the first staging files are the baseline that later steps compare against. Running the plain command on a new export would overwrite them.

1. Run both Shortcuts again.
2. Put the new files in a new dated folder under `private/`, with `notes` and `reminders` folders inside, for example `private/catch-up-2032-05-20/notes/` and `private/catch-up-2032-05-20/reminders/`. Leave `private/notes/` and `private/reminders/` as they are.
3. In the main MILES folder, run the import on that folder, naming the two sources:

   ```powershell
   uv run python -m miles.extract notes reminders --private-dir private/catch-up-2032-05-20
   ```

4. The new staging files are in `private/catch-up-2032-05-20/staging/`. `private/staging/` is untouched.

Below the list:

- A relative `--private-dir` starts from the current folder, so run it from the main MILES folder. It takes one folder, and the source names go together before it. Without the names, the checklist is reported as failed, because the dated folder has no `sheets`.
- **Keep the folder under `private/`.** A folder elsewhere in the repo is refused, because git would not ignore the personal files written there. A folder outside the repo is accepted without any check, so nothing protects it. Don't point it into another checkout or worktree of this repo: the check doesn't recognise those.

### 2. `docs/TESTING_AND_EVALUATION.md`

Add `15. [Manual Import Command Testing (dev/test-only)](#15-manual-import-command-testing-devtest-only)` to the contents, and this section after section 14. Existing sections don't change. The table has the four columns the document uses (no `#` and no `Verified` column).

Heading: `## 15. Manual Import Command Testing (dev/test-only)`.

Intro, in the form of sections 5 to 8:

- Covers the import command, `python -m miles.extract` (PR #78, issue #59; this section from issue #60). See `extract-package.md` ("The import command") for how it works and `setup/data-export.md` for the owner's guide. The automated tests cover most of this, but CI runs on Linux only, so these rows are the Windows run.
- Run `npm run setup` first if the worktree has no `.venv`. Run everything in one **Git Bash** shell on Windows, from the root of a clean worktree. The app doesn't need to be running.
- All data is invented and goes into new temporary folders. **Never leave out `--private-dir`, and never point it at a real `private/` folder.** Without it, the command reads the checkout's own private folder.
- A `VIRTUAL_ENV ... will be ignored` warning from uv doesn't matter.

Helpers, defined once per shell:

```bash
unset VIRTUAL_ENV
NEW() { D="$(mktemp -d)/exports"; uv run --frozen python tests/build_synthetic_exports.py "$D"; }
RUN() { uv run --frozen python -m miles.extract "$@"; echo "exit $?"; }
```

- `NEW` makes a fresh set of invented exports and puts its folder in `$D`. It prints `wrote synthetic exports to <D>`. The expected outputs leave that line out.
- `RUN` runs the command and prints its exit code.
- `<D>` stands for that folder's Windows path, and `<repo>` for the worktree's.
- The rows don't depend on each other.

Rows. The first six are rows 1, 2, 3, 5, 6 and 8 of PR #78's summary, unchanged. The last three are its rows 9 and 14 (shortened to two folders) and one new row. All nine were run on Windows against `origin/main` at d2b2549 while writing this plan and gave the expected output below.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| The builder script makes a full set, and the command imports all of it | `NEW; RUN --private-dir "$D"; ls "$D"; ls "$D/staging"` | `notes: 10 files, 10 records, 0 skipped, 1 warning -> <D>\staging\notes.json (written)`, then `  encoding_repaired: 1`, `reminders: 5 files, 5 records, 0 skipped, 0 warnings -> <D>\staging\reminders.json (written)`, `checklist: 1 file, 2 courses, 13 items, 0 skipped, 0 warnings -> <D>\staging\checklist.json (written)`, `exit 0`. Then `notes`, `reminders`, `sheets`, `staging`, and `checklist.json`, `notes.json`, `reminders.json` | cli |
| A second run changes nothing | `NEW; RUN --private-dir "$D" > /dev/null; cksum "$D/staging/"* > "$D/before"; RUN --private-dir "$D"; cksum "$D/staging/"* > "$D/after"; cmp "$D/before" "$D/after" && echo same` | The same summary as the first row, but all three sources end with `(unchanged)`. Then `exit 0` and `same` | cli |
| Only the named sources run, in a fixed order and once each; the others' staging is left alone | `NEW; mkdir "$D/staging"; echo old > "$D/staging/reminders.json"; RUN --private-dir "$D" checklist notes checklist; ls "$D/staging"; cat "$D/staging/reminders.json"` | The `notes:` line with `  encoding_repaired: 1`, then one `checklist:` line, both `(written)`. No `reminders:` line. `exit 0`, then `checklist.json`, `notes.json`, `reminders.json`, and last `old` | cli |
| A removed export is gone from staging after the next run | `NEW; RUN --private-dir "$D" notes; grep -c 'NotesExport-2.txt' "$D/staging/notes.json"; rm "$D/notes/NotesExport-2.txt"; RUN --private-dir "$D" notes; grep -c 'NotesExport-2.txt' "$D/staging/notes.json"` | First `10 files, 10 records`, `exit 0` and `1`. Then `notes: 9 files, 9 records, 0 skipped, 1 warning -> <D>\staging\notes.json (written)`, `  encoding_repaired: 1`, `exit 0` and `0` | cli |
| A missing or empty export folder fails only its own source and keeps its old staging | `NEW; mkdir "$D/staging"; echo old > "$D/staging/notes.json"; echo old > "$D/staging/reminders.json"; rm -r "$D/notes"; rm "$D/reminders/"*; RUN --private-dir "$D"; cat "$D/staging/notes.json" "$D/staging/reminders.json"` | `notes: FAILED input folder not found in <D>\notes`, `reminders: FAILED no input files in <D>\reminders`, the `checklist:` line of the first row with `(written)`, `exit 1`, `old`, `old` | cli |
| Files that can't be understood are left out, listed in staging, and give exit code 1 every time | `NEW; printf 'no title line\n' > "$D/notes/Odd.txt"; printf 'no layout\n' > "$D/reminders/Odd.txt"; RUN --private-dir "$D"; RUN --private-dir "$D"; grep -A5 '"skipped"' "$D/staging/notes.json"; grep -A5 '"skipped"' "$D/staging/reminders.json"` | Both runs: `notes: 11 files, 10 records, 1 skipped, 1 warning`, `  encoding_repaired: 1`, `reminders: 6 files, 5 records, 1 skipped, 0 warnings`, the `checklist:` line of the first row, and `exit 1`. The first run says `(written)`, the second `(unchanged)`. Then two `"skipped"` lists, each with `"file": "Odd.txt"`: the first with `"reason": "missing_header"`, the second with `"reason": "bad_layout"` | cli |
| If every file is skipped, good staging is replaced by an empty set (a known decision; the guide says to keep the exports) | `NEW; RUN --private-dir "$D" notes; rm "$D/notes/"*; printf 'no title line\n' > "$D/notes/Odd.txt"; RUN --private-dir "$D" notes; grep '"records"' "$D/staging/notes.json"` | The first run has `10 records` and `exit 0`. The second prints `notes: 1 file, 0 records, 1 skipped, 0 warnings -> <D>\staging\notes.json (written)` and `exit 1`. The last line is `  "records": [],` | cli |
| A later export in its own folder leaves the first staging alone | `NEW; RUN --private-dir "$D" > /dev/null; cksum "$D/staging/"* > "$D/before"; C="$D/catch-up-2032-05-20"; mkdir "$C"; cp -r "$D/notes" "$D/reminders" "$C"; rm "$C/notes/NotesExport-2.txt"; RUN --private-dir "$C" notes reminders; cksum "$D/staging/"* > "$D/after"; cmp "$D/before" "$D/after" && echo same; ls "$C/staging"` | `notes: 9 files, 9 records, 0 skipped, 1 warning -> <D>\catch-up-2032-05-20\staging\notes.json (written)`, `  encoding_repaired: 1`, `reminders: 5 files, 5 records, 0 skipped, 0 warnings -> <D>\catch-up-2032-05-20\staging\reminders.json (written)`, `exit 0`, `same`. Then `notes.json`, `reminders.json` | cli |
| A folder inside the repo that git doesn't ignore is refused, and nothing is created | `for P in . data/exports; do RUN --private-dir "$P"; done; ls -d staging data; git status --short; echo done` | Twice `error: private folder <path> is inside the repository but not under a folder named "private"; nothing was read or written` and `exit 2`, where `<path>` is `<repo>` and `<repo>\data\exports`. Then two `No such file or directory` errors, for `staging` and `data`. `git status` lists neither (it lists nothing in a clean worktree, or only a PR summary file that Verify has edited). Then `done` | cli |

The executor runs all nine rows as written before opening the PR, in Git Bash on Windows from the feature worktree, and corrects any expected output that differs. A difference in what the command does (not in a row's wording) is a finding to report in the PR, not something to fix here.

### 3. `docs/TODO.md`, under "Data extraction (ML-03)"

- **Remove** the entry that starts `**#60: reuse the manual rows from PR #78.**`. It is used up by section 15.
- **Replace** the entry `**Owner: do the first real import.**`, its four steps and its closing paragraph with one entry that keeps only what is specific to the first run:

  > **Owner: do the first real import.** Follow "Run the import" in [`docs/setup/data-export.md`](setup/data-export.md). Then check the results: compare the counts with what you expect (the number of notes and reminders, and the courses and items in the sheet). `suspect_date_columns` should say `5 columns`; a much higher number means a long break, or a wrong date late in the sheet. Look at any `date_unparsed`, `encoding_repaired` or `marks_on_heading_row` line. (From PR #75 and PR #78.)

  The command, the `git status` check, "keep the original exports" and "safe to paste apart from the paths" move to the guide, so they are stated once. The guide links back to this entry for the first-run checks.
- Leave every other entry as it is, including the three earlier ones that say what to look for "on the owner's first run".

### 4. `docs/extract-package.md`

In "The import command", after the opening line `` `src/miles/extract/__main__.py` is what the owner runs (PR #78, issue #59): `` and its code block, add one sentence: the owner's steps for producing the exports and running the command are in [`setup/data-export.md`](setup/data-export.md). Change nothing else on the page.

### Alternatives considered and rejected

- **Copy all 23 rows of PR #78 into section 15.** Rejected: the issue asks for six kinds of row, and the others (Windows path spellings, ASCII output, the open-file case, the builder's own refusals) are covered by automated tests or by section 5. The three extra rows are kept because each proves a statement the guide makes to the owner.
- **Keep the full first-import steps in `docs/TODO.md` and repeat them in the guide.** Rejected: two copies of one procedure drift apart. The guide is permanent and the TODO entry goes away once the import is done, so the procedure belongs in the guide.
- **Remove the TODO entry altogether.** Rejected: the first import hasn't been done, and its checks (`5 columns`, the three warning codes) are a one-off that doesn't belong in a permanent guide.
- **Add a line about the guide to the README.** Rejected: "Backend conventions" already describes the command and links to `docs/extract-package.md`, #31 will rewrite that part of the README, and the issue asks for a README line only if the command was left out.
- **Write the guide's commands for Git Bash.** Rejected: the owner's other by-hand steps in `docs/TODO.md` use PowerShell. The commands are the same in both shells; only reading the exit code differs.
- **Describe how to move files from iCloud Drive to the PC step by step.** Rejected: nothing in the scope says which way the owner used, and it would add steps that can't be checked.

## Acceptance criteria

- [ ] `docs/setup/data-export.md` exists and covers the Notes Shortcut, the Reminders Shortcut, the sheet CSV download, where the Structured export is archived, how to run the command, and the catch-up export in its own dated folder (O29).
- [ ] The guide says the Shortcut steps were not tested on a phone and should be checked against the Shortcuts actually used.
- [ ] The guide states the five command behaviours of requirement 3, and warns against a `--private-dir` inside the repo that git doesn't ignore.
- [ ] Each procedure in the guide is one numbered list of at most seven steps.
- [ ] `docs/TESTING_AND_EVALUATION.md` has section 15 with nine `cli` rows, and the contents list has entry 15 with a working anchor. Sections 1 to 14 are unchanged.
- [ ] Every row of section 15 was run as written in Git Bash on Windows from the feature worktree, with `--private-dir` on a temporary folder, and its output matches the "Expected output" column. The PR says so.
- [ ] Every example value in the guide and in section 15 is invented. No real title, list name, tag, course code or file name appears in any changed file, the commit messages or the PR.
- [ ] `docs/TODO.md` no longer has the "#60: reuse the manual rows" entry, and the "first real import" entry points at the guide and keeps the first-run checks.
- [ ] `docs/extract-package.md` links to the guide. Every relative link added by this task opens the right file.
- [ ] `git diff --name-only origin/main...HEAD` lists only the four doc files above, plus this plan. Nothing under `src/`, `tests/`, `.claude/` or `plan/epics/`, and not `README.md`.
- [ ] No new automated tests are needed, because no code changes. The existing tests pass: `npm run check` passes locally on Windows (which includes `ruff format --check` on the Markdown files).
- [ ] CI is green.
- [ ] Permanent documentation is updated: this task's whole output is that documentation.

## Design notes

### What was checked in the merged code

Read in `src/miles/extract/__main__.py` on `origin/main` (d2b2549), and confirmed by running the command on synthetic exports in a temporary folder:

| Statement for the guide | Where it comes from |
|---|---|
| Usage is `[-h] [--private-dir PATH] [{notes,reminders,checklist} ...]` | `_parser()`; `--help` output |
| Input folders are `notes`, `reminders`, `sheets`; output is `staging/<source>.json` | `SOURCES`, `STAGING_FOLDER` |
| No names means all three, always in the order notes, reminders, checklist, once each | `main()`: the list is built from `SOURCES` |
| `notes --private-dir X checklist` is refused, exit 2, `unrecognized arguments: checklist` | argparse; run by hand |
| A relative `--private-dir` starts from the current folder; settings aren't loaded at all | `args.private_dir or load_settings().private_dir`, then `.resolve()` |
| A folder inside the repo is refused unless a path part is exactly `private`; exit 2; nothing created | `check_private_dir()`; run by hand with `.` and `data/exports` |
| A folder outside the repo passes the check | `check_private_dir()` returns `None` when no ancestor is the repo root |
| A failed source prints `<name>: FAILED <reason> in <folder>` and keeps its staging | `_run_source()` |
| Exit 1 when a source failed or any file was skipped, also when staging is `unchanged` | `return not document.skipped`; row "Files that can't be understood" |
| Every file skipped: staging is written with `"records": []`, exit 1 | `_run_source()` only guards an empty checklist; run by hand |
| Two CSVs with the latest semester code fail the checklist | `REASON_SEMESTER_TIE` in `src/miles/extract/checklist.py` |
| Line 1 of a note must start with `# ` (`missing_header`); reminders need the fixed layout (`bad_layout`) | `docs/extract-notes.md`, `docs/extract-reminders.md` |

`--private-dir` given twice is accepted and the last one wins (argparse's default). The guide says only that it takes one folder.

### Edge cases the guide must get right

- **The catch-up command names `notes reminders`.** Without names, the checklist line is `FAILED input folder not found` and the exit code is 1, which would look like a problem.
- **The dated folder sits under `private/`.** The folder check passes because one path part is exactly `private`. `Private` or another spelling is refused.
- **Paths in the summary are full Windows paths**, so the guide's example summary shortens them to `C:\...\private\staging\...`. Don't put a real user name or a real path in the guide.
- **Dates in examples** follow the other extract docs, which use invented dates in 2031 and 2032.
- **`<Name>`-style placeholders** in the two Text actions are the Shortcut's variables, not literal text. Say so once, above or in the step.
- **Section 15's refusal row runs inside the worktree** with `--private-dir .` and `data/exports`. That is safe: the command refuses before reading or writing, and the row proves nothing was created.

### Section numbering

Another open branch (issue #27, the desktop window) may also add a section 15. Whichever merges second renumbers at its Finish stage. Nothing here depends on the number except the heading and its contents entry.

### Assumptions

Marked **[visible]** when they change what the owner sees or does. None changes stored data or code.

- ASSUMED: the README is not changed (because "Backend conventions" already names the command and links to `docs/extract-package.md`, the issue asks for a line only "if T1 and T7 left it out", and #31 will edit the README).
- ASSUMED: section 15 has nine rows, the six the issue names plus three that prove the guide's warnings: every file skipped, a catch-up export in its own folder, and a refused folder inside the repo (because each backs a statement the owner will rely on, two of them were already verified in PR #78, and the docs TODO entry lists them as available). **[visible]**
- ASSUMED: the "first real import" TODO entry is shortened to a pointer plus the first-run checks, and the procedure moves to the guide (because the task brief asks that the two fit together without duplicating each other, and the guide is the permanent one). **[visible]**
- ASSUMED: one sentence in `docs/extract-package.md` links to the guide (because the issue allows only doc changes, the README stays unchanged, and without a link the guide can't be found from the developer docs).
- ASSUMED: the catch-up example folder is `private/catch-up-<date>/` with an invented date (because the scope and #51 say only "new dated folders under `private/`" and fix no name). The guide presents it as an example, not a rule. **[visible]**
- ASSUMED: the guide's commands are shown for PowerShell (because the owner's other by-hand steps in `docs/TODO.md` are). **[visible]**
- ASSUMED: the Shortcut recipes name the actions and variables as the scope and Apple's Shortcuts app generally do (`Find Notes`, `Repeat with Each`, `Text`, `Save File`, `Creation Date`, `Last Modified Date`, `Parent Reminder`), and the guide says they are untested (because the issue says to write them from the scope and to say so). **[visible]**
- ASSUMED: the guide says to copy the files from iCloud Drive to the PC without saying how (because the scope records only that the Shortcuts save to iCloud Drive). **[visible]**
- ASSUMED: the guide says to download every tab of the sheet, not only the latest (because the issue says "once per tab", and the scope keeps the older semesters as an archive). **[visible]**
- ASSUMED: the Structured section is two steps and doesn't describe the app's export screen (because the scope says only that the owner places the file by hand, and nothing reads it). **[visible]**
- ASSUMED: the guide mentions `$LASTEXITCODE` and gives the exit code table in owner's words, without the developer detail in `docs/extract-package.md` (because rule 7 asks for short steps, and the developer page is linked for the rest).
- ASSUMED: the manual rows keep `uv run --frozen` and `mktemp -d` from PR #78 (because those exact command lines were verified on Windows twice, and `--frozen` stops a row from changing `uv.lock`).

## Open Questions

None block the work. For the owner to confirm at review, if wanted:

1. Do the two Shortcut recipes match the Shortcuts you ran? The guide says they are untested, and it is the only place they are written down.
2. Is `private/catch-up-<date>/` a good name for the catch-up folder (#51)?
3. Is it right that the first-import steps now live in the guide, with only the first-run checks left in `docs/TODO.md`?
