# Course checklist importer

`miles.extract.checklist` turns the latest semester's checklist CSV into the `course_checklist` staging document (ML-03, epic #4). The import command (#59) calls it, and the migration (ML-04, #10) reads its output. The shared base, staging envelope and JSON format are in [`extract-package.md`](extract-package.md). All values below are invented. (From PR #67, issue #57, and PR #75, issue #58.)

## Use

```python
from miles.extract.checklist import import_checklist

document = import_checklist(folder)  # the folder of checklist CSVs
```

It returns a `ChecklistDocument` and writes and prints nothing. The same files always give the same document. A problem with the whole source raises `SourceFailed`; `OSError` propagates.

## Which file is read

A file's semester code is the first part of its name, split on ` - `, that is exactly two digits, a capital `S`, and `1` or `2`: `Example checklist - 31S2 - Example.csv` has the code `31S2`. A part with extra spaces or a small `s` isn't a code.

Only the file with the highest code is opened. Files with a lower code aren't mentioned in the document. Each CSV without a code is ignored with a warning.

## Document

```json
{
  "schema_version": 1,
  "source": "course_checklist",
  "source_file": "Example checklist - 31S2 - Example.csv",
  "semester": "31S2",
  "year": 2031,
  "columns": [
    {"col": 1, "heading": "4/8", "date": "2031-08-04", "suspect": false},
    {"col": 2, "heading": "Notes", "date": null, "suspect": true}
  ],
  "courses": [
    {"code": null, "items": [
      {"row": 2, "label": "General item", "section": null, "optional": false,
       "marks": [{"col": 1, "done": true}]}
    ]},
    {"code": "ABCD123", "items": [
      {"row": 6, "label": "Optional reading", "section": "Pre lecture", "optional": true,
       "marks": [{"col": 1, "done": false}]},
      {"row": 7, "label": "Test", "section": null, "optional": false, "marks": []}
    ]}
  ],
  "skipped": [],
  "warnings": []
}
```

The real file has one key per line.

| Field | Meaning |
|---|---|
| `year` | 2000 plus the code's two digits |
| `columns[].col` | Column index in the CSV. The label column is 0, so the first date column is 1 |
| `columns[].heading` | The date-row cell as written; `""` if blank |
| `columns[].date`, `suspect` | The date, or null. `suspect` is true exactly when `date` is null |
| `courses[].code` | The course row's label. Null for general items above the first course |
| `items[].row` | Row number in the CSV; the date row is 1 |
| `items[].section` | The section row's label as written. Null for an item in no section |
| `items[].optional` | True if the label contains the whole word "optional", in any case. The label isn't altered |
| `items[].marks` | One entry per `TRUE` (`done: true`) or `FALSE` (`done: false`) cell. A blank cell has no entry: the item didn't apply that day |

Labels, codes and headings are stored without surrounding spaces and otherwise as written. Courses and items are in sheet order. `skipped` is always empty, because the source has a single input file.

A column is listed if it has a heading or holds an item's mark. Marks refer to columns by index, so two columns with the same heading stay separate.

## Rows

Row 1 is the date row. If its first cell isn't blank, it is the first course's code (older layout). If it is blank, labelled rows before the first spacer are general items, in a course with `code: null`.

Every later row gets the first role that fits:

| Condition | Role |
|---|---|
| No label | Spacer. Any text or ticks in it belong to the sheet's legend and are ignored, with no warning |
| First labelled row after a spacer | Course row, whatever its label |
| Label is `pre lecture`, `lecture` or `post lecture` | Section row |
| Any other label | Item, in the current section |

A `tutorial`, `assignment` or `test` row, with an optional number, is an item with no section. It also ends sections for the rest of the course: later items have `section: null` even after another section row. Names are compared ignoring case and repeated spaces, with hyphens read as spaces.

Ticks never decide a row's role, so a test with no ticks yet is still an item. A course with no items is listed with `items: []`. A section with no items leaves no trace.

## Dates

A heading is a date if it is `D/M`, one or two digits each, and that day exists in `year`. Anything else gives `date: null, suspect: true` and no warning.

A sheet's first date headings can be left over from an earlier sheet: real dates, but the wrong ones. So only dates in the **trusted run** are kept. It is the longest run of dated columns that ends at the last one and in which:

- every date is a Monday to Friday,
- each date is later than the one before (an equal date ends the run),
- no step is more than `MAX_STEP_DAYS` (21) days.

Headings that aren't dates are skipped: they neither end the run nor join it, because otherwise one `Notes` column at the end would remove every date. Every dated column before the run gets `date: null, suspect: true`. Its heading and marks are kept, it isn't corrected to a guessed date (a wrong guess would look like real data), and one `suspect_date_columns` warning gives the number of such columns:

```json
"columns": [
  {"col": 1, "heading": "3/3", "date": null, "suspect": true},
  {"col": 2, "heading": "4/8", "date": "2031-08-04", "suspect": false}
],
"warnings": [
  {"code": "suspect_date_columns", "file": "Example checklist - 31S2 - Example.csv", "detail": "1"}
]
```

The 21 days are a guess that the owner hasn't confirmed. Dates are decided only in `_assign_dates`.

## Warnings and failures

| Warning code | Meaning | `detail` |
|---|---|---|
| `no_semester_code` | A CSV's name has no semester code, so it was ignored | empty |
| `encoding_repaired` | Invalid bytes were repaired (shared code) | number of bytes |
| `unexpected_cell` | A cell on a labelled row is neither a tick nor blank. Its text is left out | `row 2 col 3` |
| `marks_on_heading_row` | A course or section row has ticks. They aren't stored | `row 4` |
| `suspect_date_columns` | Dated columns before the trusted run have no date (see [Dates](#dates)) | number of columns |

They are listed in that order, except that `unexpected_cell` and `marks_on_heading_row` are mixed together in row order.

| `SourceFailed` reason | Cause |
|---|---|
| `input folder not found`, `no input files` | From `list_export_files` |
| `no file with a semester code` | No CSV's name has a code |
| `two files share the latest semester code` | The latest file is ambiguous |
| `checklist file is empty` | The chosen file has no rows |
| `checklist file is not valid CSV` | Python's `csv` module rejects the chosen file |

A bad chosen file fails the source instead of falling back to an older semester, which would import the wrong one without saying so.

## Known limits

- **Deleted label.** An item row whose label was deleted counts as a spacer. Its ticks are lost without a warning, and the next labelled row is read as a new course. If that row has ticks, `marks_on_heading_row` is the only signal.
- **Second group of general items.** General items after a spacer but before the first course are read as a course, for the same reason.
- **Other course-level names.** A row such as `Quiz` or `Assignment 1 (draft)` stays in the current section, with no warning.
- **Unclosed quote.** In a damaged CSV, an opening quote with no closing one merges all following rows into one cell, usually without a failure. In a label, it gives one very long label and no warning.
- **Blank file.** A chosen CSV holding only a line break or spaces counts as one blank row, so it isn't `checklist file is empty`. It gives a document with no columns, no courses and no warning. The import command refuses to write a document with no courses, so it can't replace good staging.
- **Free-text columns.** Each filled cell on a labelled row gives its own `unexpected_cell` warning, so one column can give many.
- **Repeated course codes** give two courses, in sheet order, with no warning.
- **Long breaks.** A step of more than 21 days makes every earlier date suspect. Three whole weeks off, from a Friday to a Monday, is 24 days; two weeks off is 17 and fine.
- **Wrong date late in the sheet.** A wrong or weekend date in the middle makes every date before it suspect too. If the last date is on a weekend, every date is suspect. If the last date is wrong but on a weekday, it is trusted and the right ones before it are suspect.
- **Sheets that run into January.** Every date gets the semester code's year, so January dates come out a year early and are trusted, and the earlier ones are suspect.
- **Wrong dates that fit the rule** (weekdays, in order, within 21 days of the right ones) aren't noticed.
- The importer has been tested with invented data only. The first proof against the real sheet is the owner's run of the finished command (#59).
