# PR #78: The import command

Issue #59, task T7 of epic #4. Plan: `plan/issue-59-import-command.md`. Review: declined once, approved in round 2. All example values are invented.

## 1. Criticality
Criticality: high

- Technical risk: high, for privacy. This is the first code that writes the owner's real notes, reminders and checklist to new files, and it runs inside a public repo. If the folder check were wrong, those files could sit where git doesn't ignore them, and one careless `git add` and push would publish them. If the console output were wrong, pasting it into a public issue would leak a title or list name. Reverting the PR would undo neither. The risk isn't hypothetical: review round 1 found a way past the check. The default folder, `private/`, was never affected.
- Design decisions: med. The owner gets a command to run for the first time (§3.1), and it refuses some folders (§3.2). Nothing in the MILES app itself changes.
- Considered higher: critical for technical risk. The change is in none of the critical areas, and a leak would also need an unusual folder setting and a commit. High was considered for design, because the import works end to end for the first time. It didn't apply: this is a one-off tool, and the owner's data only reaches MILES with the migration (ML-04, #10).
- Criteria resting only on testing-table rows: 1 (only for starting the builder script by its path), 21, 22

### 1.1 Formal review checklist

- [ ] **The folder check** (§2.3): `check_private_dir` and the first half of `main` in `src/miles/extract/__main__.py`. Confirm that nothing is read from the exports or written before it passes, and that an error during the check counts as a refusal.
- [ ] **What gets printed** (§2.4): `_run_source`, `_summarise` and `_say` in the same file. Confirm that no exception message, title, label or input file name can reach the console.
- [ ] **Design decisions to confirm:** refusing folders (§3.2), overwriting staging when every file is skipped (§3.4), and what the checklist guard doesn't catch (§3.5).
- [ ] **The remaining gaps** in the folder check (§4.1). Decide whether they are acceptable.
- [ ] **Rows to run yourself:** 1, 8, 9, 14, 15 and 18.

## 2. What was built

### 2.1 One command that runs the whole import

The three importers (notes, reminders, course checklist) and the code that writes their results were already merged, but nothing called them. The owner can now run:

```
uv run python -m miles.extract
```

It reads the exports in `private/notes`, `private/reminders` and `private/sheets`, and writes `notes.json`, `reminders.json` and `checklist.json` to `private/staging`. The migration (#10) will read those staging files. Running it again over the same exports changes nothing and says `unchanged`.

Two options exist. Naming sources (`notes`, `reminders`, `checklist`) imports only those. `--private-dir PATH` uses another folder for both input and output, which a later catch-up export will need.

### 2.2 One bad source doesn't spoil the others

A missing folder, an unreadable file or a staging file that is open in another program stops only that source. It prints one `FAILED` line with the reason, keeps its old staging file, and the other sources still run.

A single file that can't be understood doesn't stop its source. It is left out, listed in the staging file under `skipped`, and counted in the summary.

The exit code tells the owner the result: 0 is complete, 1 means something failed or was skipped, and 2 means the command refused to start.

### 2.3 It refuses to put personal files where git could see them

Git ignores only folders named `private`. A wrong setting could therefore put personal files in a part of the repo that git tracks. An empty `MILES_PRIVATE_DIR=`, for example, means the repo's top folder.

Before touching any export, the command checks the folder. Inside the repo, it must be in or under a folder named exactly `private`. Outside the repo, any folder is accepted. The same check runs on the `staging` folder, in case that is a link leading somewhere else.

In the first version the check compared paths as text. Windows has several ways to write the same path, and two of them (`\\?\C:\...` and `\\localhost\C$\...`) got past it. The check now asks Windows whether two folders are the same folder (`os.path.samefile`), so the spelling no longer matters.

### 2.4 Output that gives nothing away

The summary holds only counts, warning codes, fixed reasons and folder paths. For an unexpected error it shows the type of error but not its message, because the message can quote an export. A wrong setting is named without its value. Everything is plain ASCII, so that no Windows console fails on an unusual character.

### 2.5 Invented exports to practise on

`tests/build_synthetic_exports.py` fills a folder with a small invented set of all three exports. The manual rows below use it, and #60 will too. It refuses a folder inside the checkout, and one that already holds exports.

### 2.6 Compared with the plan

Every requirement is built. The differences:

- **The folder check reads the disk.** The plan described `check_private_dir` as comparing paths only. Since round 2 it looks at real folders, and it may raise `OSError`, which `main` turns into exit code 2.
- **The staging folder is checked too.** The plan covered only the private folder.
- **Two more refusal messages**, both with exit code 2: `the .env file is not valid UTF-8`, and `cannot check the settings and private folder (<error type>); nothing was read or written`.
- **Source names must be together.** `notes --private-dir X checklist` is refused with exit code 2. The plan didn't mention this. `--private-dir X notes checklist` works.
- **The invented checklist has 13 items.** The plan's sample output showed 16, but that was only an illustration.

No `miles` script exists on `main` yet, so the plan's conditional TODO entry for a `miles` subcommand isn't needed.

## 3. Design decisions

### 3.1 The owner can run the import

- **Component:** the one-off import of old data. It isn't part of daily use, but the migration depends on it.
- **Before:** the exports sat in `private/` and nothing could read them.
- **After:** one command without arguments turns them into staging files and prints a short summary.
- **Who chose:** the issue and the epic's scope.

### 3.2 An unsafe private folder is refused, not just warned about

- **Component:** the command's start.
- **What the owner sees:** one error line and exit code 2. This applies to the `MILES_PRIVATE_DIR` setting and to `--private-dir`.
- **Alternatives:** a warning, which doesn't stop the files from being written, or asking git, which needs git installed and a git checkout.
- **Who chose:** the planner (ASSUMED). The plan asks the owner to confirm it.

### 3.3 What the summary shows

- **Component:** the console output.
- **What the owner sees:** files, records, skipped files and warnings for notes and reminders. For the checklist: courses with a code, and all items, including general items that belong to no course. `suspect_date_columns` shows the number of columns, because that is the number to compare with the real sheet.
- **Who chose:** the planner (ASSUMED). The plan asks the owner to confirm the checklist line.

### 3.4 If every file is skipped, staging is still overwritten

- **Component:** what is stored.
- **What it means:** if none of the note files can be understood, the command replaces an earlier good `notes.json` with one that has no records. The same goes for reminders. There is no backup of the earlier file. The summary shows `0 records` and the exit code is 1, but the file has already been replaced by then.
- **How to recover:** put the right exports back and run the command again. This works only while the original exports still exist, so keep them.
- **Why:** the staging file is the only place that names the skipped files.
- **Alternative:** treat it as a failed source and keep the old file, as the checklist does in §3.5.
- **Who chose:** the planner (ASSUMED, marked as changing what is stored).

### 3.5 An empty checklist never replaces a good one, but a nearly empty one can

- **Component:** what is stored for the checklist.
- **What it means:** a blank sheet fails with `checklist has no courses`, and the old staging file stays.
- **What it doesn't catch:** a sheet with only general items is accepted and shows `0 courses`. A sheet holding one stray word is also accepted, because the word is read as a course code. Both replace good staging with exit code 0, so look at the counts.
- **Who chose:** the planner (ASSUMED). The issue didn't allow changes to how the sheet is read.

## 4. Technical notes

### 4.1 Gaps left in the folder check

In each of these cases, personal files could end up in a repo folder that git doesn't ignore:

- **A network share that starts at a subfolder of the repo.** The check walks up the folder's parents looking for the repo. On such a share it never meets the repo, so the folder is accepted. Sharing the whole repo, or a folder above it, is recognised.
- **Another checkout of this repo.** The check knows only the checkout it runs from. A folder inside a sibling worktree counts as outside.

Both need someone to choose an unusual folder on purpose. The default never reaches them.

### 4.2 Other notes

- **The check lives only in this command.** The settings still accept an unsafe `private_dir`. Any later feature that writes to that folder needs the same check, or personal files could land in the public repo.
- **`Private` with a capital is refused**, although git on Windows would ignore it too. The owner would see a refusal, not a leak.
- **`~` isn't expanded.** Inside the repo, `~/exports` is refused. Some shells expand `~` before the command sees it.
- **An unexpected error shows only its type.** That protects the output but makes a bug harder to trace. The owner would have to rerun the importer by hand to see the message.
- **The builder script's own check still compares text.** With an unusual spelling it could write invented data into the checkout. No personal data is involved.
- **Two tests run only on Windows:** the ones for the `\\?\` and `\\localhost` spellings. CI runs on Linux and skips them. A third test covers the same logic everywhere.
- **No new dependencies or settings.** The importers are unchanged.

## 5. Anything the human should check

- **Your first real run. Do this after the merge, in the main checkout,** where the exports are. It isn't a row in the table, because nobody else may open your data:
  1. Run `uv run python -m miles.extract`.
  2. Compare the counts with what you expect: the number of notes and reminders, and the courses and items in the sheet. `suspect_date_columns` should say `5 columns`.
  3. Look at any `date_unparsed`, `encoding_repaired` or `marks_on_heading_row` line.
  4. Run `git status`. It must not list anything from `private/`.
- **Keep the original exports** after that run (§3.4).
- **Pasting the summary in an issue is safe apart from the paths.** They are printed in full, so they include your Windows user name.
- **Two questions from the plan:** is refusing right for an unsafe folder (§3.2), and is the checklist line the right summary (§3.3)?
- **Not verified here:** behaviour on the real exports, and the network share gap in §4.1. The gap follows from how the check works, but no share was created to try it.

## 6. Manual testing for this branch

### 6.1 Before the rows

The app doesn't need to be running. Run `npm run setup` first if the worktree has no `.venv` or `frontend/node_modules`. Run everything in **Git Bash on Windows**, from the worktree root.

All data is invented and goes into new temporary folders. Never use a real `private/` folder, and never leave out `--private-dir`.

Define these once per shell:

```bash
unset VIRTUAL_ENV
NEW() { D="$(mktemp -d)/exports"; uv run --frozen python tests/build_synthetic_exports.py "$D"; }
RUN() { uv run --frozen python -m miles.extract "$@"; echo "exit $?"; }
CSV='Example checklist - 31S2 - Example.csv'
```

- `NEW` makes a fresh set of invented exports and puts its folder in `$D`. It prints `wrote synthetic exports to <D>`. The expected outputs below leave that line out.
- `<D>` stands for that folder's Windows path, such as `C:\Users\...\Temp\tmp.AbC123\exports`.
- `<repo>` stands for the worktree's Windows path.
- The rows don't depend on each other.

### 6.2 Rows

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The builder script makes a full set, and the command imports all of it | `NEW; RUN --private-dir "$D"; ls "$D"; ls "$D/staging"` | `notes: 10 files, 10 records, 0 skipped, 1 warning -> <D>\staging\notes.json (written)`, then `  encoding_repaired: 1`, `reminders: 5 files, 5 records, 0 skipped, 0 warnings -> <D>\staging\reminders.json (written)`, `checklist: 1 file, 2 courses, 13 items, 0 skipped, 0 warnings -> <D>\staging\checklist.json (written)`, `exit 0`. Then `notes`, `reminders`, `sheets`, `staging`, and `checklist.json`, `notes.json`, `reminders.json` | cli | ✅ auto: all three sources `(written)` with the expected counts, `exit 0`, both listings as expected |
| 2 | A second run changes nothing | `NEW; RUN --private-dir "$D" > /dev/null; cksum "$D/staging/"* > "$D/before"; RUN --private-dir "$D"; cksum "$D/staging/"* > "$D/after"; cmp "$D/before" "$D/after" && echo same` | The same summary as row 1, but all three sources end with `(unchanged)`. Then `exit 0` and `same` | cli | ✅ auto: all three sources `(unchanged)`, `exit 0`, `same` |
| 3 | Only the named sources run, in a fixed order and once each; the others' staging is left alone | `NEW; mkdir "$D/staging"; echo old > "$D/staging/reminders.json"; RUN --private-dir "$D" checklist notes checklist; ls "$D/staging"; cat "$D/staging/reminders.json"` | The `notes:` line with `  encoding_repaired: 1`, then one `checklist:` line, both `(written)`. No `reminders:` line. `exit 0`, then `checklist.json`, `notes.json`, `reminders.json`, and last `old` | cli | ✅ auto: notes then one checklist line, no reminders line, `exit 0`, reminders staging still `old` |
| 4 | A relative `--private-dir` starts from the current folder | `NEW; (cd "$D/.." && uv run --frozen --project "$OLDPWD" python -m miles.extract --private-dir exports notes; echo "exit $?")` | `notes: 10 files, 10 records, 0 skipped, 1 warning -> <D>\staging\notes.json (written)`, `  encoding_repaired: 1`, `exit 0` | cli | ✅ auto: 10 records written to the temp folder's `staging\notes.json`, `exit 0` |
| 5 | A removed export is gone from staging after the next run | `NEW; RUN --private-dir "$D" notes; grep -c 'NotesExport-2.txt' "$D/staging/notes.json"; rm "$D/notes/NotesExport-2.txt"; RUN --private-dir "$D" notes; grep -c 'NotesExport-2.txt' "$D/staging/notes.json"` | First `10 files, 10 records`, `exit 0` and `1`. Then `notes: 9 files, 9 records, 0 skipped, 1 warning -> <D>\staging\notes.json (written)`, `  encoding_repaired: 1`, `exit 0` and `0` | cli | ✅ auto: 10 records and count `1`, then 9 records and count `0`, both `exit 0` |
| 6 | A missing or empty export folder fails only its own source and keeps its old staging | `NEW; mkdir "$D/staging"; echo old > "$D/staging/notes.json"; echo old > "$D/staging/reminders.json"; rm -r "$D/notes"; rm "$D/reminders/"*; RUN --private-dir "$D"; cat "$D/staging/notes.json" "$D/staging/reminders.json"` | `notes: FAILED input folder not found in <D>\notes`, `reminders: FAILED no input files in <D>\reminders`, the `checklist:` line of row 1 with `(written)`, `exit 1`, `old`, `old` | cli | ✅ auto: both FAILED lines as expected, checklist `(written)`, `exit 1`, both old files kept |
| 7 | A private folder that doesn't exist isn't created | `T="$(mktemp -d)"; RUN --private-dir "$T/missing"; ls -A "$T"; echo done` | Three lines, for `notes`, `reminders` and `checklist`, each `FAILED input folder not found in` followed by a path ending in `\missing\notes`, `\missing\reminders` and `\missing\sheets`. Then `exit 1` and `done`, with nothing between them | cli | ✅ auto: three FAILED lines, `exit 1`, `done`, no folder created |
| 8 | Files that can't be understood are left out, listed in staging, and give exit code 1 every time | `NEW; printf 'no title line\n' > "$D/notes/Odd.txt"; printf 'no layout\n' > "$D/reminders/Odd.txt"; RUN --private-dir "$D"; RUN --private-dir "$D"; grep -A5 '"skipped"' "$D/staging/notes.json"; grep -A5 '"skipped"' "$D/staging/reminders.json"` | Both runs: `notes: 11 files, 10 records, 1 skipped, 1 warning`, `  encoding_repaired: 1`, `reminders: 6 files, 5 records, 1 skipped, 0 warnings`, the `checklist:` line of row 1, and `exit 1`. The first run says `(written)`, the second `(unchanged)`. Then two `"skipped"` lists, each with `"file": "Odd.txt"`: the first with `"reason": "missing_header"`, the second with `"reason": "bad_layout"` | cli | ✅ auto: 1 skipped in each source, `(written)` then `(unchanged)`, `exit 1` both times, reasons `missing_header` and `bad_layout` |
| 9 | If every file is skipped, good staging is replaced by an empty set (a known decision, §3.4) | `NEW; RUN --private-dir "$D" notes; rm "$D/notes/"*; printf 'no title line\n' > "$D/notes/Odd.txt"; RUN --private-dir "$D" notes; grep '"records"' "$D/staging/notes.json"` | The first run has `10 records` and `exit 0`. The second prints `notes: 1 file, 0 records, 1 skipped, 0 warnings -> <D>\staging\notes.json (written)` and `exit 1`. The last line is `  "records": [],` | cli | ✅ auto: 10 records and `exit 0`, then 0 records, 1 skipped, `(written)` and `exit 1`; records list empty |
| 10 | A blank checklist never replaces a good one | `NEW; RUN --private-dir "$D" checklist; cksum "$D/staging/checklist.json"; printf '   ' > "$D/sheets/$CSV"; RUN --private-dir "$D" checklist; cksum "$D/staging/checklist.json"` | The `checklist:` line of row 1 and `exit 0`, a checksum line, `checklist: FAILED checklist has no courses in <D>\sheets`, `exit 1`, and the same checksum line again | cli | ✅ auto: `FAILED checklist has no courses`, `exit 1`, checksum identical before and after |
| 11 | A checklist with only general items, or with one stray word, is accepted (a known limit, §3.5) | `NEW; RUN --private-dir "$D" checklist; printf ',4/8,5/8\r\nGeneral item,TRUE,FALSE' > "$D/sheets/$CSV"; RUN --private-dir "$D" checklist; printf 'junk' > "$D/sheets/$CSV"; RUN --private-dir "$D" checklist` | Three `checklist:` lines, each `(written)` and followed by `exit 0`. They start `1 file, 2 courses, 13 items`, then `1 file, 0 courses, 1 item`, then `1 file, 1 course, 0 items`, and all have `0 skipped, 0 warnings` | cli | ✅ auto: 2 courses/13 items, 0 courses/1 item, 1 course/0 items, each `(written)` and `exit 0` |
| 12 | The summary shows how many date columns are suspect | `NEW; printf ',3/3,4/3,5/3,6/3,8/3,4/8,5/8\r\n,,,,,,,\r\nABCD123,,,,,,,\r\nExample item,TRUE,,,,,,FALSE' > "$D/sheets/$CSV"; RUN --private-dir "$D" checklist` | `checklist: 1 file, 1 course, 1 item, 0 skipped, 1 warning -> <D>\staging\checklist.json (written)`, `  suspect_date_columns: 5 columns`, `exit 0` | cli | ✅ auto: 1 warning, `suspect_date_columns: 5 columns`, `exit 0` |
| 13 | On Windows, a staging file open in another program fails only its source and stays intact | `NEW; RUN --private-dir "$D" notes; cksum "$D/staging/notes.json"; rm "$D/notes/NotesExport-2.txt"; uv run --frozen python -c "import subprocess, sys; f = open(sys.argv[1]); sys.exit(subprocess.call([sys.executable, '-m', 'miles.extract', '--private-dir', sys.argv[2]]))" "$D/staging/notes.json" "$D"; echo "exit $?"; cksum "$D/staging/notes.json"; ls "$D/staging"` | After the first run and a checksum line: `notes: FAILED cannot write staging file (PermissionError) in <D>\staging`, the `reminders:` and `checklist:` lines of row 1 with `(written)`, `exit 1`, and the same checksum line again. Then only `checklist.json`, `notes.json`, `reminders.json` | cli | ✅ auto: notes `FAILED ... (PermissionError)`, other two `(written)`, `exit 1`, checksum identical, no extra files |
| 14 | A folder inside the repo that git doesn't ignore is refused, and nothing is created | `for P in . data/exports '~/exports'; do RUN --private-dir "$P"; done; ls -d staging data '~'; git status --short` | Three times `error: private folder <path> is inside the repository but not under a folder named "private"; nothing was read or written` and `exit 2`, where `<path>` is `<repo>`, `<repo>\data\exports` and `<repo>\~\exports`. Then three `No such file or directory` errors, for `staging`, `data` and `~`. `git status` lists none of the three | cli | ✅ auto: refused three times with `exit 2`, none of the three folders exist, `git status` empty |
| 15 | Other Windows spellings of a repo folder are refused too (the round 1 bug) | `W="$(cygpath -w "$PWD")"; RUN --private-dir "\\\\?\\$W\\data"; RUN --private-dir "\\\\localhost\\${W:0:1}\$${W:2}\\data"; ls -d data` (if `\\localhost\C$` can't be reached on this machine, the second part can't be tested) | Twice an `error: private folder` line that contains `is inside the repository but not under a folder named "private"; nothing was read or written`, each followed by `exit 2`. Then a `No such file or directory` error for `data` | cli | ✅ auto: both spellings refused with `exit 2` (the localhost share was reachable), `data` not created |
| 16 | Bad arguments are refused before anything runs | `NEW; RUN --private-dir "$D" sheets; RUN --private-dir "$D" --force; RUN --private-dir ''; RUN notes --private-dir "$D" checklist; ls "$D"` | Four times a text starting `usage: python -m miles.extract`, an error line and `exit 2`. The error lines contain, in order, `invalid choice: 'sheets'`, `unrecognized arguments: --force`, `argument --private-dir: the path is empty` and `unrecognized arguments: checklist`. Then only `notes`, `reminders`, `sheets` | cli | ✅ auto: four usage texts with the expected errors in order, `exit 2` each, no `staging` folder |
| 17 | A wrong setting that isn't needed doesn't block a run with `--private-dir` | `NEW; MILES_PORT=abc RUN --private-dir "$D" reminders` | `reminders: 5 files, 5 records, 0 skipped, 0 warnings -> <D>\staging\reminders.json (written)` and `exit 0` | cli | ✅ auto: 5 reminders records `(written)`, `exit 0` |
| 18 | The output holds nothing from the exports and is plain ASCII, also with a skipped file and a failed source | `NEW; printf 'no title line\n' > "$D/notes/Odd.txt"; rm "$D/sheets/"*; RUN --private-dir "$D" > "$D/out" 2>&1; cat "$D/out"; grep -c -e Example -e example -e ABCD -e EFGH -e NotesExport -e RemindersExport -e Odd.txt -e Recurring -e Another "$D/out"; LC_ALL=C tr -d '\r\n -~' < "$D/out" > "$D/left"; wc -c < "$D/left"` | `notes: 11 files, 10 records, 1 skipped, 1 warning` with `(written)`, `  encoding_repaired: 1`, the `reminders:` line of row 1, `checklist: FAILED no input files in <D>\sheets`, `exit 1`. Then `0` (no text from the exports) and `0` (no characters outside ASCII) | cli | ✅ auto: expected summary lines, `exit 1`, then `0` and `0` |
| 19 | A folder name with an accent is printed as an escape | `D="$(mktemp -d)/"$'caf\u00e9'; uv run --frozen python tests/build_synthetic_exports.py "$D"; RUN --private-dir "$D" reminders` | A `wrote synthetic exports to` line ending in `\caf\xe9`, then a `reminders: 5 files, 5 records, 0 skipped, 0 warnings` line with a path ending in `\caf\xe9\staging\reminders.json (written)`, then `exit 0` | cli | ✅ auto: both paths show the accent as an escape, as expected; 5 records, `exit 0` |
| 20 | The builder script refuses a folder inside the checkout and one that already holds exports | `uv run --frozen python tests/build_synthetic_exports.py tests/out; echo "exit $?"; ls -d tests/out; NEW; uv run --frozen python tests/build_synthetic_exports.py "$D"; echo "exit $?"` | `error: the folder is inside this checkout; nothing was written`, `exit 2`, a `No such file or directory` error for `tests/out`. After `NEW`: `error: the folder already holds one of: notes, reminders, sheets; nothing was written`, `exit 2` | cli | ✅ auto: both refusals as expected with `exit 2`, `tests/out` not created |
| 21 | The importers, settings, dependencies and shared test code are unchanged | `git fetch -q origin main; git diff --name-only origin/main...HEAD -- src pyproject.toml uv.lock .env.example tests/conftest.py tests/synthetic_exports` | Only `src/miles/extract/__main__.py` | cli | ✅ auto: that one file listed |
| 22 | The full quality gate passes on Windows | `npm run check; echo "exit $?"` | The last line is `exit 0`, and neither the Python nor the frontend test summary reports a failure | cli | ✅ auto: 466 Python and 9 frontend tests passed, last line `exit 0` |
| 23 | Git ignores the default staging folder | `git check-ignore private/staging/notes.json` (asks git about the path only; the file needn't exist) | `private/staging/notes.json` | cli | ✅ auto: printed `private/staging/notes.json` |

### Verification run

- Commit: 6af3866 · Date: 2026-12-14 · Result: PASS
- ✅ 23 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

### 6.3 What happens to these rows

**The Finish stage should not copy this table into `docs/TESTING_AND_EVALUATION.md`.** The issue gives the permanent section to #60 (T8), which can reuse rows 1, 2, 3, 5, 6 and 8 as they are. This file is deleted at the merge, so §7.2 adds a TODO entry that points #60 to it. No existing row in the permanent document changes.

## 7. Proposed doc changes

To apply at the Finish stage.

### 7.1 `docs/extract-package.md`

**Add after "How an importer uses it":**

> ## The import command
>
> `src/miles/extract/__main__.py` is what the owner runs (PR #78, issue #59):
>
> ```
> uv run python -m miles.extract [notes] [reminders] [checklist] [--private-dir PATH]
> ```
>
> No source named means all three. They always run in that order, once each. Source names must be together: `notes --private-dir X checklist` is refused. `main(argv) -> int` returns the exit code, so another entry point can call it.
>
> **Folders.** Input is `notes`, `reminders` and `sheets` under the private folder. Output is `staging/notes.json`, `staging/reminders.json` and `staging/checklist.json`. With `--private-dir`, settings aren't loaded at all, and a relative path starts from the current directory.
>
> **Folder check.** Before anything is read or written, `check_private_dir` makes sure that personal files can't land where git would track them. A folder inside the repo must be in or under one named exactly `private`, the name in `.gitignore` (a test pins that line). The resolved `staging` folder gets the same check, because it may be a link. The repo is recognised with `os.path.samefile` and not by comparing text, because Windows has several spellings of one path. The function reads the disk and may raise `OSError`, which `main` treats as a refusal. An empty `MILES_PRIVATE_DIR=` means the repo root, so it is refused too.
>
> **Failures.** Each source stands alone. A failed one prints `<name>: FAILED <reason> in <folder>`, keeps its staging file, and the others still run. An `OSError` or any other exception shows only its class name, because its message can quote an export. A checklist with no courses fails, so a blank sheet can't replace good staging.
>
> **Summary.** One line per source, then one line per warning code with its count. The checklist line counts courses that have a code, and all items including general ones. `suspect_date_columns` shows the number of columns and not of warnings. The output is ASCII and never holds text or file names from an export. Paths are printed in full.
>
> | Exit code | Meaning |
> |---|---|
> | 0 | Every requested source was staged and no file was skipped. Warnings don't matter |
> | 1 | A source failed, or a file was skipped, also when staging is `unchanged` |
> | 2 | Refused: bad arguments, settings, `.env` or private folder. Nothing was read or written |
>
> **Trying it out.** `uv run python tests/build_synthetic_exports.py <folder>` writes an invented set of all three exports to a folder outside the checkout. Then run the command with `--private-dir <folder>`.

**In "Known limits", replace** the first and last bullets with:

> - On Windows, `write_staging` raises `PermissionError` if the staging file is open in another program. The command reports that source as failed, and the old file stays intact.
> - The package has been tested with invented data only. The first proof against the real exports is the owner's first run of the command.

**and add:**

> - The folder check knows only the checkout it runs from. A folder inside another checkout or worktree counts as outside the repo. So does a network share whose own root is a subfolder of the repo.
> - Only the exact name `private` counts. `Private` is refused, although git on Windows ignores it too. `~` isn't expanded.
> - A notes or reminders run in which every file is skipped still overwrites staging, with no records. Put the right exports back and run it again.
> - A checklist with only general items, or with one stray label (read as a course), is written with exit code 0. The counts show it.
> - The builder script compares path text in its own inside-the-checkout check. It handles invented data only.

### 7.2 `docs/TODO.md`

**Remove** from "Data extraction (ML-03)", because the command handles them:

- "#59: handle `OSError` from `write_staging`."
- "#59: handle `OSError` from `import_notes` and `import_reminders`."
- "#59: don't let a blank checklist file overwrite good staging."
- "#59: calling `import_checklist`."
- "#59: show the `suspect_date_columns` count in the summary."

**Replace** the two `MILES_PRIVATE_DIR` entries in "Core platform (ML-01)" ("Empty `MILES_DB_PATH=` points at the repo root folder" and "A `MILES_PRIVATE_DIR` inside the repo but outside `private/` isn't gitignored") with:

> - **Empty `MILES_DB_PATH=` points at the repo root folder.** It becomes `Path(".")`, which resolves to the repo root directory instead of raising an error, so opening the database fails later and confusingly. No test covers it. Reject it in the `Settings` validator, or handle it with T7's startup errors (#26). (From PR #35.)
> - **`Settings` accepts an unsafe `MILES_PRIVATE_DIR`.** An empty value means the repo root, and a value such as `data/exports` or `~/exports` (`~` isn't expanded) means a folder in the public repo that git doesn't ignore. The import command refuses all of these with `check_private_dir`, but the check lives only there. Any other code that reads or writes `private_dir` needs the same check. (From PR #62 and PR #78.)

**Add** to "Data extraction (ML-03)":

> - **#60: reuse the manual rows from PR #78.** They were run against the command and are in `docs/summaries/PR78_import-command.md`, deleted at the merge but still in the PR's commits. Rows 1, 2, 3, 5, 6 and 8 cover what the permanent section needs. (From PR #78.)
> - **Owner to decide: keep old staging when every file is skipped?** Today a notes or reminders run that can't read any file replaces good staging with a document that has no records. The skipped file names are listed only there. Failing the source instead would keep the old file. (From PR #78.)
> - **A nearly empty checklist can replace good staging.** Only general items, or one stray label read as a course, is enough to pass the "no courses" guard. Compare the counts in the summary. (From PR #78.)
> - **Gaps in the private folder check.** It doesn't recognise another checkout or worktree of this repo, or a network share whose root is a subfolder of the repo. (From PR #78.)
> - **Unexpected import errors show only a class name.** The message is hidden because it can quote an export. To see it, call the importer by hand, and don't paste the result in public. (From PR #78.)

**Leave open**, for the owner's first real run: the entries on the real exports (PR #63), `✓` and `◦` (PR #66), the checklist counts (PR #67) and the Reminders layout (PR #65). Also leave the checklist format assumptions (PR #67), but drop "before #59 builds on them": the command doesn't depend on them.

### 7.3 `README.md`, "Backend conventions"

**Replace** the first sentence of "Extract package" with:

> `uv run python -m miles.extract` runs the one-off import. `miles.extract` modules take explicit paths; only its `__main__` may call `load_settings()`, resolves `private_dir` and refuses one that git doesn't ignore (`tests/test_extract_guard.py` enforces the first part).

**In "Settings are passed, never global",** add `python -m miles.extract` to the top-level entry points in brackets.

### 7.4 `docs/extract-checklist.md` (not in the plan)

One sentence goes out of date. In "Known limits", **Blank file**, replace "The import command (#59) must not let that replace good staging." with:

> The import command refuses to write a document with no courses, so it can't replace good staging.

## 8. Ready to merge?

**Yes, once the owner has gone through §1.1.** The command does what the issue asks, the round 1 privacy bug is fixed and tested, and CI passes.

**Possible change before the merge, not required:** make a run in which every file is skipped fail and keep the old staging file (§3.4). That is the safer choice for stored data, but the skipped file names would then have to be shown some other way.
