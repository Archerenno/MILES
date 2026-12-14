# PR #67: Course checklist importer

Issue #57 (task T5 of epic #4, ML-03 one-off data extraction). Branch `feat/issue-57-checklist-importer`. Plan: `plan/issue-57-checklist-importer.md`. Review: approved in round 1. CI `backend` and `frontend` green. All examples below are invented.

## 1. Criticality
Criticality: med

- Technical risk: med. Two acceptance criteria are checked by no automated test (rows 18 and 19 of §7). Otherwise the change is contained: three new files, and nothing calls the importer until the import command (#59) exists. A subtle mistake would put a tick under the wrong item, section or date in the checklist staging file, sometimes without a warning (§4.2). The damage is reversible: the importer only reads the CSV, the staging file can be rebuilt by importing again, and reverting the PR removes the importer completely.
- Design decisions: low. Nothing in MILES behaves differently after this merge. The choices in §2 fill in details of a staging file that only the owner and the migration (#10) will read.
- Considered higher: high, because 14 planner assumptions set what the checklist staging file holds. It doesn't apply: no real data is stored in this format yet, and staging can be rebuilt.
- Criteria resting only on testing-table rows: 18, 19

The permanent-docs criterion is also open. `docs/extract-checklist.md` is drafted in §6.1 and gets committed at Finish.

## 2. Design decisions

There is no visible change today: no command, no screen. These choices take effect when the import command (#59) runs this importer. None is large.

### 2.1 One semester only, and a clear failure instead of a guess

The issue asked for only the latest semester's file to be read. The planner (`ASSUMED:`) settled what happens if that file is empty or isn't valid CSV: the whole checklist import fails with a fixed message. The alternatives were to import the next-oldest semester, which would put the wrong semester in staging without saying so, or to produce an empty result, which would replace a good earlier staging file.

### 2.2 A row's name decides what it is, not its ticks

A row with no ticks could be a heading, or a test that hasn't happened yet. The scope settled this: only pre-lecture, lecture and post-lecture are sections, and everything else is an item. After a tutorial, assignment or test row, the rest of that course belongs to no section. The planner added the details: `Test 2` and `test2` both count, extra spaces and hyphens don't matter, and a later section row in the same course is ignored.

### 2.3 Anything odd is kept or reported, within limits

- A column whose heading isn't a real date keeps its ticks and heading, but has no date and is marked `suspect`. Scope and planner.
- Text in a tick cell is left out, with a warning that gives its position but not the text. The planner chose this so warnings never repeat private text.
- Ticks on a course or section row aren't stored; a warning gives the row. The scope chose the warning, the planner chose not to store them.
- Ticks on a row with no label are ignored with no warning, because the scope treats every such row as part of the colour key. §4.2 shows what that costs.

## 3. What was built

### 3.1 Choosing the file

The checklist is a Google Sheet downloaded as one CSV per semester, with a code such as `31S2` (2031, semester 2) in the file name. The importer picks the highest code and never opens the other files, so a damaged old file can't get in the way. A CSV with no code in its name is ignored with a warning. If two files share the highest code, or none has one, the import fails with a fixed message. This is `import_checklist` in `src/miles/extract/checklist.py`.

### 3.2 Turning the sheet into courses and items

The sheet is laid out for people: blank rows separate courses, headings are rows among the items, and a colour key sits at the bottom. The importer walks down the rows and keeps track of the current course and section. The first labelled row after a blank one starts a course. General items above the first course go into a course with no code. In the older layout, where the first course's code sits in the top-left cell, that code is used instead.

Each item keeps its row number, label, section, whether its label says "optional", and its ticks. `TRUE`, `FALSE` and blank stay distinct: blank means the item didn't apply that day, which isn't the same as not done.

### 3.3 Columns and dates

Each tick points to a column by position, not by date. Two columns with the same heading therefore stay separate, and a wrong heading can't merge their ticks. A heading such as `4/8` becomes `2031-08-04`, with the year taken from the semester code.

All date decisions are in one function, `_assign_dates`, because #58 will add its own rule there. Until then, **a heading that is a real date but the wrong one gets that wrong date and no flag** (row 20). The scope says the real sheet has five such columns, so #58 must be merged before the owner relies on an import.

### 3.4 Invented test sheets

`tests/synthetic_exports/checklist.py` builds small invented sheets with the real export's line endings. #58 and #59 reuse it.

## 4. Technical notes

### 4.1 Built as planned

The code follows the plan's 28 requirements and its example document. The only difference is timing: the plan lists `docs/extract-checklist.md` as a file of this PR, but the pipeline commits permanent docs at Finish. `staging.py`, `text.py`, `pyproject.toml` and `uv.lock` are unchanged, and there is no new dependency.

### 4.2 Known limits

The first three were run for this summary (rows 21 to 23).

- **An item whose label was deleted costs more than its own row.** The unlabelled row counts as a blank row, so its ticks are dropped with no warning. The next labelled row is then read as a new course, its ticks are dropped too, and the rest of the block lands under that false course. If that next row has ticks, a `marks_on_heading_row` warning points to it. If it has none, there is no warning.
- **An unclosed quote in a damaged file swallows the rows after it.** Python's CSV reader merges them into one cell, usually without an error. If the quote is in a label, there is no warning; the sign is one very long label and missing items. If it is in a tick cell, there is one `unexpected_cell` warning.
- **Only `tutorial`, `assignment` and `test` end a section.** A row such as `Quiz` or `Assignment 1 (draft)` after the post-lecture items stays under post-lecture, with no warning.
- **A second group of general items**, after a blank row but before the first course, is read as a course named after its first item.

### 4.3 For the next tasks

- **#58** changes the body of `_assign_dates`, adds its warning in `import_checklist`, and must update `test_out_of_order_and_weekend_headings_keep_their_dates`.
- **#59** calls `import_checklist(<private folder>/sheets)` and catches `SourceFailed`. `skipped` is always empty for this source. A free-text column can produce many `unexpected_cell` warnings, so print counts.

## 5. Anything the human should check

- **The real sheet.** The tests use invented data, and this summary didn't compare the rules with the real file. The first proof is the owner's run of the finished command (#59). Compare the number of courses and items with the sheet, and look for course-level rows with other names than tutorial, assignment or test.
- **The stored format, optional at med.** The plan's `[data]` assumptions are easiest to change before #58 and #59 build on them. The ones with a real alternative are §2.1, the ignored later section row in §2.2, and the dropped ticks in §2.3.

## 6. Proposed doc changes

For Finish to apply. The README needs no change: it already links to `docs/extract-package.md`.

### 6.1 New file `docs/extract-checklist.md`

Full text:

````markdown
# Course checklist importer

`miles.extract.checklist` turns the latest semester's checklist CSV into the `course_checklist` staging document (ML-03, epic #4). #58 adds suspect-date detection, the import command (#59) calls it, and the migration (ML-04, #10) reads its output. The shared base, staging envelope and JSON format are in [`extract-package.md`](extract-package.md). All values below are invented. (From PR #67, issue #57.)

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

Dates are decided only in `_assign_dates`. It doesn't yet notice a heading that is a real date but the wrong one: such a column gets the wrong date and `suspect: false`. #58 changes that. Columns before the last run of plausible dates become suspect, keeping their marks and heading, and a `suspect_date_columns` warning gives their count. The document format stays the same.

## Warnings and failures

| Warning code | Meaning | `detail` |
|---|---|---|
| `no_semester_code` | A CSV's name has no semester code, so it was ignored | empty |
| `encoding_repaired` | Invalid bytes were repaired (shared code) | number of bytes |
| `unexpected_cell` | A cell on a labelled row is neither a tick nor blank. Its text is left out | `row 2 col 3` |
| `marks_on_heading_row` | A course or section row has ticks. They aren't stored | `row 4` |

They are listed in that order, except that the last two are mixed together in row order.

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
- The importer has been tested with invented data only. The first proof against the real sheet is the owner's run of the finished command (#59).
````

### 6.2 `docs/extract-package.md`

Add this line after the first paragraph, so the page that importer authors read first leads to the document's own format. #55 and #56 may add similar lines, so keep theirs when merging.

```markdown
Each importer's own document is described separately: [course checklist](extract-checklist.md) (#57).
```

### 6.3 `docs/TESTING_AND_EVALUATION.md`

Add a section "Manual Checklist Importer Testing (dev/test-only)" with the next free number, its Contents entry, and §7 of this summary without the Verified column. These are new rows; no existing row changes. Leave out row 19, which only makes sense on this branch. #58 must replace row 20.

### 6.4 `docs/TODO.md`, under "Data extraction (ML-03)"

```markdown
- **Compare the checklist staging file with the real sheet at the first import (#59).** Check that the number of courses and items matches. Look for `marks_on_heading_row` warnings, a course that is really an item (its neighbour's label was deleted), and course-level rows with names other than tutorial, assignment or test, which stay under post-lecture with no warning. (From PR #67.)
- **Merge #58 before relying on checklist dates.** Until then, the sheet's wrong leading date headings get wrong dates with `suspect: false`. (From PR #67.)
```

## 7. Manual testing for this branch

Run `npm run setup` first, then run every command in one Git Bash shell from the root of the worktree. The app doesn't need to be running. All data is invented and goes into new temporary folders. `uv` may print a `VIRTUAL_ENV ... will be ignored` warning, which doesn't matter.

Paste this once per shell. `NEW` makes an empty folder, `PUT` writes a file into it, and `SHOW` imports the folder and prints the result.

```bash
N="Example checklist - 31S2 - Example.csv"
NEW() { D=$(mktemp -d); }
PUT() { printf "$2" > "$D/$1"; }
SHOW() { uv run --frozen python -c "
import sys, pathlib
from miles.extract.checklist import import_checklist
from miles.extract.staging import SourceFailed
try:
    d = import_checklist(pathlib.Path(sys.argv[1]))
except SourceFailed as e:
    sys.exit('FAILED: ' + e.reason)
print('file', d.semester, d.year, ascii(d.source_file))
for c in d.columns: print('col', c.col, ascii(c.heading), c.date, 'suspect' if c.suspect else 'ok')
for c in d.courses:
    print('course', ascii(c.code))
    for i in c.items: print('  item', i.row, ascii(i.label), ascii(i.section), 'optional' if i.optional else '-', *(f'{m.col}={m.done}' for m in i.marks))
for w in d.warnings: print('warn', w.code, ascii(w.file), ascii(w.detail))
" "${1:-$D}"; }
```

An `item` line shows the row number, label, section, `optional` or `-`, then each tick as `column=True` or `column=False`. Below, `;` separates output lines. The first line (`file 31S2 2031 'Example checklist - 31S2 - Example.csv'`) is left out unless it matters.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| 1. A whole sheet: general items, a course, a section, course-level items, a legend | `NEW; PUT "$N" '  ,4/8,5/8,Notes\r\nGeneral item,TRUE,,\r\n,,,\r\nABCD123,,,\r\nPre lecture,,,\r\nOptional reading,TRUE,FALSE,\r\nTutorial,,TRUE,\r\nTest,,,\r\n,,,\r\n,Key,,'; SHOW` | `file 31S2 2031 'Example checklist - 31S2 - Example.csv'`; `col 1 '4/8' 2031-08-04 ok`; `col 2 '5/8' 2031-08-05 ok`; `col 3 'Notes' None suspect`; `course None`; `item 2 'General item' None - 1=True`; `course 'ABCD123'`; `item 6 'Optional reading' 'Pre lecture' optional 1=True 2=False`; `item 7 'Tutorial' None - 2=True`; `item 8 'Test' None -`. No `warn` line | cli | ✅ auto: all 10 lines as expected, no `warn` line |
| 2. The staging document's fields and their order | `NEW; PUT "$N" ',4/8\r\nGeneral item,TRUE'; uv run --frozen python -c "import sys, json, pathlib; from miles.extract.checklist import import_checklist as f; from miles.extract.staging import to_json_bytes as j; d = json.loads(j(f(pathlib.Path(sys.argv[1])))); print(list(d)); print(d['source'], d['columns'], d['courses'])" "$D"` | `['schema_version', 'source', 'source_file', 'semester', 'year', 'columns', 'courses', 'skipped', 'warnings']`; `course_checklist [{'col': 1, 'heading': '4/8', 'date': '2031-08-04', 'suspect': False}] [{'code': None, 'items': [{'row': 2, 'label': 'General item', 'section': None, 'optional': False, 'marks': [{'col': 1, 'done': True}]}]}]` | cli | ✅ auto: key order and values as expected |
| 3. Only the latest semester is read or mentioned | `NEW; PUT "Zebra - 30S2 - Old.csv" ''; PUT "Zebra - 31S1 - Old.csv" ''; PUT "$N" ',4/8\r\nGeneral item,TRUE'; SHOW` | First line `file 31S2 2031 'Example checklist - 31S2 - Example.csv'`, then `col 1 '4/8' 2031-08-04 ok`; `course None`; `item 2 'General item' None - 1=True`. `Zebra` appears nowhere, and the two empty files cause no failure | cli | ✅ auto: four lines as expected, no `Zebra`, exit 0 |
| 4. A file without a semester code is ignored with a warning | `NEW; PUT "Example - 32s1.csv" ''; PUT "$N" ',4/8'; SHOW` | `col 1 '4/8' 2031-08-04 ok`; `warn no_semester_code 'Example - 32s1.csv' ''` | cli | ✅ auto: `col 1` and `warn no_semester_code` lines as expected |
| 5. Each whole-source failure has its own message | `NEW; SHOW "$D/missing"; SHOW; PUT "Example.csv" ',4/8'; SHOW; PUT "$N" ''; SHOW; PUT "Other - 31S2.csv" ',4/8'; SHOW; NEW; printf 'x%.0s' $(seq 131073) > "$D/$N"; SHOW` | Six lines, in order: `FAILED: input folder not found`; `FAILED: no input files`; `FAILED: no file with a semester code`; `FAILED: checklist file is empty`; `FAILED: two files share the latest semester code`; `FAILED: checklist file is not valid CSV` | cli | ✅ auto: the six `FAILED:` messages in the expected order |
| 6. Older layout: the top-left cell is the first course's code | `NEW; PUT "$N" 'ABCD123,4/8\r\nLecture,\r\nExample lecture,TRUE'; SHOW` | `col 1 '4/8' 2031-08-04 ok`; `course 'ABCD123'`; `item 3 'Example lecture' 'Lecture' - 1=True`. No `course None` line | cli | ✅ auto: course `ABCD123` with item 3, no `course None` |
| 7. Blank top-left cell followed by a blank row gives no general course | `NEW; PUT "$N" ',4/8\r\n,\r\nABCD123,\r\nExample reading,TRUE'; SHOW` | `col 1 '4/8' 2031-08-04 ok`; `course 'ABCD123'`; `item 4 'Example reading' None - 1=True` | cli | ✅ auto: only course `ABCD123` with item 4 |
| 8. Section names are matched loosely; a test, even unticked, ends sections for the rest of the course | `NEW; PUT "$N" 'ABCD123,4/8\r\nPOST-Lecture,\r\nExample review,TRUE\r\ntest2,\r\nLater item,TRUE\r\nLecture,\r\nLast item,TRUE'; SHOW` | `col 1 '4/8' 2031-08-04 ok`; `course 'ABCD123'`; `item 3 'Example review' 'POST-Lecture' - 1=True`; `item 4 'test2' None -`; `item 5 'Later item' None - 1=True`; `item 7 'Last item' None - 1=True` | cli | ✅ auto: items 3, 4, 5 and 7 as expected; section `None` from `test2` on |
| 9. Ticks, unticked and blank stay distinct; other text gives a warning without the text | `NEW; PUT "$N" ',4/8,5/8,6/8,7/8\r\nGeneral item, true ,False,,Private remark'; SHOW` | Four `col` lines ending in `ok`, then `course None`; `item 2 'General item' None - 1=True 2=False`; `warn unexpected_cell 'Example checklist - 31S2 - Example.csv' 'row 2 col 4'`. `Private remark` appears nowhere | cli | ✅ auto: `1=True 2=False`, warning `row 2 col 4`, no `Private remark` |
| 10. Ticks on a course or section row are reported, not stored | `NEW; PUT "$N" ',4/8\r\n,\r\nABCD123,TRUE\r\nLecture,FALSE\r\nExample lecture,TRUE'; SHOW` | `col 1 '4/8' 2031-08-04 ok`; `course 'ABCD123'`; `item 5 'Example lecture' 'Lecture' - 1=True`; `warn marks_on_heading_row 'Example checklist - 31S2 - Example.csv' 'row 3'`; the same with `'row 4'` | cli | ✅ auto: item 5 stored; `marks_on_heading_row` for rows 3 and 4 |
| 11. Headings that aren't real dates are suspect | `NEW; PUT "$N" ',05/08,31/2,4/13,Week 1,29/2'; SHOW` | `col 1 '05/08' 2031-08-05 ok`; `col 2 '31/2' None suspect`; `col 3 '4/13' None suspect`; `col 4 'Week 1' None suspect`; `col 5 '29/2' None suspect` | cli | ✅ auto: `05/08` ok, other four suspect |
| 12. The year comes from the file's semester code | `NEW; PUT "Example - 32S1.csv" ',29/2'; SHOW` | `file 32S1 2032 'Example - 32S1.csv'`; `col 1 '29/2' 2032-02-29 ok` | cli | ✅ auto: `file 32S1 2032`, `2032-02-29 ok` |
| 13. Columns with the same heading stay separate; a column with no heading is listed only if ticked | `NEW; PUT "$N" ',4/8,4/8,,\r\nGeneral item,TRUE,FALSE,,TRUE'; SHOW` | `col 1 '4/8' 2031-08-04 ok`; `col 2 '4/8' 2031-08-04 ok`; `col 4 '' None suspect`; `course None`; `item 2 'General item' None - 1=True 2=False 4=True`. No `col 3` line | cli | ✅ auto: cols 1, 2 and 4 listed, no `col 3`; three separate marks |
| 14. Legend rows give no items and no warnings | `NEW; PUT "$N" 'ABCD123,4/8\r\nExample reading,TRUE\r\n,\r\n,Key\r\n,"Done, or not needed"'; SHOW` | `col 1 '4/8' 2031-08-04 ok`; `course 'ABCD123'`; `item 2 'Example reading' None - 1=True`. Nothing else | cli | ✅ auto: one course, one item, nothing else |
| 15. "Optional" counts only as a whole word | `NEW; PUT "$N" 'ABCD123,4/8\r\nReading (OPTIONAL),\r\nOptionally read,'; SHOW` | `col 1 '4/8' 2031-08-04 ok`; `course 'ABCD123'`; `item 2 'Reading (OPTIONAL)' None optional`; `item 3 'Optionally read' None -` | cli | ✅ auto: item 2 `optional`, item 3 `-` |
| 16. Line endings, a final newline and a byte-order mark make no difference | `NEW; PUT "$N" ',4/8\r\nGeneral item,TRUE'; A=$(SHOW); PUT "$N" ',4/8\nGeneral item,TRUE\n'; B=$(SHOW); PUT "$N" '\xef\xbb\xbf,4/8\r\nGeneral item,TRUE\r\n'; C=$(SHOW); [ "$A" = "$B" ] && [ "$A" = "$C" ] && echo same; echo "$A"` | `same`, then the `file` line; `col 1 '4/8' 2031-08-04 ok`; `course None`; `item 2 'General item' None - 1=True` | cli | ✅ auto: `same`, then the four expected lines |
| 17. A damaged character is repaired with a warning, and importing changes no file | `NEW; PUT "$N" ',4/8\r\nExample\x92s item,TRUE'; md5sum "$D"/*; SHOW; md5sum "$D"/*; ls -A "$D"` | The two `md5sum` lines are identical and `ls` lists only the CSV. Between them: the `file` line; `col 1 '4/8' 2031-08-04 ok`; `course None`; `item 2 'Example\u2019s item' None - 1=True`; `warn encoding_repaired 'Example checklist - 31S2 - Example.csv' '1'` | cli | ✅ auto: label `'Example’s item'`, `encoding_repaired` `'1'`, checksums identical, only the CSV listed |
| 18. Every date comes from the one function #58 will change (switching it off removes all dates) | `NEW; PUT "$N" ',4/8,5/8\r\nGeneral item,TRUE,'; uv run --frozen python -c "import sys, pathlib; from miles.extract import checklist as c; f = lambda: [(x.date, x.suspect) for x in c.import_checklist(pathlib.Path(sys.argv[1])).columns]; print(f()); c._assign_dates = lambda headings, year: [None] * len(headings); print(f())" "$D"` | `[('2031-08-04', False), ('2031-08-05', False)]`; `[(None, True), (None, True)]` | cli | ✅ auto: both lines as expected; all dates gone once switched off |
| 19. The shared modules and the dependency list are untouched (this branch only) | `git diff --name-only origin/main...HEAD -- src tests pyproject.toml uv.lock` | Exactly three lines: `src/miles/extract/checklist.py`, `tests/synthetic_exports/checklist.py`, `tests/test_extract_checklist.py` | cli | ✅ auto: exactly the three expected files |
| 20. Until #58: a wrong but real date heading isn't flagged | `NEW; PUT "$N" ',3/3,4/3,4/8,5/8'; SHOW` | `col 1 '3/3' 2031-03-03 ok`; `col 2 '4/3' 2031-03-04 ok`; `col 3 '4/8' 2031-08-04 ok`; `col 4 '5/8' 2031-08-05 ok`. No `warn` line | cli | ✅ auto: four `ok` columns, no `warn` line |
| 21. Known limit: an item with a deleted label splits its course | `NEW; PUT "$N" 'ABCD123,4/8\r\nLecture,\r\nExample one,TRUE\r\n,TRUE\r\nExample three,TRUE\r\nExample four,TRUE'; SHOW` | `col 1 '4/8' 2031-08-04 ok`; `course 'ABCD123'`; `item 3 'Example one' 'Lecture' - 1=True`; `course 'Example three'`; `item 6 'Example four' None - 1=True`; `warn marks_on_heading_row 'Example checklist - 31S2 - Example.csv' 'row 5'`. Nothing mentions row 4 | cli | ✅ auto: split into `ABCD123` and `Example three`; only `row 5` warned |
| 22. Known limit: an unclosed quote swallows the rows after it | `NEW; PUT "$N" ',4/8\r\n"General item,TRUE\r\nAnother item,TRUE'; SHOW` | `col 1 '4/8' 2031-08-04 ok`; `course None`; `item 2 'General item,TRUE\nAnother item,TRUE' None -`. One item instead of two, and no `warn` line | cli | ✅ auto: one merged item, no `warn` line |
| 23. Known limit: other course-level names stay in the section | `NEW; PUT "$N" 'ABCD123,4/8\r\nPost lecture,\r\nExample review,TRUE\r\nQuiz,TRUE\r\nTest,TRUE'; SHOW` | `col 1 '4/8' 2031-08-04 ok`; `course 'ABCD123'`; `item 3 'Example review' 'Post lecture' - 1=True`; `item 4 'Quiz' 'Post lecture' - 1=True`; `item 5 'Test' None - 1=True` | cli | ✅ auto: `Quiz` in `Post lecture`, `Test` in no section |
| 24. The automated tests pass on Windows (CI only covers Linux) | On Windows: `uv run --frozen pytest -q tests/test_extract_checklist.py tests/test_extract_guard.py` | The last line reports only passed tests. Exit code 0 | cli | ✅ auto: `88 passed`, exit 0, on Windows 11 |

### Verification run
- Commit: 7968963 · Date: 2026-12-14 · Result: FAILED
- ✅ 23 · ❌ 1 · 👤 0 (of which 0 were automatable rows that could not run)
- Row 17: the label was printed as `'Example\u2019s item'`, not `'Example’s item'`. `\u2019` is the escape for `’`, and the table's own `SHOW` helper prints labels through `ascii()`, so this points to the row's expected text rather than the importer. The repair warning, the unchanged checksum and the file listing all matched.
- Row 17 correction, 2026-12-14: Execute confirmed that the importer is right and reported the table as wrong. The owner then approved changing the row's expected label to the escaped text that `SHOW` prints. Nothing else in the row changed. It stays `pending` until it has been run again.

Second run, row 17 only:
- Commit: 77047f0 · Date: 2026-12-14 · Result: PASS
- Overall: ✅ 24 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- Row 17 was run as written and matched its corrected expected output in full.
- The other 23 rows were not run again. Their results are from 7968963, and only this summary has changed since then (`git diff --name-only 7968963 HEAD`).

## 8. Recommendation

**Ready to merge?** Yes, once Verify passes, above all rows 18 and 19. Finish must also commit `docs/extract-checklist.md` (§6.1), which is an acceptance criterion.

**Suggested further changes?** None needed on this branch. If the owner would rather hear about ticks on an unlabelled row than lose them quietly (§4.2), a small warning would do it. That changes the scope's definition of a legend row, so it is the owner's decision.
