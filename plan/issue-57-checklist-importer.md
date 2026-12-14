# Course checklist importer (issue #57, epic #4 task T5)

Scope: `plan/epics/issue-4-one-off-data-extraction/scope.md` (§2.7, §3.4, §3.8, §3.9, §6). Base contract: `docs/extract-package.md`, `src/miles/extract/text.py`, `src/miles/extract/staging.py` (merged in #54). Task #58 (T6) extends this one with suspect-column detection, and #59 (T7) adds the command that calls it.

Every example value in this plan is invented.

## Problem statement

The owner's course checklist is a Google Sheet, downloaded as one CSV per semester tab. Nothing in MILES can read it, so migration (ML-04, #10) has no completion history or checklist structure to work from.

This task adds the importer for the latest semester's CSV: a pure function from the sheets folder to the `course_checklist` staging document. It covers observables O22 to O26 and O28. It doesn't decide which date columns are suspect (T6), and it doesn't write or print anything (T7).

## Requirements

### Functional

**File choice**

1. `import_checklist(folder)` lists the `.csv` files directly in `folder` with `text.list_export_files(folder, ".csv")`. A missing folder or one with no CSV raises `SourceFailed` from that helper, unchanged.
2. A file's semester code is the first part of its name stem, split on ` - ` (space, hyphen, space), that is exactly two ASCII digits, an upper-case `S`, and `1` or `2`. Parts aren't stripped.
3. Each file without a code adds a `no_semester_code` warning with `file` set to its name and an empty `detail`. These warnings are in the order `list_export_files` returns the files.
4. The file with the highest code is imported. Codes compare by year, then semester number. No other file is opened, and files with a lower code aren't mentioned anywhere in the document (O22).
5. `SourceFailed("no file with a semester code")` is raised if no file has a code. `SourceFailed("two files share the latest semester code")` is raised if two or more files have the highest code. Two files sharing a lower code is not an error.
6. `semester` is the code as written. `year` is `2000 + YY`. `source_file` is the chosen file's name, never a path.

**Reading**

7. The file is read with `text.read_export`. If `repaired_bytes` isn't zero, an `encoding_repaired` warning is added with the count as `detail` (`staging.WARN_ENCODING_REPAIRED`).
8. The decoded text is parsed with `csv.reader(io.StringIO(decoded.text, newline=""))`, default dialect. CRLF, LF, a UTF-8 BOM and a missing final newline all give the same rows (O28).
9. `csv.Error` raises `SourceFailed("checklist file is not valid CSV")`. A file with no rows raises `SourceFailed("checklist file is empty")`.
10. Every row is padded with blank cells to the width of the longest row. Column 0 is the label column. Row 1 is the date row. "Blank" means empty after `str.strip()`.

**Rows after row 1**

11. Each row is classified by the first rule that fits:

    | # | Condition | Role |
    |---|---|---|
    | a | Label blank, every other cell blank | Spacer |
    | b | Label blank, some other cell not blank | Legend: ignored, counts as a spacer, no warning whatever the cells hold |
    | c | Labelled, and the previous row was a spacer or legend | Course row: starts a course whose `code` is the label |
    | d | Labelled, and the normalised label is `pre lecture`, `lecture` or `post lecture` | Section row: becomes the current section of the course |
    | e | Any other labelled row | Item row |

    Rule c comes before d and e, so a first labelled row after a spacer is a course even if its label is a section name.
12. Label normalisation, used only for comparing (rules d and 15): strip, lower-case, hyphens to spaces, runs of whitespace to one space. So `Pre-Lecture` and `POST  LECTURE` are section rows.
13. A1 handling. If the date row's label isn't blank, it is the code of the first course, and the rows up to the first spacer belong to it (older layout). If it is blank, the first labelled row before any spacer starts a course with `code: null`, and labelled rows up to the first spacer belong to it (O23). If the first row after the date row is a spacer, no `code: null` course is created.
14. An item's `section` is the label, as written, of the most recent section row in its course block, or null if there is none or the section has ended (15).
15. Course-level items. When an item's normalised label fully matches `tutorial`, `assignment` or `test`, optionally followed by a number (with or without a space: `Test`, `Test 2`, `test2`), the current section ends. That item and every later item in the course block have `section: null` (O24). A later section row in the same block is still a section row (it gives no item) but doesn't open a section.
16. An item row with no `TRUE` or `FALSE` cell is an item with `marks: []`. It never becomes a section, and later rows are never placed under it (O24, hazard 14).
17. A course with no items is still listed, with `items: []`. A section row with no items under it leaves no trace.

**Cells, items and warnings**

18. Cells of item rows, stripped, case ignored: `TRUE` is a mark with `done: true`, `FALSE` a mark with `done: false`, blank no mark (O25). Marks are in column order and hold the column index.
19. Any other non-blank cell in column 1 onwards of a course, section or item row gives no mark and an `unexpected_cell` warning with `detail` `row <r> col <c>`. The cell text isn't copied into the warning.
20. A course row or section row with at least one `TRUE` or `FALSE` cell keeps its role and adds one `marks_on_heading_row` warning with `detail` `row <r>`. Its ticks aren't stored and don't count for requirement 23.
21. Item fields: `row` (1-based CSV row, the date row being 1), `label` (stripped, otherwise as written), `section`, `optional`, `marks`. Items are in sheet order.
22. `optional` is true when the label contains the whole word `optional`, case ignored (`\boptional\b`). `Optional reading` and `Reading (optional)` are optional; `Optionally` isn't. The label isn't altered (O28).

**Columns and dates**

23. `columns` lists, in column order, each column from 1 on whose heading isn't blank or that holds at least one item mark. Fields: `col` (0-based CSV column index, so the first column after the labels is 1), `heading` (the date-row cell, stripped; `""` if blank), `date`, `suspect`.
24. One function, `_assign_dates(headings, year)`, takes the listed columns' headings in order and returns one `date | None` per column. In this task: a heading that fully matches `D/M` (one or two ASCII digits each) and is a real date in `year` gives that date; anything else gives `None`. O26: `4/8` with `31S2` gives `2031-08-04`.
25. A column's `date` is the function's result through `staging.format_date`, and `suspect` is true exactly when the result is `None`. No warning is added for a suspect column in this task.

**Document**

26. The document is `ChecklistDocument` with `schema_version`, `source: "course_checklist"`, `source_file`, `semester`, `year`, `columns`, `courses`, `skipped`, `warnings`, in that order (the writer moves the last two to the end). `skipped` is always empty in this task.
27. Warning order: `no_semester_code` in file order, then `encoding_repaired`, then row warnings in row order. Within a row, `unexpected_cell` in column order, then `marks_on_heading_row`.
28. `tests/synthetic_exports/checklist.py` builds checklist CSVs as bytes (see Proposed implementation).

### Non-functional

- **Pure and deterministic.** The importer takes the folder path and returns the model. It writes nothing, prints nothing, uses no clock, locale, network or AI, and never calls `load_settings()` or `find_repo_root()`. The same files give the same document, so `to_json_bytes` gives the same bytes.
- **Privacy.** `SourceFailed` reasons are fixed ASCII with no file name, path or cell text. Tests, the builder, docs, commit messages and the PR use invented course codes, labels and file names. No test reads or writes outside `tmp_path`.
- **Windows and Linux.** The file is read as bytes through `text.read_export`; nothing depends on the platform's encoding or newline handling.
- **No new dependency.** `uv.lock` and `pyproject.toml` are unchanged. `staging.py` and `text.py` are unchanged unless a bug blocks the work.
- **Manual steps (rule 7).** This task adds no step the owner does by hand and no UI. The command that uses it (T7) runs with no arguments.
- **Quality gate.** `npm run check` passes.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/extract/checklist.py` | New. Models, constants and the importer |
| `tests/synthetic_exports/checklist.py` | New. Builder for checklist CSV bytes |
| `tests/test_extract_checklist.py` | New. Tests for the importer and the builder |
| `docs/extract-checklist.md` | New. The checklist document format and rules, for T6, T7 and ML-04 |

Not edited: `staging.py`, `text.py`, `tests/synthetic_exports/__init__.py`, `tests/conftest.py`, `README.md`, `docs/extract-package.md`, `docs/TESTING_AND_EVALUATION.md` (T8 adds the manual-testing section). `tests/test_extract_guard.py` already scans every module in the package, so it covers `checklist.py` with no change.

### `src/miles/extract/checklist.py`

Models, following `docs/extract-package.md` (record models subclass `StagingModel`, the document subclasses `StagingDocument` and narrows `source`):

```python
class ChecklistMark(StagingModel):
    col: int
    done: bool


class ChecklistItem(StagingModel):
    row: int
    label: str
    section: str | None
    optional: bool
    marks: list[ChecklistMark]


class ChecklistCourse(StagingModel):
    code: str | None
    items: list[ChecklistItem]


class ChecklistColumn(StagingModel):
    col: int
    heading: str
    date: str | None
    suspect: bool


class ChecklistDocument(StagingDocument):
    source: Literal["course_checklist"] = "course_checklist"
    source_file: str
    semester: str
    year: int
    columns: list[ChecklistColumn] = Field(default_factory=list)
    courses: list[ChecklistCourse] = Field(default_factory=list)
```

Public constants (single-source codes stay in the importer, per the base contract):

```python
WARN_NO_SEMESTER_CODE = "no_semester_code"
WARN_UNEXPECTED_CELL = "unexpected_cell"
WARN_MARKS_ON_HEADING_ROW = "marks_on_heading_row"
REASON_NO_SEMESTER_FILE = "no file with a semester code"
REASON_SEMESTER_TIE = "two files share the latest semester code"
REASON_BAD_CSV = "checklist file is not valid CSV"
REASON_EMPTY_FILE = "checklist file is empty"
SECTION_NAMES = frozenset({"pre lecture", "lecture", "post lecture"})
```

Functions:

```python
def import_checklist(folder: Path) -> ChecklistDocument: ...


def _assign_dates(headings: Sequence[str], year: int) -> list[date | None]: ...
```

Private helpers, indicative: `_semester_code(stem)`, `_choose_file(files)` (returns the path, the code and the `no_semester_code` warnings, or raises), `_read_rows(decoded_text)` (parse and pad, or raise), `_normalise(label)`, `_parse_cell(cell)`, and one loop over the rows that holds the state: current course, current section, "section ended for this block", "previous row was a spacer".

`_assign_dates` is the only place a date is decided. T6 changes its body (trusted run, weekday and 21-day checks) and adds its warning in `import_checklist`. `None` meaning "suspect" holds for both tasks, so the function's signature and the column-building code don't change.

### `tests/synthetic_exports/checklist.py`

- `checklist_name(code, *, title="Example checklist", tab="Example") -> str`: `Example checklist - 31S2 - Example.csv`.
- `checklist_csv(rows, *, newline="\r\n", final_newline=False) -> bytes`: rows of cell strings written with `csv.writer` (so a comma in a legend cell is quoted), UTF-8, with the real export's defaults of CRLF and no final newline.
- `example_rows(*, a1="  ") -> list[list[str]]`: a small sheet in the §2.7 layout: date row with in-order weekday headings in the code's year, two general items, spacer rows, two course blocks with the three sections, tutorial, assignment and test rows (one with no ticks), an item with "optional" in its label, and legend rows. Passing `a1` a course code gives the older layout without the general items.
- `write_checklists(folder) -> Path`: writes a full synthetic set with `write_export` (an older-layout file for an earlier semester and the latest file) and returns the latest file's path. T7 calls it from the builder script.

T6 adds its five wrong leading headings here.

### Tests (`tests/test_extract_checklist.py`)

All input is bytes built by the builder into `tmp_path`.

- **File choice (O22).** Three coded files: the highest is chosen and `source_file`, `semester`, `year` match. The lower files hold invalid CSV and distinctive names; the dumped document doesn't contain their names, proving they are neither read nor mentioned. `29S2` against `30S1`, and `30S1` against `30S2`, compare correctly. A file without a code gives one `no_semester_code` warning and isn't read. Lower-case `s`, `S3`, three digits and a part with extra spaces aren't codes. A stem that is only a code works. Failures: missing folder, no CSV, no coded file, tie on the highest code (each asserts the exact reason). A tie on a lower code is fine.
- **Reading (O28).** CRLF with no final newline, CRLF with one, LF and BOM variants of the same sheet give equal documents. Short rows are padded. An empty file raises `REASON_EMPTY_FILE`. Input that makes `csv.reader` raise `csv.Error` (a cell longer than `csv.field_size_limit()`) raises `REASON_BAD_CSV`. Invalid UTF-8 in a label gives an `encoding_repaired` warning and still imports.
- **A1 (O23).** Blank A1 (spaces): general items are in a course with `code: null`, `section: null`; the next labelled row after a spacer is a course. Coded A1: first course has that code and no `code: null` course exists. Blank A1 followed directly by a spacer: no `code: null` course.
- **Sections and course-level items (O24).** Items under `Pre lecture`, `Lecture`, `Post lecture` carry the label as written. `Pre-Lecture` and `POST LECTURE` are sections. `Tutorial`, `Assignment 2` and `Test` rows after post-lecture items are items with `section: null`; an unticked `Test` has `marks == []`; a row after it has `section: null` and is not under it. A section row after a course-level item opens nothing. An unticked row with another label is an item of the current section. A section name straight after a spacer is a course row. A new course starts with no section.
- **Cells (O25).** `TRUE`, `FALSE`, blank in one row give exactly two marks with the right `done` and `col`. Lower-case and padded values work. `x` gives an `unexpected_cell` warning with the row and column and no mark. Ticks on a course row and on a section row give `marks_on_heading_row` and aren't stored.
- **Columns and dates (O26).** `4/8` in a `31S2` file gives `2031-08-04`, `suspect: false`. Two columns with the same heading stay two columns and their marks stay separate. A column with a mark and no heading is listed with `heading: ""`, `date: null`, `suspect: true`. A column with neither isn't listed. `Week 1`, `31/2`, `4/13`, `4/8/31` and `0/5` give `date: null`, `suspect: true`, heading kept. `29/2` is a date for a leap year code and null otherwise. Out-of-order and weekend headings still get dates and `suspect: false` (T6 changes this; the test says so in a comment). Direct tests of `_assign_dates`.
- **Legend, spacer, optional (O28).** Legend and spacer rows give no items, and legend text gives no warning. A legend row inside a block acts as a spacer. `optional` cases from requirement 22.
- **Document.** `to_json_bytes` of the `example_rows` document has the key order of requirement 26, and importing twice gives equal bytes. Warning order follows requirement 27. A date-row-only file gives columns and `courses: []`.
- **Builder.** `checklist_csv` defaults to CRLF with no final newline, and `write_checklists` writes files the importer accepts.

### Key decisions and rejected alternatives

- **Unreadable or empty chosen file fails the source.** Rejected: listing it under `skipped` and returning an empty document. The checklist has one input file, so that would replace good staging with an empty one (scope §4 item 6). Rejected: falling back to the next-highest file, which would import an older semester without saying so.
- **Classification by name, not by ticks.** Rejected in the scope: "a label with no ticks is a section" (hazard 14), and placing everything after post-lecture under it (hazard 15).
- **`None` from `_assign_dates` means suspect.** Rejected: returning a `(date, suspect)` pair. Through T6 the two always agree, so the pair would add a state ("dated but suspect") that the scope rules out.
- **Ticks on heading rows aren't stored.** The scope gives course and section rows no `marks` field. The warning is the signal (hazard 30).
- **Own doc file.** Rejected: adding a section to `docs/extract-package.md`, which #55 and #56 may edit at the same time.
- **No `date_unparsed` warning for a heading that isn't `D/M`.** That code is defined for export dates with a field label as detail. `suspect: true` on the column already carries it, and T6 adds the count warning.

## Acceptance criteria

- [ ] O22: with several coded files, only the highest is read, and the others' names appear nowhere in the document.
- [ ] `no_semester_code` warning per uncoded file; the four `SourceFailed` reasons of requirements 5 and 9, plus the two from `list_export_files`.
- [ ] O23: blank A1 gives a `code: null` course whose items have `section: null`; coded A1 gives a first course with that code.
- [ ] O24: tutorial, assignment and test rows are items with `section: null`; an unticked one has `marks: []` and nothing is placed under it.
- [ ] O25: `TRUE`, `FALSE` and blank stay distinct; other text gives `unexpected_cell`.
- [ ] O26: `4/8` in a `31S2` file gives `2031-08-04`; a heading that isn't `D/M` gives `date: null, suspect: true`; every other column has `suspect: false`.
- [ ] O28: legend and spacer rows give no items; CRLF and a missing final newline read correctly; the `optional` flag follows the whole word.
- [ ] `marks_on_heading_row` is raised for ticks on a course or section row.
- [ ] Marks refer to columns by index, and duplicate headings stay separate columns.
- [ ] Date assignment is in the single function `_assign_dates`.
- [ ] The importer writes nothing, prints nothing and doesn't refer to `load_settings` or `find_repo_root` (`tests/test_extract_guard.py` passes unchanged).
- [ ] `staging.py`, `text.py`, `tests/synthetic_exports/__init__.py`, `pyproject.toml` and `uv.lock` are unchanged.
- [ ] Tests written and passing for every requirement above; all fixture values invented and built into `tmp_path`.
- [ ] `npm run check` passes and CI is green.
- [ ] Permanent documentation updated: `docs/extract-checklist.md` describes the document format, the row rules, the warning codes and failure reasons, and what T6 changes.

## Design notes

### Example

Input `Example checklist - 31S2 - Example.csv` (`.` is a blank cell, rows end in CRLF):

```
row 1   <spaces>          , 4/8  , 5/8  , Notes
row 2   General item      , TRUE , .    , .
row 3   .                 , .    , .    , .
row 4   ABCD123           , .    , .    , .
row 5   Pre lecture       , .    , .    , .
row 6   Optional reading  , TRUE , FALSE, .
row 7   Tutorial          , .    , TRUE , .
row 8   Test              , .    , .    , .
row 9   .                 , .    , .    , .
row 10  .                 , Key  , .    , .
```

Document:

```json
{
  "schema_version": 1,
  "source": "course_checklist",
  "source_file": "Example checklist - 31S2 - Example.csv",
  "semester": "31S2",
  "year": 2031,
  "columns": [
    {"col": 1, "heading": "4/8", "date": "2031-08-04", "suspect": false},
    {"col": 2, "heading": "5/8", "date": "2031-08-05", "suspect": false},
    {"col": 3, "heading": "Notes", "date": null, "suspect": true}
  ],
  "courses": [
    {"code": null, "items": [
      {"row": 2, "label": "General item", "section": null, "optional": false,
       "marks": [{"col": 1, "done": true}]}
    ]},
    {"code": "ABCD123", "items": [
      {"row": 6, "label": "Optional reading", "section": "Pre lecture", "optional": true,
       "marks": [{"col": 1, "done": true}, {"col": 2, "done": false}]},
      {"row": 7, "label": "Tutorial", "section": null, "optional": false,
       "marks": [{"col": 2, "done": true}]},
      {"row": 8, "label": "Test", "section": null, "optional": false, "marks": []}
    ]}
  ],
  "skipped": [],
  "warnings": []
}
```

(The real file is written by `to_json_bytes` with one key per line.)

### Row state

```
state: course (or none), section (or none), section_ended, after_spacer

date row:   A1 not blank -> course = A1 ; after_spacer = false
spacer/legend            -> after_spacer = true
labelled, after_spacer   -> new course(label) ; section = none ; section_ended = false
labelled, no course yet  -> new course(null), then classify the row as below
section name             -> section = label unless section_ended
other label              -> if course-level label: section = none ; section_ended = true
                            item(section)
```

### Edge cases

- **Indexes.** `row` is 1-based and `col` is 0-based with the label column as 0, so both match the scope's example (`row: 2`, first date column `col: 1`). A quoted cell holding a newline counts as one row.
- **Blank lines in the file** parse as empty rows, which are spacers after padding.
- **Legend rows holding `TRUE` or `FALSE`** are ignored like any legend row. A ticked row whose label was deleted is therefore lost without a warning; the scope defines legend rows this way.
- **Second group of general items** (hazard 30): its first row is read as a course. If it has ticks, `marks_on_heading_row` is the only signal.
- **Unrecognised course-level labels** (hazard 28), e.g. `Quiz` or `Assignment 1 (draft)`: stay under the current section with no warning. Only the owner's real run shows this.
- **Section rows in the `code: null` block** are treated like any other section row.
- **Duplicate course codes** give two courses, in order, with no warning.
- **A heading `TRUE`** is a heading, not a mark: its column has `date: null, suspect: true`.
- **Many `unexpected_cell` warnings.** A free-text column gives one warning per filled cell on a labelled row. T7's summary prints only the count.
- **Whitespace** is whatever `str.strip()` removes, which includes U+00A0.
- **File name parts** are compared exactly: ` 31S2` with a stray space (from a double space in the name) isn't a code.

### For later tasks

- **T6 (#58)** replaces the body of `_assign_dates`, adds `suspect_date_columns`, and updates the test that currently expects out-of-order and weekend headings to keep their dates.
- **T7 (#59)** calls `import_checklist(private_dir / "sheets")` and catches `SourceFailed`. `skipped` is always empty, so the checklist never causes exit code 1 through a skipped file, only through `SourceFailed`.

## Open Questions

None block the work. Assumptions made in their place:

- ASSUMED: the public entry point is `import_checklist(folder: Path) -> ChecklistDocument` (because the issue fixes the module and its input and output but not the function name, and T7 wires it up after reading the merged code).
- ASSUMED: a chosen file that isn't valid CSV, or has no rows, fails the whole source with a fixed reason, and `skipped` stays empty (because the checklist has one input file, and an empty document would overwrite good staging). **[data]**
- ASSUMED: if a file name has several parts that look like a semester code, the first is used (because the real names have exactly one, and a fixed rule keeps the result deterministic). **[data]**
- ASSUMED: the code must be upper-case `S` with ASCII digits and no surrounding spaces in its part (because the scope says "exactly", and a near-miss file is reported by `no_semester_code` rather than guessed at). **[data]**
- ASSUMED: labels, course codes, section names and headings are stored with surrounding whitespace removed and otherwise as written (because the scope classifies rows "by the stripped label", and A1 in the real sheet is spaces only). **[data]**
- ASSUMED: section and course-level names are compared after lower-casing, turning hyphens into spaces and collapsing runs of whitespace (because the scope says case ignored and hyphens as spaces; collapsing whitespace only makes a typed double space harmless). **[data]**
- ASSUMED: a course-level label may have its number with or without a space (`Test 2`, `Test2`), and nothing else after it (because the scope says "optionally followed by a number", and a missed course-level row silently stays under post-lecture, hazard 28). **[data]**
- ASSUMED: after a course-level item, a later section row in the same block doesn't open a section (because the scope says every later item in the block has `section: null`; the real sheet has no such row). **[data]**
- ASSUMED: a first labelled row after a spacer is a course row even if its label is a section or course-level name (because the scope's table lists the course rule first). **[data]**
- ASSUMED: ticks on a course or section row aren't stored and don't make a column listed; only `marks_on_heading_row` records them (because the scope gives those rows no marks field). **[data]**
- ASSUMED: `unexpected_cell` is raised for course, section and item rows, not for legend rows or the date row, and its detail is the position only (because legend text is expected, and cell text adds nothing the owner can't look up by position). **[data]**
- ASSUMED: a legend row holding `TRUE` or `FALSE` is ignored like any other, with no warning (because the scope defines a legend as any row with a blank label and no warning code for it).
- ASSUMED: a course with no items is listed, a `code: null` course exists only if a labelled row comes before the first spacer, and an empty section leaves no trace (because the document shape has no section list, and an empty course is still a row in the sheet). **[data]**
- ASSUMED: a column with marks and a blank heading is listed with `heading: ""`, `date: null`, `suspect: true` (because a blank heading isn't `D/M`, and dropping the column would lose ticks). **[data]**
- ASSUMED: a `D/M` heading that isn't a real date in the semester's year (`31/2`) gives `date: null, suspect: true`, and zero-padded `04/08` is accepted (because neither can be mistaken for another date). **[data]**
- ASSUMED: no warning is added for a suspect column in this task (because the only code the scope defines for it, `suspect_date_columns`, belongs to T6).
- ASSUMED: `col` is the 0-based CSV column index and `row` the 1-based CSV row (because that is the only reading under which the scope's example, `row: 2` for the first item and `col: 1` for the first date column, is consistent). **[data]**
- ASSUMED: the format is documented in a new `docs/extract-checklist.md`, and `docs/extract-package.md` and the README aren't edited (because #55 and #56 are being built in parallel and may edit those files).
- ASSUMED: the builder exposes `write_checklists(folder)` for the full synthetic set, and the runnable script that calls it is left to T7 (because the T7 task lists the script as its own deliverable).
