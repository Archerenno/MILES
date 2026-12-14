# ML-03 One-off data extraction: Scope

Source: GitHub issue #4 "ML-03: One-off data extraction" (`Depends on: #21`, closed). Milestone M1.

> This file is public. Every example value below is invented. Layout facts marked **(checked)** were measured on the real exports on 2026-12-13 with scripts that reported only structure. Task agents work in worktrees without `private/`, so this document is their only source for the real layouts.

## 1. Problem and outcome

### 1.1 Problem

The owner's systems, lists and course checklist live in Apple Notes, Apple Reminders and a Google Sheet. Raw exports of all three sit in `private/`, each in its own loose text or CSV layout. Nothing in MILES can read them, so migration (ML-04, #10) has nothing to work from.

### 1.2 Outcome

After this feature the owner runs one command with no arguments:

```
uv run python -m miles.extract
```

It reads `private/notes/`, `private/reminders/` and `private/sheets/`, and writes three normalised JSON files to `private/staging/`: `notes.json`, `reminders.json` and `checklist.json`. It prints a short summary of counts. Running it again over the same exports changes nothing. A short guide in `docs/setup/` tells the owner how to produce each export.

The staging files are the contract ML-04 reads. They are private and never committed.

### 1.3 How to observe that it works

Every check below uses synthetic exports written by test code into a temporary folder. Where the real layout (§2.5 to §2.7) differs from the issue text, the real layout wins and a synthetic example covers it.

**Command and shared behaviour**

- O1. With no arguments, the command reads the three input folders under the configured private folder and writes the three staging files under its `staging/` folder, creating that folder if needed. Exit code 0.
- O2. Naming sources (`notes`, `reminders`, `checklist`, any combination) runs only those. The other staging files are not touched.
- O3. `--private-dir <path>` uses that folder for both input and output in place of the configured one.
- O4. A second run over unchanged input leaves every staging file byte-identical and reports each as `unchanged`.
- O5. After an input file is removed or renamed, the next run's staging file has no record for it (no orphans).
- O6. A source whose input folder is missing or holds no matching files fails with a one-line message, its existing staging file is left as it was, the other sources still run, and the exit code is 1.
- O7. A file that can't be parsed is skipped and listed under `skipped` in the staging file. The other files are still staged, and the exit code is 1.
- O8. The console output is plain ASCII and contains counts, warning codes and the output paths only: no titles, body text, list names, tags, course codes or input file names.
- O9. The test suite passes when run from a checkout that has a real `private/` folder, without reading or writing anything in it. A no-argument run inside a test reads and writes only under that test's `tmp_path`.

**Notes**

- O10. A note with `# Title`, `Folder:`, `Created:`, `Modified:`, a blank line and a body produces a record with those fields. Dates written as `3 Jun 2031 at 7:02<U+202F>PM` (narrow no-break space) and with an ordinary space both parse to `2031-06-03T19:02`.
- O11. A note with a `Source:` header line and no dates is imported with `created` and `modified` null and the extra header kept. A note with only a title is imported with an empty body. Two notes with the same title both appear, with different ids.
- O12. The body is kept verbatim, including trailing spaces, U+2028, U+00A0 and blank spacer lines. A line holding U+2028 stays one line.
- O13. Bullet lines with `⁃`, `•`, `◦`, `✓`, `–`, `-` and `1.` are recognised in each layout variant from §2.5 (leading tab or none, one or two tabs or a space after the marker). `✓` gives a ticked checklist item and `◦` an unticked one.
- O14. A file with bytes that are not valid UTF-8 is still imported: the valid parts (including bullets and the date) are read correctly, the bad bytes are repaired, and the record is flagged. A file with a UTF-8 BOM or CRLF newlines reads the same as one without.
- O15. Records are in numeric file order (`NotesExport.txt`, `-2`, ..., `-10`), not text order.

**Reminders**

- O16. A file in the §2.6 layout, with no newline at the end, produces a record with list, title, due, created, tags, parent and notes. Blank `Due:`, `Tags:`, `Parent:` and `Notes:` give null or empty values.
- O17. Tags spread over several lines become a list. Notes spread over several lines are kept as one text, including a notes line that looks like a field label.
- O18. A due value at 12:00 AM is stored as a date with no time.
- O19. Order is numeric by file number, and each record has its position within its own list even when lists are interleaved in file order.
- O20. A child's parent is resolved to the id of the matching reminder in the same list. A parent title that matches nothing leaves the link empty with a warning.
- O21. Every record has `repeat` null. Records in the recurring list have `repeat_unknown` true, and all others false, whether or not they have a due date.

**Course checklist**

- O22. Given several CSVs named `<title> - <YYSn> - <text>.csv`, only the one with the highest semester code is read. The others are untouched and are not mentioned in the staging file.
- O23. With a blank A1 cell, labelled rows before the first blank row become general items with no course and no section. After a blank row, the first labelled row starts a course.
- O24. Pre-lecture, lecture and post-lecture rows are sections. Tutorial, assignment and test rows are items of the course with no section, not sections and not post-lecture items. An assignment or test row with no ticks is an item with no marks, and the rows after it are not placed under it.
- O25. `TRUE` gives a done mark, `FALSE` a not-done mark and a blank cell no mark at all.
- O26. A heading `4/8` in a file with semester code `31S2` becomes `2031-08-04`.
- O27. Five leading columns whose headings are months earlier than, or duplicates of, the sixth onwards are kept with their marks and raw heading, have no date, and are flagged as suspect. Marks from two columns with the same heading stay separate.
- O28. Legend rows (blank first cell, text further along) and blank spacer rows produce no items. CRLF row endings and a missing final newline read correctly. A label containing the word "optional" sets the item's optional flag.

**Docs**

- O29. `docs/setup/data-export.md` exists and covers the Notes Shortcut, the Reminders Shortcut, the sheet CSV download, where the Structured export is archived, and how to run the command.

### 1.4 Independently verifiable parts

The feature has a shared base and three importers that don't depend on each other:

- shared base: the private-folder setting and its test isolation, text decoding and date parsing, the staging writer, and the command;
- the Notes importer;
- the Reminders importer;
- the course checklist importer;
- the owner's export guide and the manual-testing section.

## 2. Codebase context and integration points

### 2.1 State of the code on `origin/main`

Only project setup (#20), settings and test isolation (#21) and the frontend scaffold (#28) have merged. There is no importer, parser, staging format, CLI, database or API. This feature needs no database, API or UI.

| Integration point | What exists | What it means here |
|---|---|---|
| `src/miles/` | `__init__.py` (version from package metadata) and `config.py`. `src/` layout, installed editable by `uv sync`. | Importer code is new modules in this package. There is no `__main__` or CLI precedent yet. |
| `src/miles/config.py` | `Settings` (pydantic-settings, prefix `MILES_`) with exactly two fields: `db_path` (default `private/miles.db`) and `port`. Relative `db_path` resolves against `find_repo_root()` (nearest ancestor holding `pyproject.toml`), never the cwd. `load_settings(env_file=...)` builds it. | There is **no setting for the private folder**, the export folders or staging. `find_repo_root()` is reusable. Adding a field has the knock-on effects below. |
| `tests/test_config.py` | `test_settings_has_exactly_db_path_and_port` asserts the exact field set. `test_env_example_matches_settings_defaults` asserts the exact keys in `.env.example`. | Adding a setting means updating both tests, `.env.example` and `tests/conftest.py` together. |
| `tests/conftest.py` | Autouse fixture clears `MILES_*`, points `MILES_DB_PATH` into `tmp_path` and disables the default `.env`. `settings` fixture. | It isolates the **database path only**. A path derived from `find_repo_root() / "private"` would still reach the real folder in a test. |
| `tests/test_isolation.py` | Asserts settings paths stay outside the real `private/`. | Pattern to follow for any new path. |
| `tests/test_no_toplevel_webview.py` | AST scan of `src` and `tests`. | No effect unless `webview` is imported. |
| `pyproject.toml`, `uv.lock` | Runtime: fastapi, uvicorn, sqlmodel, alembic, pydantic-settings, pywebview. Dev: ruff, pytest, httpx. No `[project.scripts]`. | `pydantic` is already available. `csv`, `json`, `re`, `datetime`, `argparse` are stdlib. CSV and text parsing need no new dependency. |
| `.github/workflows/ci.yml` | `backend` job on **Linux only**: `uv sync --locked`, ruff check, ruff format check, pytest. | The owner runs on Windows, so encoding, newline and path behaviour there is not covered by CI. |
| `package.json` | `npm run check` runs lint, tests and frontend build. | Local gate for every task. |
| `.gitignore` | Ignores `private/`, `state/`, `*.db`, and others, **at any depth**. | See hazard 12. |
| `.gitattributes` | `* text=auto eol=lf`. | See hazard 11. |

Conventions (README "Backend conventions"):
- Only top-level entry points call `load_settings()`. Everything else takes a `Settings` argument or explicit paths. Importing a module reads nothing.
- Ruff rules `E, F, I, B, UP`, line length 88. Python 3.15.
- Don't re-lock unless changing dependencies.
- Tests use synthetic data only.

Planned dependency direction from ML-01 (`plan/epics/issue-2-core-platform/scope.md` §3.2): `config` ← `db` ← `api` ← entry points.

### 2.2 Entry point: the `miles` script and #26

- #26 (T7, open, blocked on #24) adds the `miles` console script in `[project.scripts]` with `src/miles/cli.py` and a `serve` mode. It says explicitly that it adds no import command.
- The ML-01 scope (§3.7) describes the single `miles` script as "an obvious place for the import command ML-03 will add".
- Issue #4 says: if #26 hasn't merged, make the command runnable as `uv run python -m ...` and don't create the `miles` script here. As of writing it has not merged.
- `docs/TODO.md` notes that `load_settings()` raises a raw `ValidationError` on a bad value; #26 is due to make that friendly for `miles serve`.

### 2.3 Parallel work (don't touch)

- **#22 storage core** (PR #50, sibling worktree): adds `src/miles/db/` and an `engine` fixture plus imports in `tests/conftest.py`. Its guard `tests/test_db_imports.py` limits what `miles.db` may import. Overlap risk: only `tests/conftest.py`, if this feature edits it too.
- **#29 app shell frame**: frontend only. No overlap.
- **#26** will edit `pyproject.toml` (`[project.scripts]`), and **#31** (T12) will edit the README and add `docs/architecture.md`. Both are possible doc or config merge conflicts.

### 2.4 Where the data lives

`private/` is at the root of the owner's main checkout and is gitignored. Current relevant contents **(checked)**:

| Path | State |
|---|---|
| `private/notes/` | About 300 `.txt` files, flat |
| `private/reminders/` | Over 300 `.txt` files, flat |
| `private/sheets/` | 6 `.csv` files, one per semester, flat |
| `private/staging/` | Doesn't exist yet |
| `private/archive/structured/` | Doesn't exist yet. The Structured export has not been placed there |

### 2.5 Real layout: Apple Notes **(checked)**

**Files.** `NotesExport.txt` plus `NotesExport-<n>.txt`, with `n` from 2, not zero-padded, with one gap in the sequence. The number follows "last modified, newest first". One more file has an unrelated, hand-chosen name.

**Encoding.** Every file is valid UTF-8, no BOM, LF newlines, no NUL or lone CR. The issue says some files contain invalid UTF-8: **none do now**. No U+FFFD either, so the content wasn't repaired by substituting characters.

**Header.** Line 1 is `# <title>`, then these lines, then exactly one blank line, then the body:

```
# Example note
Folder: Notes
Created: 3 Jun 2026 at 7:02<U+202F>PM
Modified: 14 Nov 2026 at 10:15<U+202F>AM

Body starts here
```

- All files but one have `Folder`, `Created`, `Modified` in that order. The hand-named file has `Folder:` and `Source:` (free text) and **no dates**.
- `Folder:` has the same generic value in every file, so it doesn't distinguish notes.
- No title is blank. One title ends in `…` (cut off), with the fuller text as the first body line. Otherwise the title is not repeated in the body.
- Two titles are each used by two notes, so a title is not a unique key.
- No body line starts with `# `, `Folder:`, `Created:` or `Modified:`.

**Dates.** `D Mon YYYY at H:MM<U+202F>AM|PM`: day and hour not zero-padded, English three-letter month (`Sep`, not `Sept`), 12-hour clock, no seconds, no time zone. The character before AM/PM is **U+202F (narrow no-break space)**, not an ordinary space. After replacing it, `%d %b %Y at %I:%M %p` parses every date.

**Body.**
- 18 notes have an empty body (title only). These are valid records.
- Sizes run from under 100 bytes to about 120 KB.
- U+2028 (line separator) occurs inside body lines. U+00A0 and U+200D also occur.
- There are trailing spaces on lines in many files, and blank spacer lines.
- Attachments and images leave no placeholder in the text, so the importer can't detect that one was lost.

**Bullets.** The usual form is `<TAB><marker><TAB>text`. Variants: no leading tab; two tabs after the marker; a space instead of a tab after the marker.

| Marker | Codepoint | Notes |
|---|---|---|
| `⁃` | U+2043 | Most common |
| `•` | U+2022 | Very common |
| `1.` | digits and `.` | Numbered list |
| `◦` | U+25E6 | Not in the issue. About 17 files |
| `✓` | U+2713 | Not in the issue. 7 files, always alongside `◦` |
| `–`, `-` | U+2013, hyphen | Rare, typed by hand, followed by a space |

- `◦` and `✓` look like Apple Notes checklist items: `✓` ticked, `◦` unticked. They appear in the same lists, and `✓` never appears in a file without `◦`. This is an inference from the files, not confirmed.
- There is never more than one leading tab. Whether two tabs after a marker mean a nested level or just formatting is **not known**. Most runs use one form throughout.

### 2.6 Real layout: Apple Reminders **(checked)**

**Files.** `RemindersExport.txt` (first, no number) then `RemindersExport-2.txt` onwards, not zero-padded, no gaps. Order must be **numeric**: a plain filename sort puts `-10` before `-2`.

**Encoding.** Valid UTF-8, no BOM, LF newlines, **no newline at the end of the file**. U+2028 occurs in two places.

**Layout.** Identical in all files: one record per file, the same seven labels in the same order, each once. Synthetic example:

```
=== REMINDER
List: Example list
Title: Example task
Due: 20 Jan 2027 at 12:00<U+202F>AM
Created: 5 Dec 2026 at 8:41<U+202F>PM
Tags: exampletag
secondtag
Parent: Example category
Notes: First line of notes
second line of notes
```

| Field | Facts |
|---|---|
| All | One space after the colon, present even when the value is blank (`Due: `) |
| List | Never blank, single line. 9 distinct lists |
| Title | Never blank, single line |
| Due | Blank for just over half. Same date format as Notes, including U+202F. **Every due time is 12:00 AM**, so the export looks date-only and can't show whether a reminder had a time |
| Created | Never blank. Real times |
| Tags | Blank for about 40%. One tag per line, at most 3. No `#`, commas or spaces inside a tag |
| Parent | Blank for about 70%. Single line |
| Notes | Blank for about half. Some have several lines. No blank lines inside |

- No Notes or Tags line currently looks like a field label, but nothing in the format prevents it. The fixed label order is the only disambiguator.
- **Order.** Lists are interleaved in the file order (24 runs for 9 lists), so a list's order comes from the relative number of its own files, not from a contiguous block.
- **Parents.** Every child's `Parent:` title matches exactly one reminder, which is in the same list and comes **before** the child. Nesting is one level. One child isn't directly grouped with its siblings, so don't rely on adjacency. `(list, title, parent)` is unique today.
- **Repeat settings** aren't exported. The "recurring list" from the issue is one list whose name, ignoring case, is exactly the word the issue uses for it. All but one of its items have a due date. A second list also has a due date on every item, so "has a due date" doesn't identify recurring items.
- Priority, flag, completion and URL aren't in the export. All records are open reminders.

### 2.7 Real layout: course checklist CSVs **(checked)**

**Files.** Google Sheets names each download `<spreadsheet title> - <tab name>.csv`. Here the tab name itself contains ` - `, so the name has three parts. The middle part is a semester code: `YYSn`, two-digit year, `S`, semester 1 or 2. Invented example: `Example checklist - 31S2 - Example.csv`. The last part isn't the same in every file.

**Identifying the latest semester.** The highest `YYSn` is the latest. It sorts correctly as text, and matches file modification order. Modification time itself isn't reliable, because all tabs were downloaded within a minute or so of each other.

**Encoding and shape.** UTF-8, no BOM, CRLF between rows, no newline at the end. Every row in a file has the same number of cells (75 to 91). No multi-line cells.

**Layout of the latest tab.** Synthetic example (`.` is a blank cell):

```
<spaces>                 , 3/3  , 4/3  , ... , 4/8  , 5/8  , ...     date row
General item             ,  .   , TRUE , ...                         item with no course or section
Another general item     ,  .   ,  .   , ...
                                                                     blank rows
ABCD123                  ,  .   ,  .   , ...                         course row
Pre lecture              ,  .   ,  .   , ...                         section row
Example item             , TRUE ,  .   , ...                         item row
Lecture                  ,  .   ,  .   , ...                         section row
Example item             , TRUE ,  .   , ...
Post lecture             ,  .   ,  .   , ...                         section row
Example item             , TRUE ,  .   , ...
Tutorial                 ,  .   ,  .   , TRUE , ...                  item row, not a section
Assignment               ,  .   ,  .   , FALSE , ...                 item row, not a section
Test                     ,  .   ,  .   , ...                         item row with no ticks at all
                                                                     blank rows
EFGH456                  ,  ...                                      next course
...
                                                                     blank rows
                         , Key  ,  .   , ...                         legend text, first column blank
                         ,  .   , Example legend text , ...
```

- **Row 1 is the only date row.** Course rows don't repeat the dates.
- **Course blocks** start at the first labelled row after one or more blank rows. In the latest tab all course rows are four letters plus three digits. Older tabs have their first course code in cell A1, on the date row. The latest tab has **blank spaces in A1** and starts with two general items that belong to no course and no section.
- **Sections.** Only pre-lecture, lecture and post-lecture are real section rows (a label with no ticks). Tutorial, assignment, test and similar rows are **item rows with their own ticks**, directly after the last post-lecture item, with no blank row between. This differs from the issue, which lists them as sections.
- **A row with a label and no ticks is ambiguous.** It is usually a section, but an assignment or test row with no ticks in the semester looks the same. This happens in the latest tab for both an assignment row and a test row, and in earlier tabs.
- **Labels** aren't repeated within a course block, but are repeated across courses.
- **Cells** are exactly `TRUE`, `FALSE` or blank. Blank means the checkbox doesn't exist for that date (the item didn't apply). `FALSE` means not done. The two must stay distinct.
- **Legend rows** at the bottom have a blank first column and text in later columns, under date headings. They aren't data.
- **Optional items.** Some item labels include the word "optional" in the text. There is no separate column for it.
- Colours, notes and formatting aren't in a CSV.

**Dates.** `D/M`, not zero-padded, **no year**. The year has to come from the semester code in the filename. Headings are weekdays, with gaps for breaks.

**The first five date headings are wrong** in the latest tab and the one before it. They show a week from months earlier (or a duplicate of the following week), apparently left over from copying an earlier tab: they are out of order with, or duplicate, the sixth heading onwards, and one falls on a Saturday in the semester's year. From the sixth heading on, dates are in order and fall on weekdays. Those first five columns **contain real ticks**. The sixth column is a Monday, so the first five are very likely the Monday to Friday of the week before. Older tabs don't have this problem.

### 2.8 Downstream consumers of staging

- **#10 (ML-04 migration)** reads staging to draft systems and turn reminders into tasks. Its catch-up import compares a fresh Notes and Reminders export with the original, so it needs original exports **and staging** kept, and records that can be matched between exports.
- **#51 (manual catch-up)** re-exports Notes and Reminders into **new dated folders** under `private/`, using the same Shortcuts. The default input folders won't hold that export.
- **#6 (ML-05 tasks)** defines the concepts staging should be able to feed: ordered lists, one level of subtasks, tags as needed devices or tools, due date, and checklist templates (sections → items, some optional) with completion per occurrence.
- **#40 (ML-21 backups)** backs up the private directory, staging included.

### 2.9 Docs

- `docs/setup/` holds owner setup guides. `docs/setup/calendar-credentials.md` is the only one and sets the style.
- `docs/TESTING_AND_EVALUATION.md` gets a numbered manual-testing section per feature, with a `Mode` column (`cli`, `browser`, `human`).
- README "Backend conventions" is where shared conventions are recorded until `docs/architecture.md` exists (#31).
- **Shortcut recipes.** The Notes one is recorded only as a summary in `plan/MASTER_PLAN.md` (Find Notes, then save each note as `.txt` to iCloud Drive). A Reminders draft is in git history (`plan/PLANNING_BACKLOG.md` before commit `b5de9a3`): Find Reminders where not completed, limit off, repeat with each, a Text action per item, save to iCloud Drive. The draft combined everything into one file and had extra fields (completion, priority, flagged). The version the owner ran saves **one file per reminder** with the seven fields in §2.6.

## 3. Technical concept

### 3.1 Components

A new package `src/miles/extract/`. Indicative modules:

| Module | Responsibility |
|---|---|
| `text` | Decode bytes tolerantly, normalise newlines, split lines, parse export dates, order export files |
| `notes`, `reminders`, `checklist` | One importer each: input folder in, staging document out. Pure functions of the input files |
| `staging` | The staging data shapes (pydantic models) and the writer |
| `__main__` | The command: arguments, settings, running importers, summary, exit code |

Rules:

- Importers and the writer take explicit paths. Only `__main__` calls `load_settings()`. No other module in the package calls `load_settings()` or `find_repo_root()`.
- The package imports `miles.config` (entry point only), pydantic and the standard library. It doesn't import `miles.db` or anything from the API or UI.
- No new dependency. No AI call. Parsing is deterministic code.

Data flow:

```
private/notes/*.txt      -> notes importer     -> private/staging/notes.json
private/reminders/*.txt  -> reminders importer -> private/staging/reminders.json
private/sheets/*.csv     -> checklist importer -> private/staging/checklist.json
```

### 3.2 Private folder setting and test isolation

`Settings` gains one field, `private_dir` (`MILES_PRIVATE_DIR`, default `private`). A relative value resolves against the repo root, the same way as `db_path`. `db_path` keeps its own default and is not derived from it.

The four folder names under it are fixed: `notes`, `reminders`, `sheets`, `staging`.

Changed together with the field:

- `tests/test_config.py`: the two exact-set tests list the new field and key.
- `.env.example`: gains `MILES_PRIVATE_DIR=private`.
- `tests/conftest.py`: the autouse fixture also sets `MILES_PRIVATE_DIR` to a folder inside `tmp_path`. This is a one-line addition, kept small because PR #50 edits the same file.
- `tests/test_isolation.py`: asserts `private_dir` is inside `tmp_path` and outside the real `private/`.
- README "Backend conventions": mentions the setting.

Two more guards for O9: a test that runs the command with no arguments and checks it touched only `tmp_path`, and a test that no module in `miles.extract` other than the entry point refers to `load_settings` or `find_repo_root`.

Rejected: computing `find_repo_root() / "private"` inside the command with no setting. It leaves the two pinned tests alone, but the isolation fixture couldn't redirect it, so a test calling the command without arguments would read the real exports and overwrite real staging.

### 3.3 Command contract

```
uv run python -m miles.extract [notes] [reminders] [checklist] [--private-dir PATH]
```

- No source named means all three.
- `--private-dir` overrides the setting for this run. A relative value resolves against the current directory, as for any command-line path.
- The entry point exposes `main(argv) -> int`, so a later `miles` subcommand can call it unchanged.
- This feature does not add `[project.scripts]` or `src/miles/cli.py`.

Per source, the run either succeeds (staging written or unchanged) or fails (staging untouched). Sources are independent of each other.

| Exit code | Meaning |
|---|---|
| 0 | Every requested source was staged with no skipped file. Warnings are allowed |
| 1 | A source failed, or at least one file was skipped |
| 2 | Bad arguments, or settings that fail validation (one-line message, no traceback) |

Summary, one line per source plus warning counts by code. Illustrative:

```
notes: 12 files, 12 records, 0 skipped, 3 warnings -> <path>\staging\notes.json (written)
  encoding_repaired: 1
  date_unparsed: 2
reminders: FAILED no input files in <path>\reminders
```

The summary never prints text taken from inside an export or an input file name (O8). Details of each warning go in the staging file, which is private.

### 3.4 Staging format

One JSON document per source. Common envelope:

```json
{
  "schema_version": 1,
  "source": "apple_notes",
  "records": [],
  "skipped": [{"file": "Example.txt", "reason": "missing_header"}],
  "warnings": [{"code": "date_unparsed", "file": "Example.txt", "detail": "Created"}]
}
```

`source` is `apple_notes`, `apple_reminders` or `course_checklist`. The checklist document has `columns` and `courses` in place of `records` (§3.8).

Writing rules:

- UTF-8, no BOM, LF, two-space indent, non-ASCII characters written as themselves, fixed key order, a final newline.
- The document is a pure function of the input files. It holds no run time, no absolute path and nothing from the machine. That is what makes a re-run byte-identical.
- The whole document is rebuilt on each run, so records for removed files disappear.
- Written to a temporary file in the staging folder, then moved over the target with `os.replace`. If the new bytes equal the existing file, nothing is written and the source reports `unchanged`.

**Ids.** A record's `id` is its source file name. It is stable across re-runs over the same files. It is not stable between two exports (hazard 18): matching records between exports is ML-04's job, using the fields staging keeps (title, created, list, parent).

**Dates.** Stored as local time with no zone: `YYYY-MM-DDTHH:MM` for a date and time, `YYYY-MM-DD` for a date. A value that can't be parsed is null with a `date_unparsed` warning.

Rejected:
- One file per record. Removed sources would leave orphans, and a crash could leave a half-updated set.
- SQLite staging tables. The issue asks for JSON, and the storage core (#22) hasn't merged.
- A run timestamp or content hash in the document. The first breaks byte-identical re-runs, and nothing stated needs the second.

### 3.5 Shared text handling

**Decoding.** Bytes are decoded as UTF-8. A leading BOM is dropped. Each byte sequence that isn't valid UTF-8 is decoded on its own as cp1252, or as U+FFFD if cp1252 has no character for it. The rest of the file is unaffected. A repaired file gets `encoding_repaired: true` on its record and an `encoding_repaired` warning with the number of bytes.

Rejected: decoding the whole file as cp1252 when UTF-8 fails. One bad byte would then turn every bullet marker and the U+202F in every date into wrong characters, and the header would stop parsing.

**Lines.** CRLF and lone CR become LF. Lines are split on LF only, never with `str.splitlines()`, so U+2028 stays inside its line.

**Export dates.** One parser for Notes and Reminders: `D Mon YYYY at H:MM AM|PM`. Any run of whitespace, including U+202F and U+00A0, counts as a space. Month names come from a fixed English table and AM/PM is matched directly, so the process locale has no effect (hazard 7).

**File order.** Only `*.txt` files directly in the folder are read (`*.csv` for sheets). They are ordered by name stem, then by the number in a trailing `-<n>`, with no number counting as 1. So `Export.txt`, `Export-2.txt`, `Export-10.txt` come in that order.

### 3.6 Notes

Parsing:

1. Line 1 is the title, with the leading `# ` removed. If line 1 doesn't start with `# `, the file is skipped (`missing_header`).
2. The following lines of the form `<Word>: <value>` are header lines, up to the first line that isn't. `Folder`, `Created` and `Modified` fill their fields. Any other label goes into `extra_headers`.
3. One blank line after the header is dropped if present.
4. Everything after is the body, joined with LF, with one final newline removed if there is one. Nothing else is trimmed.

Record:

```json
{
  "id": "NotesExport-2.txt",
  "title": "Example note",
  "folder": "Notes",
  "created": "2031-06-03T19:02",
  "modified": "2031-11-14T10:15",
  "extra_headers": {},
  "body": "Intro line\n\t⁃\tFirst point\n\t✓\tDone thing",
  "lines": [
    {"kind": "text", "text": "Intro line"},
    {"kind": "bullet", "marker": "⁃", "text": "First point"},
    {"kind": "check", "marker": "✓", "text": "Done thing", "checked": true}
  ],
  "encoding_repaired": false
}
```

`body` is the source of truth. `lines` is a parsed view of the same text, one entry per body line, for consumers that want list structure:

| `kind` | Recognised when the line, after at most one leading tab or leading spaces, starts with | Extra fields |
|---|---|---|
| `bullet` | `⁃`, `•`, `–` or `-`, followed by a tab or space | `marker` |
| `check` | `✓` or `◦`, followed by a tab or space | `marker`, `checked` (true for `✓`) |
| `numbered` | digits and `.`, followed by a tab or space | `marker` (e.g. `1.`) |
| `blank` | nothing but whitespace | |
| `text` | anything else | |

`text` in a `lines` entry has the marker and surrounding whitespace removed. No nesting level is recorded, because the files don't show one reliably (§2.5).

A truncated title ending in `…` is kept as written. Records are in file order.

### 3.7 Reminders

Parsing relies on the fixed label order (§2.6), not on spotting labels anywhere:

1. Line 1 must be `=== REMINDER`. Lines 2 to 5 must start with `List:`, `Title:`, `Due:`, `Created:` in that order. Line 6 must start with `Tags:`.
2. Tags continue on the following lines until the first line starting with `Parent:`.
3. The line after `Parent:` must start with `Notes:`. Everything from there to the end of the file is notes, whatever it looks like.
4. A file that doesn't fit is skipped (`bad_layout`).

Values have the one space after the colon removed. A blank value is null (or an empty list for tags, an empty string for notes).

Record:

```json
{
  "id": "RemindersExport-2.txt",
  "position": 2,
  "list": "Example list",
  "list_position": 1,
  "title": "Example task",
  "due_date": "2032-01-20",
  "due_time": null,
  "created": "2031-12-05T20:41",
  "tags": ["exampletag", "secondtag"],
  "parent_title": "Example category",
  "parent_id": "RemindersExport.txt",
  "notes": "First line of notes\nsecond line of notes",
  "completed": false,
  "repeat": null,
  "repeat_unknown": false,
  "encoding_repaired": false
}
```

- `position` is the 1-based place in file order. `list_position` is the 1-based place among the records of the same list, in the same order.
- **Due.** 12:00 AM gives `due_date` only. Any other time also fills `due_time` (`HH:MM`).
- **Parent.** `parent_id` is the id of the reminder in the same list whose title equals `parent_title`. If several match, the nearest earlier one is taken, with a `parent_ambiguous` warning. If none matches, `parent_id` is null with a `parent_not_found` warning. `parent_title` is always kept.
- **Completion.** `completed` is always false, because the export holds open reminders only.
- **Repeat.** `repeat` is always null. `repeat_unknown` is true when the list name, with case and surrounding spaces ignored, is `recurring`. It is not derived from the due date (§2.6).

### 3.8 Course checklist

**Choosing the file.** The file name stem is split on ` - `. A part that is exactly two digits, `S`, and `1` or `2` is the semester code. The file with the highest code is imported. Files without a code are ignored with a `no_semester_code` warning. The source fails if no file has a code, or two files share the highest code. The year is `2000 + YY`.

**Reading.** Decoded as in §3.5, then parsed with the `csv` module. Short rows are padded with blanks. Column 0 is the label column. Row 1 is the date row.

**Rows after row 1**, by the stripped label and cells:

| Row | Meaning |
|---|---|
| Label blank, all cells blank | Spacer |
| Label blank, some cell not blank | Legend. Ignored, and counts as a spacer |
| First labelled row after a spacer | Course row. Its label is the course code, kept as written |
| Label is `pre lecture`, `lecture` or `post lecture` | Section row. Compared with case ignored and hyphens read as spaces |
| Any other labelled row | Item row |

- If A1 holds a label, it is the first course's code (older layout). If A1 is blank, labelled rows before the first spacer are items of a course with `code: null`.
- An item belongs to the most recent section row of its course, or has `section: null` if there is none.
- **Course-level items.** When an item's label is `tutorial`, `assignment` or `test`, optionally followed by a number (case ignored), the current section ends. That item and every later item in the course block have `section: null`.
- An item row with no `TRUE` or `FALSE` cell is still an item, with an empty `marks` list. It never becomes a section (hazard 14).
- A course row or section row that has `TRUE` or `FALSE` cells keeps its role and adds a `marks_on_heading_row` warning.

**Cells.** After stripping, with case ignored: `TRUE` is done, `FALSE` is not done, blank is no mark. Anything else is no mark plus an `unexpected_cell` warning.

**Columns.** Each column from 1 on that has a heading or at least one mark is listed. Marks refer to a column by index, never by date, so duplicate headings can't overwrite each other.

**Dates.** A heading `D/M` plus the year gives a date. Then the trusted run is found: the longest run of columns reaching the last column in which every date is a weekday, each is later than the one before, and no step is more than 21 days. Every column before that run is suspect. A suspect column has `date: null` and `suspect: true`. Its `heading` is always kept. A heading that isn't `D/M` is treated the same way.

Document:

```json
{
  "schema_version": 1,
  "source": "course_checklist",
  "source_file": "Example checklist - 31S2 - Example.csv",
  "semester": "31S2",
  "year": 2031,
  "columns": [
    {"col": 1, "heading": "3/3", "date": null, "suspect": true},
    {"col": 6, "heading": "4/8", "date": "2031-08-04", "suspect": false}
  ],
  "courses": [
    {"code": null, "items": [
      {"row": 2, "label": "General item", "section": null, "optional": false,
       "marks": [{"col": 6, "done": true}]}
    ]},
    {"code": "ABCD123", "items": [
      {"row": 7, "label": "Example item", "section": "Pre lecture", "optional": false,
       "marks": [{"col": 1, "done": true}, {"col": 6, "done": false}]},
      {"row": 12, "label": "Tutorial", "section": null, "optional": false, "marks": []}
    ]}
  ],
  "skipped": [],
  "warnings": [{"code": "suspect_date_columns", "file": "Example checklist - 31S2 - Example.csv", "detail": "5"}]
}
```

- Items are in sheet order. `row` is the 1-based CSV row. `section` is the section row's label as written.
- `optional` is true when the label contains the whole word "optional", case ignored. The label is not altered.
- The issue's "course → section → item → date → done" is carried as course → item (with its section) → mark (column → date, done).

Rejected:
- "A label with no ticks is a section." It misreads an unticked assignment or test row (hazard 14).
- Putting everything after post-lecture under post-lecture (hazard 15).
- Correcting the suspect headings to the week before the sixth column. It is likely right but unconfirmed (open question 1), and a wrong correction would look like real data.
- Dropping the suspect columns. They hold real ticks.

### 3.9 Tests and synthetic exports

- All fixtures are built by test code as bytes into `tmp_path`, so U+202F, U+2028, CRLF, a missing final newline and invalid UTF-8 survive unchanged (hazards 6, 11). No fixture folder is named `private` inside the repo (hazard 12).
- One synthetic-export builder in `tests/` is used by the tests and can be run as a script to write a full set of synthetic exports into a folder. The manual-testing rows use it with a temporary folder and `--private-dir`.
- Every value in fixtures is invented.

### 3.10 Docs

- `docs/setup/data-export.md`, in the style of `docs/setup/calendar-credentials.md`: the Notes Shortcut and the Reminders Shortcut (each saving one text file per item, with the fields and order in §2.5 and §2.6), the sheet download (File, Download, CSV, once per tab, keeping the name Google gives it), the target folder for each, placing the Structured export in `private/archive/structured/` untouched, and running the command.
- `docs/TESTING_AND_EVALUATION.md`: a numbered manual-testing section, `cli` rows, synthetic exports only.
- README "Backend conventions": the `private_dir` setting and the rule that only the entry point resolves it.

## 4. Non-functional requirements

1. **Privacy.** Nothing from `private/` reaches the repo, test output, CI logs or the console summary. Fixtures, docs and examples use invented values. Tests never read or write the real `private/` (O9).
2. **Deterministic.** No AI and no network. The same input files always give the same bytes.
3. **Imported text is data.** Titles, bodies and notes are stored verbatim and never interpreted or executed.
4. **Fast manual steps (rule 7).** The import is one command with no arguments and sensible defaults. Each export procedure is a short numbered list. The owner re-enters nothing. There is no UI, so keyboard shortcuts and the action registry don't apply.
5. **Windows and Linux.** Files are opened as bytes or with an explicit encoding, CSVs without newline translation, and console output is ASCII. Behaviour is the same on both. CI covers Linux only, so the Windows run is a manual-testing row.
6. **Safe writes.** A failed source never leaves a partial or emptied staging file. Each staging file is replaced in one step.
7. **Speed.** A run over about 700 small text files and one CSV finishes in a few seconds. No tuning is needed.
8. **No new dependency,** and `uv.lock` is unchanged.
9. **Quality gate.** `npm run check` passes: ruff rules and format, pytest. New code has tests for every observable in §1.3 that code can check.

## 5. Out of scope

- Turning staged data into systems, rules or tasks, and comparing two exports (ML-04, #10).
- Importing the Structured history. The owner places the file in `private/archive/structured/` by hand. No code reads or moves it.
- Reading older semester CSVs beyond their file names. They stay where they are as the archive.
- Any ongoing sync, scheduled run or file watching.
- Browser automation of iCloud.com, and building or distributing the Shortcuts themselves. The guide describes the steps only.
- A database table, API endpoint or UI for staging.
- The `miles` console script and `src/miles/cli.py` (#26).
- Recovering what the exports don't carry: attachments, repeat settings, reminder times, priority, flags, completed reminders, sheet colours and notes.
- Correcting the suspect checklist dates, joining a truncated note title to its body, and inferring nesting levels in note lists.
- Options beyond those in §3.3: per-source input or output paths, a configurable recurring-list name, dry-run, verbose output.
- Backing up or encrypting staging (ML-21, #40).

## 6. Risks and hazards

**Privacy**

1. **Public repo.** Real titles, list names, course codes, tags and filenames must not reach fixtures, tests, docs, commit messages, PRs or CI logs. The importer's own output is a leak route too: an error or summary that prints a title can end up pasted into a public issue.
2. **Tests could reach real data.** The isolation fixture redirects only `MILES_DB_PATH`. Any default built from the repo root's `private/` bypasses it when tests run in the main checkout.
3. **Agents can't see the real files.** Worktrees have no `private/`. Fixtures must be built from §2.5 to §2.7, and only a run by the owner (or an agent in the main checkout) proves the real import works.
4. **Verify runs in a worktree.** Manual testing rows need synthetic exports they create themselves. They must never point at the main checkout's `private/`.

**Parsing**

5. **`str.splitlines()` breaks records.** It splits on U+2028, which occurs in both Notes and Reminders. Split on `\n` (after normalising CRLF).
6. **U+202F in every date.** Matching an ordinary space before AM/PM fails on all real files while passing on fixtures typed by hand. Fixtures must include it.
7. **Locale-dependent date parsing.** `%b` and `%p` follow the process locale. The default C locale works, but `locale.setlocale` elsewhere could change that.
8. **Invalid UTF-8 can't be checked against real files,** because none has any now. The issue still requires a fallback, and a new export may bring it back. A cp1252 fallback never shows an error for most bytes but can produce wrong characters, so a silent fallback would hide damage.
9. **Windows defaults.** Files must be opened with an explicit encoding, and CSVs with `newline=""`. Printing characters such as `⁃` to a Windows console that isn't UTF-8 can raise `UnicodeEncodeError`.
10. **Filename order.** A text sort gives the wrong reminder order without any error. Order carries meaning downstream (the priority waterfall works through lists top to bottom).

**Fixtures in git**

11. **`.gitattributes` normalises line endings.** A committed CRLF CSV fixture is stored and checked out as LF, and a file with invalid UTF-8 may be treated as binary or text unpredictably. Writing such fixtures from test code into `tmp_path` avoids this.
12. **`.gitignore` matches `private/` at any depth.** A fixture folder named `private` is silently left out of commits, so tests pass locally and fail in CI.

**Checklist sheet**

13. **Wrong dates on the first five columns** (§2.7). Taking them as written gives wrong dates and duplicate dates. Dropping them loses real completion data. An importer that keys cells by date overwrites one column with another.
14. **Section or empty item?** "Label with no ticks means section" misreads an assignment or test row with no ticks as a section, and would then put later items under it.
15. **Items after post-lecture.** Reading sections purely by position puts tutorial, assignment and test items under post-lecture.
16. **The A1 cell varies** between tabs: a course code in older ones, blank spaces in the latest. Only the latest is imported, but the layout evidently changes when the owner copies a tab.
17. **No year in the dates,** so a renamed file without the semester code can't be dated.

**Idempotency and lifecycle**

18. **No stable ids in any export.** Titles aren't unique in Notes, and file numbers shift when a note is edited (Notes order is newest modified first) or a reminder is added. An id based on the filename is stable for re-runs over the same files but not between exports, which matters to #10's comparison.
19. **Stale output.** If a source file is removed or renamed between runs, a run that only adds records leaves orphans in staging.
20. **Partial runs.** A crash while writing can leave truncated JSON that #10 would read. Writing to a temporary file and replacing is the usual protection, and `os.replace` fails on Windows if the target is open in another program.
21. **Overwriting the baseline.** #10 needs the original staging kept. Running the import on the #51 export with default output paths would replace it.
22. **Missing data is silent.** Attachments, reminder times, repeats, priority and flags don't appear in the exports. Staging can flag only the recurring list.

**Process**

23. **Exact-set tests.** Adding a `Settings` field breaks two tests in `tests/test_config.py` unless they are updated in the same PR.
24. **#26 may merge mid-epic.** Tasks must check whether the `miles` script exists before choosing the entry point. Creating it here would conflict with #26.
25. **Imported text is untrusted data.** Later epics pass it to an AI. The master plan (2026-12-11) says imported notes are data, never instructions. Staging should keep the text verbatim and not interpret it.

**Introduced by the design (define-done pass)**

26. **`tests/conftest.py` is edited by PR #50 too.** The `MILES_PRIVATE_DIR` line is a likely merge conflict. Whichever lands second rebases. Keep the change to one line in the autouse fixture.
27. **New `Settings` field for later work.** #22 to #26 and #31 were planned against two fields. Any of them that pins the field set or documents settings has to include `private_dir`.
28. **Fixed label lists in the checklist importer.** Section names and course-level labels (§3.8) are constants inferred from structure reports, not read from the sheet. A course block whose first course-level row has another label keeps those rows under post-lecture, with no warning. Only the owner's real run shows this.
29. **The 21-day step limit** for trusted date columns is a guess. A real break longer than that marks every earlier column suspect. The marks are kept, and the summary shows the count, so it is visible but wrong.
30. **Second group of general items.** If the sheet has labelled rows, a spacer, then more general items before the first course, the first row of the second group is read as a course. `marks_on_heading_row` is the only signal.
31. **Header detection in notes.** A body that starts straight after the title with a `Word: value` line and no blank line would be read as a header line. No current file does this (§2.5).
32. **Hand-typed `-` and `1.` lines.** A body line that starts with a hyphen or a number and a full stop, followed by a space, is tagged as a list line even if it was meant as prose. `body` stays verbatim, so nothing is lost.
33. **Staging files hold personal text and file names.** They are safe only because `private/` is gitignored. A `--private-dir` pointing inside the repo but outside `private/` would create untracked personal files that could be committed by mistake.
34. **`unchanged` skips the write.** If the comparison were wrong, a stale file would stay. It compares full bytes, not sizes or times.
35. **Catch-up export (#51).** Running the default command after the new export replaces the folders in place would overwrite the baseline staging. The guide must say to put a later export in its own dated folder (with `notes/` and `reminders/` inside) and run with `--private-dir` pointing at it.

## 7. Assumptions and open questions

From the context pass. The define-done pass may change these and adds its own.

- ASSUMED: the latest semester is the highest `YYSn` code in the sheet filenames, not the newest modification time (because all tabs were downloaded together).
- ASSUMED: the year of each checklist date is the year in the semester code (because the headings have none, and no semester crosses a new year).
- ASSUMED: out-of-order leading date headings are kept with their ticks and raw heading, and flagged, rather than silently corrected or dropped (because the Monday to Friday reading is very likely but not confirmed by the owner).
- ASSUMED: a blank checklist cell means "not applicable on that date" and produces no completion record, while `FALSE` is recorded as not done (because checkboxes exist only on dates where the item applies).
- ASSUMED: only pre-lecture, lecture and post-lecture are sections, and tutorial, assignment, test and similar rows after them are items outside post-lecture (because that is how the sheet is laid out, although the issue describes them as sections).
- ASSUMED: general items above the first course are imported with no course and no section (because they hold real ticks in the latest tab).
- ASSUMED: a midnight due time on a reminder is treated as date-only (because every due value in the export is at 12:00 AM).
- ASSUMED: dates are stored as local time with no time zone (because the exports carry none).
- ASSUMED: `✓` and `◦` in notes are ticked and unticked checklist items (because they appear together in the same lists). The original text is kept either way.
- ASSUMED: notes with an empty body, and the note without dates, are imported with those fields empty (because dropping them would lose data).
- ASSUMED: encoding fallbacks are still built and tested with synthetic bytes, although no current file needs them (because the issue asks for them).

From the define-done pass. Those marked **[visible]** change what the owner sees or runs. Those marked **[data]** change what is stored in staging.

- ASSUMED: `Settings` gains `private_dir` (`MILES_PRIVATE_DIR`, default `private`), and the isolation fixture redirects it into `tmp_path` (because it is the only way the existing fixture can keep a no-argument run away from real data). **[visible]** new key in `.env.example`.
- ASSUMED: `db_path` keeps its own default and isn't derived from `private_dir` (because changing it is outside this issue).
- ASSUMED: the command is `uv run python -m miles.extract`, in a new package `miles.extract` (because #26 hasn't merged and the issue forbids creating the `miles` script here). **[visible]**
- ASSUMED: if #26 merges while this epic is in progress, the command is still delivered as the module form, and adding a `miles` subcommand is recorded in `docs/TODO.md` as a follow-up (because #26 says it adds no import command and editing its files here risks conflicts).
- ASSUMED: the only options are optional source names and `--private-dir` (because verification and the #51 catch-up both need a different folder, and nothing else is stated). **[visible]**
- ASSUMED: staging is one JSON file per source (`notes.json`, `reminders.json`, `checklist.json`), rebuilt whole on every run (because it makes re-runs idempotent and removes stale records without tracking state). **[data]**
- ASSUMED: staging files hold no run time, hash or absolute path (because byte-identical re-runs are the simplest proof of idempotency). **[data]**
- ASSUMED: a record's id is its source file name, and matching records between two exports is left to #10 (because the exports carry no stable id). **[data]**
- ASSUMED: invalid UTF-8 is repaired byte by byte as cp1252, with U+FFFD as the last resort, and the record is flagged (because a whole-file fallback would corrupt the valid bullets and dates around one bad byte). **[data]**
- ASSUMED: note bodies are stored verbatim, plus a parsed `lines` view with `text`, `bullet`, `check`, `numbered` and `blank` kinds and no nesting level (because the issue asks for tolerant bullet parsing, and nesting can't be read reliably). **[data]**
- ASSUMED: a note whose first line doesn't start with `# `, and a reminder file that doesn't follow the fixed label order, are skipped and listed rather than guessed at (because a wrong guess would look like real data). **[data]**
- ASSUMED: a reminder's due value is split into `due_date` and `due_time`, with `due_time` null at 12:00 AM. **[data]**
- ASSUMED: `completed` is false on every reminder (because completed reminders are left out of the export on purpose). **[data]**
- ASSUMED: the recurring list is the list named `recurring`, ignoring case and surrounding spaces, held as a constant (because the issue calls it "the recurring list" and §2.6 found exactly one such list). **[data]**
- ASSUMED: a parent title matching several reminders in the list resolves to the nearest earlier one, with a warning (because every real parent comes before its children).
- ASSUMED: the semester code's century is 2000 (because the codes are two-digit years of current semesters). **[data]**
- ASSUMED: section rows are recognised by name (`pre lecture`, `lecture`, `post lecture`), and a `tutorial`, `assignment` or `test` row ends the current section for the rest of the course block (because the CSV has nothing else that separates a section from an unticked item, or a post-lecture item from a course-level one). **[data]**
- ASSUMED: a column is suspect when it comes before the longest trailing run of weekday dates that increase with steps of at most 21 days, and a suspect column has no date (because the leading headings in the real sheet are in order among themselves, so order alone wouldn't catch them, and a null date can't be mistaken for a real one). **[data]**
- ASSUMED: checklist marks refer to columns by index (because two columns can carry the same heading). **[data]**
- ASSUMED: a missing or empty input folder fails that source and leaves its staging file alone (because writing an empty document over good staging would lose the earlier result). **[visible]**
- ASSUMED: the exit code is 1 when any file is skipped, although staging is still written (because a skipped file is lost data the owner should notice). **[visible]**
- ASSUMED: the console summary shows counts, warning codes and output paths only, with details in the private staging file (because terminal output gets pasted into public issues and PRs). **[visible]**
- ASSUMED: the Structured export and older semester CSVs need no code, only a line each in the guide (because the issue says to archive them as they are).
- ASSUMED: the Shortcut recipes in the guide are written from §2.5, §2.6 and §2.9, without testing on a phone (because agents have no iPhone). The owner should check them against the Shortcuts actually used.
- ASSUMED: the guide is one file, `docs/setup/data-export.md` (because the three procedures are short and share the run step). **[visible]**

Open questions for the owner (not blocking):

1. Are the first five date columns in the latest checklist tab the Monday to Friday before the sixth column?
2. Are `✓` and `◦` in the notes ticked and unticked checklist items?
3. Did any reminders have a due time that matters? The export shows midnight for all of them.
4. Besides tutorial, assignment and test, which row labels sit at course level rather than under post-lecture? (§3.8 recognises only those three.)
5. Is any teaching break in the latest semester longer than three weeks? (It would trip the 21-day limit in §3.8.)
