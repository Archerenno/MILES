# ML-03 One-off data extraction: Tasks

Scope: plan/epics/issue-4-one-off-data-extraction/scope.md

## T1: Private-folder setting (MILES_PRIVATE_DIR) with test isolation, .env.example and pinned config tests
- Depends on: none
- Risk: med
- Issue: #53

### Description
Adds the one setting the import command needs and makes the test suite redirect it, so no later test can reach the real `private/` folder (scope §3.2, hazards 2, 23, 26, 27). Kept small and separate because it changes shared settings and the suite-wide isolation fixture.

Delivers:
- `Settings.private_dir` (`MILES_PRIVATE_DIR`, default `private`). A relative value resolves against the repo root, the same way as `db_path`. `db_path` keeps its own default and is not derived from it.
- `.env.example` gains `MILES_PRIVATE_DIR=private`.
- `tests/conftest.py`: the autouse fixture also sets `MILES_PRIVATE_DIR` to a folder inside `tmp_path`. One added line.
- `tests/test_config.py`: the two exact-set tests list the new field and key, plus tests for the default, a relative and an absolute value.
- `tests/test_isolation.py`: `private_dir` is inside `tmp_path` and outside the real `private/`.
- README "Backend conventions": the setting, and the rule that only an entry point resolves it.

Acceptance criteria:
- `load_settings()` in a test returns a `private_dir` under that test's `tmp_path` (part of O9).
- With no environment or `.env`, `private_dir` is `<repo root>/private`.
- Importing `miles.config` still reads nothing. `uv.lock` is unchanged.
- `npm run check` passes.

### Start prompt
Goal: add the `private_dir` setting to MILES and extend test isolation to cover it.

Read scope §2.1, §3.2 and §6 hazards 2, 23, 26, 27. Key files: `src/miles/config.py`, `.env.example`, `tests/conftest.py`, `tests/test_config.py`, `tests/test_isolation.py`, README "Backend conventions".

Constraints:
- Follow the existing `db_path` pattern: join against `find_repo_root()`, no `Path.resolve()`, nothing on disk touched.
- PR #50 (#22 storage core) edits `tests/conftest.py` too. Add one line to the autouse fixture and nothing else there. If #50 has merged, rebase onto it and keep its changes.
- The folder names under `private_dir` (`notes`, `reminders`, `sheets`, `staging`) are fixed constants of the extract package, not settings. Don't add them here.
- Don't re-lock. Synthetic data only. Don't touch `.claude/`.

NOT part of this task: the `miles.extract` package, the command and its no-argument guard test (T7), the owner's guide (T8).

## T2: Extract package base: tolerant decoding, line splitting, export dates, file ordering, staging envelope and atomic writer
- Depends on: none
- Risk: med
- Issue: #54

### Description
Creates `src/miles/extract/` with the shared pieces all three importers and the command use (scope §3.1, §3.4, §3.5). It lands first so T3, T4 and T5 can run in parallel against one contract.

Delivers:
- `text` module (§3.5): decode bytes as UTF-8, drop a BOM, repair each invalid sequence as cp1252 or U+FFFD and report the number of repaired bytes; normalise CRLF and lone CR to LF; split on LF only; parse `D Mon YYYY at H:MM AM|PM` with any whitespace run (U+202F, U+00A0) as a space, a fixed English month table and no locale use; list a folder's export files by suffix, ordered by stem then trailing `-<n>` (no number counts as 1).
- `staging` module (§3.4): pydantic models for the common envelope parts (`schema_version`, `source`, `skipped`, `warnings`), date formatting (`YYYY-MM-DDTHH:MM`, `YYYY-MM-DD`), an exception an importer raises when its source fails (missing folder, no matching files) carrying an ASCII reason with no export content, and the writer: UTF-8, no BOM, LF, two-space indent, non-ASCII as itself, fixed key order, final newline, temp file in the target folder then `os.replace`, folder created if needed, no write when bytes are equal. It returns `written` or `unchanged`.
- A guard test: no module in `miles.extract` except `__main__` refers to `load_settings` or `find_repo_root` (§3.2).
- A shared test helper location for synthetic exports written as bytes into `tmp_path`, with one module per source added by later tasks.

Acceptance criteria:
- Dates with U+202F and with an ordinary space both parse (O10). An unparseable value gives None.
- A line holding U+2028 stays one line (O12). BOM and CRLF input reads the same as plain input, and invalid bytes are repaired without disturbing the valid text around them (O14).
- `Export.txt`, `Export-2.txt`, `Export-10.txt` come in that order (O15).
- Writing the same document twice leaves the bytes identical and reports `unchanged` (part of O4). A failed write leaves the old file intact.
- `npm run check` passes on Windows and CI.

### Start prompt
Goal: build the shared base of the `miles.extract` package: text handling and the staging writer. No importer and no command yet.

Read scope §3.1, §3.4, §3.5, §3.9, §4 and §6 hazards 5 to 12, 20, 34. Key files: new `src/miles/extract/__init__.py`, `text.py`, `staging.py`, and tests under `tests/`.

Constraints:
- Everything takes explicit paths or values. Nothing here imports `miles.config` or `miles.db`. Importing the package reads nothing.
- Never use `str.splitlines()`. Open files as bytes. Standard library and pydantic only, no new dependency, `uv.lock` unchanged.
- Fixtures are bytes built in test code. Don't commit fixture files, and name no folder `private` (hazards 11, 12).
- Keep the public names small and documented: T3 to T5 code against them in parallel. Record and document models for each source belong in that source's own module, not in `staging.py`, so parallel PRs don't edit the same file.
- The staging document holds no run time, absolute path or machine detail.
- All fixture values are invented.

NOT part of this task: the `private_dir` setting (T1), the importers (T3 to T6), `__main__`, argument parsing, console summary and exit codes (T7), docs (T8).

## T3: Apple Notes importer: header, verbatim body and parsed lines view
- Depends on: T2
- Risk: low
- Issue: #55

### Description
Adds the Notes importer (scope §3.6): a pure function from an input folder to the `apple_notes` staging document. It covers observables O10 to O15.

Delivers:
- `miles.extract.notes`: reads every `*.txt` directly in the folder in numeric file order, and builds the document with `records`, `skipped` and `warnings`.
- Parsing per §3.6: line 1 `# <title>` (otherwise skipped as `missing_header`); `<Word>: <value>` header lines filling `folder`, `created`, `modified`, with any other label in `extra_headers`; one blank line dropped; the rest is `body`, verbatim, with only one final newline removed.
- The `lines` view: `text`, `bullet`, `check`, `numbered`, `blank` per the §3.6 table, with no nesting level.
- Record fields as in the §3.6 example, including `id` (the file name) and `encoding_repaired`. Warnings `date_unparsed` and `encoding_repaired`.
- The Notes module of the synthetic-export builder.

Acceptance criteria:
- O10: header fields are read, and both date spellings give `2031-06-03T19:02`.
- O11: a `Source:` header with no dates gives null dates and the extra header. A title-only note has an empty body. Two notes with the same title both appear with different ids.
- O12: trailing spaces, U+2028, U+00A0 and blank spacer lines survive in `body`.
- O13: each marker (`⁃`, `•`, `◦`, `✓`, `–`, `-`, `1.`) is recognised in each layout variant from §2.5. `✓` is checked and `◦` unchecked.
- O14: a file with invalid UTF-8 is imported, flagged, and its bullets and date read correctly.
- O15: records are in numeric file order.
- A missing folder or one with no `.txt` files raises the source-failed exception from T2.
- `npm run check` passes.

### Start prompt
Goal: implement the Apple Notes importer in `src/miles/extract/notes.py` on top of the merged T2 base.

Read scope §2.5 (the real layout, the only source for it), §3.4, §3.6, §3.9 and §6 hazards 1, 3, 5, 6, 31, 32. Read the merged `src/miles/extract/text.py` and `staging.py` first and use their helpers. Don't reimplement decoding, line splitting, date parsing or file ordering.

Constraints:
- The importer takes the input folder path and returns the document model. It writes nothing, prints nothing and doesn't call `load_settings()` or `find_repo_root()`.
- Define the Notes record and document models in `notes.py`. Don't edit `staging.py` or `text.py` unless a bug blocks you (T4 and T5 run in parallel).
- `body` is the source of truth and is never trimmed or interpreted. A title ending in `…` is kept as written.
- Fixtures are bytes built by test code into `tmp_path`, and must include U+202F in dates, U+2028 in a body line and invalid UTF-8. Every value is invented. You have no access to the real exports.
- No new dependency.

NOT part of this task: the command, summary and exit codes (T7), Reminders (T4), the checklist (T5, T6), joining a truncated title to its body, nesting levels.

## T4: Apple Reminders importer: fixed-order fields, list positions, parent links and repeat flags
- Depends on: T2
- Risk: low
- Issue: #56

### Description
Adds the Reminders importer (scope §3.7): a pure function from an input folder to the `apple_reminders` staging document. It covers observables O16 to O21.

Delivers:
- `miles.extract.reminders`: reads every `*.txt` directly in the folder in numeric file order.
- Parsing by the fixed label order of §3.7: `=== REMINDER`, then `List:`, `Title:`, `Due:`, `Created:`, `Tags:` (continuing until the first `Parent:` line), `Parent:`, then `Notes:` to the end of the file. A file that doesn't fit is skipped as `bad_layout`.
- Record fields as in the §3.7 example: `id`, `position`, `list`, `list_position`, `title`, `due_date`, `due_time`, `created`, `tags`, `parent_title`, `parent_id`, `notes`, `completed` (always false), `repeat` (always null), `repeat_unknown`, `encoding_repaired`.
- Parent resolution within the same list, with `parent_ambiguous` (nearest earlier match taken) and `parent_not_found` warnings.
- The Reminders module of the synthetic-export builder.

Acceptance criteria:
- O16: a file with no final newline gives a full record. Blank `Due:`, `Tags:`, `Parent:` and `Notes:` give null, an empty list or an empty string as §3.7 states.
- O17: multi-line tags become a list. Multi-line notes stay one text, including a notes line that looks like a field label.
- O18: a 12:00 AM due value gives `due_date` only. Another time also fills `due_time`.
- O19: order is numeric, and `list_position` is right when lists are interleaved.
- O20: a child's `parent_id` is the matching reminder in the same list. A parent title with no match leaves it null with a warning.
- O21: `repeat` is null everywhere. `repeat_unknown` is true only for the list named `recurring` (case and surrounding spaces ignored), with or without a due date.
- A missing folder or one with no `.txt` files raises the source-failed exception from T2.
- `npm run check` passes.

### Start prompt
Goal: implement the Apple Reminders importer in `src/miles/extract/reminders.py` on top of the merged T2 base.

Read scope §2.6 (the real layout, the only source for it), §3.4, §3.7, §3.9 and §6 hazards 1, 3, 5, 6, 10, 18. Read the merged `src/miles/extract/text.py` and `staging.py` first and use their helpers.

Constraints:
- The importer takes the input folder path and returns the document model. It writes nothing, prints nothing and doesn't call `load_settings()` or `find_repo_root()`.
- Define the Reminders record and document models in `reminders.py`. Don't edit `staging.py` or `text.py` unless a bug blocks you (T3 and T5 run in parallel).
- Rely on label order, not on spotting labels anywhere. Don't rely on a parent being adjacent to its children.
- The recurring list name is a constant. `repeat_unknown` is never derived from the due date.
- Fixtures are bytes built by test code into `tmp_path`, with U+202F in dates and no final newline. Every list name, title and tag is invented. You have no access to the real exports.
- No new dependency.

NOT part of this task: the command, summary and exit codes (T7), Notes (T3), the checklist (T5, T6), matching records between two exports (ML-04).

## T5: Course checklist importer: latest-semester file, courses, sections, items, marks and column list
- Depends on: T2
- Risk: med
- Issue: #57

### Description
Adds the course checklist importer (scope §3.8) up to, but not including, the suspect-date detection, which T6 isolates. It covers observables O22 to O26 and O28.

Delivers:
- `miles.extract.checklist`: picks the CSV with the highest `YYSn` code in a name part split on ` - `. Files without a code are ignored with a `no_semester_code` warning. The source fails if no file has a code or two share the highest.
- Reading: T2 decoding, then the `csv` module, short rows padded, column 0 the label, row 1 the date row.
- Row classification per the §3.8 table: spacer, legend, course row, section row (`pre lecture`, `lecture`, `post lecture`, case ignored, hyphens as spaces), item row. A1 handling for both layouts. Course-level items (`tutorial`, `assignment`, `test`, optional number) end the current section for the rest of the block.
- Cells: `TRUE`, `FALSE`, blank, and `unexpected_cell` otherwise. `marks_on_heading_row` warning. `optional` flag from the whole word.
- `columns` listing each column that has a heading or a mark. Marks refer to a column by index. A `D/M` heading plus the year from the code gives `date`. A heading that isn't `D/M` gives `date: null, suspect: true`. All other columns have `suspect: false` in this task.
- The document as in §3.8 (`source_file`, `semester`, `year`, `columns`, `courses`, `skipped`, `warnings`) and the checklist module of the synthetic-export builder.

Acceptance criteria:
- O22: only the highest-code file is read. The others aren't mentioned in the document.
- O23: with a blank A1, rows before the first spacer are items of a course with `code: null` and no section.
- O24: tutorial, assignment and test rows are items with `section: null`. One with no ticks has empty `marks`, and later rows aren't placed under it.
- O25: `TRUE`, `FALSE` and blank stay distinct.
- O26: heading `4/8` in a `31S2` file gives `2031-08-04`.
- O28: legend and spacer rows give no items. CRLF and a missing final newline read correctly.
- `npm run check` passes.

### Start prompt
Goal: implement the course checklist importer in `src/miles/extract/checklist.py` on the merged T2 base, without suspect-column detection.

Read scope §2.7 (the real layout, the only source for it), §3.4, §3.8, §3.9 and §6 hazards 1, 3, 9, 11, 14 to 17, 28, 30. Read the merged `text.py` and `staging.py` first and use their helpers.

Constraints:
- The importer takes the input folder path and returns the document model. It writes nothing, prints nothing and doesn't call `load_settings()` or `find_repo_root()`.
- Define the checklist models in `checklist.py`. Don't edit `staging.py` or `text.py` unless a bug blocks you (T3 and T4 run in parallel).
- A labelled row with no ticks never becomes a section unless its name is one of the three section names.
- Keep date assignment in one function that T6 can extend. Don't guess at suspect columns here.
- Fixtures are CRLF bytes built by test code into `tmp_path`. Course codes, labels and file names are invented. You have no access to the real sheets.
- No new dependency.

NOT part of this task: the trusted-run and suspect-column rule and the `suspect_date_columns` warning (T6), the command (T7), reading older semester files, correcting dates.

## T6: Course checklist: flag suspect leading date columns and keep their marks
- Depends on: T5
- Risk: med
- Issue: #58

### Description
Adds the one inferred rule of the checklist importer: finding the trusted run of date columns and flagging everything before it (scope §3.8 "Dates", hazards 13, 29). It is separate from T5 because it changes which dates reach staging on the strength of an unconfirmed assumption (open questions 1 and 5), so it may be rated higher and shouldn't hold up the rest of the importer. It covers observable O27.

Delivers:
- The trusted run: the longest run of columns reaching the last column in which every date is a weekday, each date is later than the one before, and no step is more than 21 days.
- Every column before that run is suspect: `date: null`, `suspect: true`, `heading` kept as written. Its marks are kept unchanged.
- A `suspect_date_columns` warning whose detail is the count, as in the §3.8 example.
- Synthetic-builder support for a sheet with five wrong leading headings.

Acceptance criteria:
- O27: five leading columns whose headings are months earlier than, or duplicates of, the sixth onwards are kept with their marks and raw heading, have no date and are flagged. Marks from two columns with the same heading stay separate.
- A sheet whose headings are all in order on weekdays has no suspect column and no warning (O26 still holds).
- A leading heading that falls on a weekend in the semester's year is suspect.
- A gap of more than 21 days marks every earlier column suspect, and one of exactly 21 days does not.
- A heading that isn't `D/M` stays `date: null, suspect: true`, as in T5.
- `npm run check` passes.

### Start prompt
Goal: extend the merged checklist importer (`src/miles/extract/checklist.py`) with suspect-column detection for date headings.

Read scope §2.7 "Dates" and "The first five date headings are wrong", §3.8 "Columns", "Dates" and the rejected options, and §6 hazards 13 and 29. Read the merged `checklist.py` and its tests first.

Constraints:
- Change only the date assignment and the warning. Row classification, marks and file choice stay as T5 left them.
- Don't correct a suspect heading to a guessed date and don't drop the column. A null date can't be mistaken for a real one, and that is the point.
- Marks stay keyed by column index.
- The 21-day limit is a named constant, with a comment that it is an assumption awaiting the owner's answer.
- The year comes from the semester code. Weekday checks use that year.
- Fixtures are bytes built by test code into `tmp_path`, with invented values only.
- No new dependency.

NOT part of this task: anything in Notes or Reminders, the command and its summary (T7), a setting or option for the limit.

## T7: Import command `python -m miles.extract`: source selection, --private-dir, safe per-source runs, ASCII summary and exit codes
- Depends on: T1, T3, T4, T6
- Risk: med
- Issue: #59

### Description
Adds the command the owner runs (scope §3.3) and ties the three importers to the staging writer. It covers observables O1 to O9.

Delivers:
- `src/miles/extract/__main__.py` with `main(argv) -> int`: optional source names `notes`, `reminders`, `checklist` (none means all) and `--private-dir PATH` (relative to the current directory). Without the option it uses `load_settings().private_dir`.
- Fixed folders under the private folder: `notes`, `reminders`, `sheets` in, `staging/notes.json`, `reminders.json`, `checklist.json` out.
- Each source runs on its own. On success its staging file is written or reported `unchanged`. On failure its existing staging file is untouched and the other sources still run.
- The summary of §3.3: one line per source plus warning counts by code. Plain ASCII; counts, codes and output paths only.
- Exit codes: 0, 1 (a source failed or a file was skipped), 2 (bad arguments, or settings that fail validation, with a one-line message and no traceback).
- The synthetic-export builder made runnable as a script that writes a full set of exports into a given folder.
- If the `miles` console script (#26) exists by now, a `docs/TODO.md` entry for adding a subcommand that calls `main`.

Acceptance criteria:
- O1 to O3: a no-argument run, a run with named sources (other staging files untouched) and `--private-dir`.
- O4: a second run leaves every staging file byte-identical and reports `unchanged`.
- O5: after an input file is removed, its record is gone.
- O6: a missing or empty input folder gives a one-line failure, old staging kept, other sources run, exit 1.
- O7: an unparseable file is listed under `skipped`, the rest are staged, exit 1.
- O8: the output is ASCII and holds no title, body text, list name, tag, course code or input file name from the fixtures.
- O9: a no-argument run inside a test reads and writes only under `tmp_path`.
- `npm run check` passes on Windows and CI.

### Start prompt
Goal: add the `python -m miles.extract` entry point that runs the merged importers and writes staging.

Read scope §1.3 (O1 to O9), §2.2, §3.2, §3.3, §3.4, §4 and §6 hazards 1, 2, 4, 9, 19 to 21, 24, 33. Read the merged `src/miles/extract/` modules, `src/miles/config.py` and `tests/conftest.py` first.

Constraints:
- Only `__main__` calls `load_settings()`. Importers and the writer keep taking explicit paths. Extend the T2 guard test if needed, don't weaken it.
- Don't add `[project.scripts]` or `src/miles/cli.py`, even if #26 has merged. Don't touch `pyproject.toml` or `uv.lock`.
- Never print text taken from inside an export or an input file name. Failure messages carry a reason code and the folder path only.
- Tests rely on the T1 fixture for the no-argument run. Never point a test or the builder script at a real `private/`. Assert O8 against the fixture's own invented strings.
- The checklist has no `records`. Choose its summary counts and state them in the plan.
- Catch the settings `ValidationError` and print one line.

NOT part of this task: changes to parsing rules (T3 to T6), the owner's guide and the manual-testing section (T8), options beyond those in §3.3 (dry run, verbose, per-source paths).

## T8: Owner's export guide (docs/setup/data-export.md) and the manual-testing section for the import command
- Depends on: T7
- Risk: low
- Issue: #60

### Description
Documents how the owner produces each export and runs the import, and records how to check the feature by hand (scope §3.10). It covers observable O29 and the Windows run that CI can't cover (§4 item 5).

Delivers:
- `docs/setup/data-export.md`, in the style of `docs/setup/calendar-credentials.md`, as short numbered lists:
  - the Notes Shortcut (Find Notes, save each note as its own `.txt`, header as in §2.5) into `private/notes/`;
  - the Reminders Shortcut (Find Reminders where not completed, limit off, repeat with each, one Text action and one file per reminder, the seven fields in the §2.6 order) into `private/reminders/`;
  - the sheet download (File, Download, CSV, once per tab, keeping Google's file name) into `private/sheets/`;
  - placing the Structured export untouched in `private/archive/structured/`;
  - running `uv run python -m miles.extract`, what the summary and exit codes mean, and where staging is written;
  - a later catch-up export goes in its own dated folder with `notes/` and `reminders/` inside, run with `--private-dir`, so the first staging isn't overwritten (hazards 21, 35).
- `docs/TESTING_AND_EVALUATION.md`: a new numbered manual-testing section with `cli` rows that build synthetic exports into a temporary folder with the builder script and run the command with `--private-dir`: full run, re-run unchanged, named source, removed file, missing folder, skipped file.
- README "Backend conventions": one line on the command, if T1 and T7 left it out.

Acceptance criteria:
- O29: the guide exists and covers the Notes Shortcut, the Reminders Shortcut, the sheet CSV download, where the Structured export is archived and how to run the command.
- Every example value in the guide and the testing section is invented.
- Every manual-testing row runs as written on Windows against the merged command, using a temporary folder and never the real `private/`.
- `npm run check` passes.

### Start prompt
Goal: write the owner's data-export guide and the manual-testing section for the merged import command.

Read scope §2.5, §2.6, §2.7 (file naming only), §2.9, §3.3, §3.10, §4 item 4 and §6 hazards 1, 4, 21, 33, 35. Key files: `docs/setup/calendar-credentials.md` (style), `docs/TESTING_AND_EVALUATION.md` (section and `Mode` column format), the README, and the merged `src/miles/extract/__main__.py` and builder script for the exact command lines and output.

Constraints:
- Docs only. No code changes beyond a doc typo fix.
- The Shortcut steps are written from the scope, untested on a phone. Say in the guide that the owner should check them against the Shortcuts actually used.
- Keep each procedure short (rule 7): few steps, nothing re-entered.
- No real title, list name, tag, course code or file name anywhere. Manual rows are `cli` mode and create their own synthetic exports.
- #31 will edit the README and add `docs/architecture.md`. Keep any README change to one or two lines.
- Warn against pointing `--private-dir` at a folder inside the repo that isn't gitignored.

NOT part of this task: building or distributing the Shortcuts, browser automation of iCloud, importing the Structured history, a `miles` subcommand (#26).
