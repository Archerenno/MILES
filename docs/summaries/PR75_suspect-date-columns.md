# PR #75: Suspect date columns in the course checklist

Issue #58 (task T6 of epic #4, ML-03 one-off data extraction). Branch `feat/issue-58-suspect-date-columns`. Plan: `plan/issue-58-suspect-date-columns.md`. Review: approved in round 1, nothing declined. CI `backend` and `frontend` green. All examples below are invented.

## 1. Criticality
Criticality: med

- Technical risk: med. Two acceptance criteria have no automated test: the comment on the 21-day limit (row 17 of §7), and that only the listed files changed (row 18). Otherwise the change is contained: one function and one warning in a well-tested module that nothing calls until the import command (#59) exists. If the rule were wrong, ticks would reach the staging file with a wrong date or with none. Reverting or fixing the PR and importing again would put that right, because the sheet is never changed and every tick and heading is kept.
- Design decisions: low. The owner can't see or run anything new until #59. The rule itself comes from the epic's scope, and the choices in §2 fill in its details.
- Considered higher: high for technical risk, because the rule rests on two questions the owner hasn't answered (§5.1, §5.2), and the scope says this task may be rated higher. It doesn't apply: no real data is stored yet, staging can be rebuilt, and either answer needs only a small follow-up.
- Criteria resting only on testing-table rows: 17, 18

The permanent-docs criterion is still open. Finish meets it by committing §6. Whether all fixture values are invented can't be tested either. The ones this branch adds are generic labels and 2031 dates.

## 2. Design decisions

Nothing visible changes today: there is no command or screen. These choices take effect when #59 runs the importer. Largest first.

### 2.1 A date that looks wrong is removed, not guessed

In the latest sheet, the first five date headings are left over from an earlier one, but the ticks under them are real. Before, those ticks got the wrong dates and nothing said so. Now the five columns keep their ticks and the heading as written, have no date, and are marked `suspect`. One warning says how many there are.

The scope chose this. Filling in the week before the sixth column is probably right, but a wrong guess would look like real data. Dropping the columns would lose real ticks. The cost is that those ticks have no date until the owner answers §5.1, and the migration (#10) must decide what to do with them.

### 2.2 The last date is trusted, and the rule works backwards from it

The wrong headings are in order among themselves, so order alone wouldn't catch them. The importer starts at the last date and walks left for as long as every date is a Monday to Friday, is earlier than its neighbour, and is at most 21 days from it. Everything left of where it stops is suspect.

This comes from the scope. The 21 days are a guess (§5.2). The planner added (`ASSUMED:`) that if the last date is on a weekend, no date is trusted. §4.2 shows what happens if the last heading is itself wrong.

### 2.3 Headings that aren't dates don't affect the rule

A column headed `Notes`, or with no heading, is skipped. It is still `suspect` with no date, as before, but it isn't counted in the warning. The planner chose this. Otherwise one `Notes` column at the end of the sheet would remove every date.

## 3. What was built

### 3.1 Finding the trusted dates

When a sheet is copied for a new semester, its first headings can be left unchanged. They are real dates, so the importer used to accept them. It now applies the rule in §2.2 in `_assign_dates` in `src/miles/extract/checklist.py`, which is still the only place where a column's date is decided.

For example, take a semester 2 sheet for 2031 with the headings `3/3, 4/3, 5/3, 6/3, 8/3, 4/8, 5/8`. The walk accepts `5/8` and `4/8`, then stops at `8/3`, a Saturday five months earlier. The first five columns lose their dates and the last two keep theirs.

### 3.2 Telling the owner

If any column loses its date this way, the result has one `suspect_date_columns` warning with the file name and the number of columns. It always comes last, so the order of the other warnings is unchanged. #59 will print the count, and it should be 5 for the real sheet (§5.3).

### 3.3 Ticks stay where they were

Ticks point to a column by position, not by date. That didn't change, so two columns both headed `4/8` keep separate ticks even when only the second has a date (row 2).

### 3.4 Invented test sheets

`tests/synthetic_exports/checklist.py` can now build a sheet with five wrong leading headings, either from months earlier or duplicating the following week. Three older tests expected the old behaviour and were changed, and the warning-order test was extended, as the plan listed.

## 4. Technical notes

### 4.1 Built as planned

No divergence in behaviour. The staging file has the same fields in the same order, and there is no new dependency or setting.

### 4.2 Known limits

The first three were run for this summary.

- **A break of three whole weeks is too long for the limit.** The limit counts from the last class day to the next one. Friday to Monday with three weeks off between them is 24 days, so every column before the break loses its date (row 16). Two weeks off is 17 days, which is fine. The scope's question asks about breaks *longer* than three weeks, so §5.2 words it differently.
- **A wrong last heading is trusted.** With `4/8, 5/8, 6/3`, the wrong `6/3` keeps its date and the two right columns lose theirs (row 14). The warning count is the only sign.
- **A sheet that runs into January** has the same problem. Every date gets the semester code's year, so the January columns are dated a year early and trusted, and the December ones lose their dates (row 15). The planner assumed that a semester doesn't cross the new year.
- **One wrong date or weekend date in the middle** makes every column before it suspect as well.
- **Wrong headings that fit the rule aren't noticed**: weekdays, in order, and within 21 days of the right ones. The scope says the real ones are months out or duplicates, so they don't fit.

### 4.3 For the next tasks

- **#59** must show the `suspect_date_columns` count in its summary.
- **ML-04 (#10)** gets ticks in columns with no date and must not drop them silently.

## 5. Anything the human should check

None of this blocks the merge, but §5.1 and §5.2 should be answered before ML-04 (#10) uses the dates. This summary didn't open the real sheet, so it couldn't check any of these.

### 5.1 Are the first five date columns the week before the sixth?

In your latest checklist tab, are the first five date columns really the Monday to Friday just before the sixth column? If so, a small follow-up can give those ticks their right dates. If not, or if you don't know, they stay without a date.

### 5.2 Does the semester have a break of three weeks or more?

In the latest semester, are there ever three or more whole weeks with no date columns between two class days? If so, the 21-day limit is too short: every column before that break would lose its date, although the ticks are kept. The fix is to change one number.

### 5.3 The first real import

When you first run the import command (#59), the suspect count for the checklist should be 5. A much higher number points to a long break (§5.2), a wrong or weekend date later in the sheet, or a wrong last heading (§4.2).

## 6. Proposed doc changes

For Finish to apply. The README and `plan/MASTER_PLAN.md` don't mention #58 and need no change.

### 6.1 `docs/extract-checklist.md`

**Intro.** Replace the first paragraph with:

```markdown
`miles.extract.checklist` turns the latest semester's checklist CSV into the `course_checklist` staging document (ML-03, epic #4). The import command (#59) calls it, and the migration (ML-04, #10) reads its output. The shared base, staging envelope and JSON format are in [`extract-package.md`](extract-package.md). All values below are invented. (From PR #67, issue #57, and PR #75, issue #58.)
```

**"Document".** Leave the JSON example as it is, because `test_document_matches_the_documented_example` checks it.

**"Dates".** Replace the whole section with:

````markdown
## Dates

A heading is a date if it is `D/M`, one or two digits each, and that day exists in `year`. Anything else gives `date: null, suspect: true` and no warning.

A sheet's first date headings can be left over from an earlier sheet: real dates, but the wrong ones. So only dates in the **trusted run** are kept. It is the longest run of dated columns that ends at the last one and in which:

- every date is a Monday to Friday,
- each date is later than the one before (an equal date ends the run),
- no step is more than `MAX_STEP_DAYS` (21) days.

Headings that aren't dates are skipped: they neither end the run nor join it. Every dated column before the run gets `date: null, suspect: true`. Its heading and marks are kept, it isn't corrected to a guessed date, and one `suspect_date_columns` warning gives the number of such columns:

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
````

**"Warnings and failures".** Add this as the last row of the warnings table:

```markdown
| `suspect_date_columns` | Dated columns before the trusted run have no date (see [Dates](#dates)) | number of columns |
```

Replace the sentence after the table with:

```markdown
They are listed in that order, except that `unexpected_cell` and `marks_on_heading_row` are mixed together in row order.
```

**"Known limits".** Add before the last item:

```markdown
- **Long breaks.** A step of more than 21 days makes every earlier date suspect. Three whole weeks off, from a Friday to a Monday, is 24 days.
- **Wrong date late in the sheet.** A wrong or weekend date in the middle makes every date before it suspect too. If the last date is on a weekend, every date is suspect. If the last date is wrong but on a weekday, it is trusted and the right ones before it are suspect.
- **Sheets that run into January.** Every date gets the semester code's year, so January dates come out a year early and are trusted, and the earlier ones are suspect.
- **Wrong dates that fit the rule** (weekdays, in order, within 21 days of the right ones) aren't noticed.
```

### 6.2 `docs/TESTING_AND_EVALUATION.md`, section 7

The other rows were run on this branch and still give their documented output. Four rows change, and the second and third aren't in the plan's list:

- **"Until #58: a wrong but real date heading isn't flagged"**: delete it. Rows 1 to 10 and 13 to 16 of §7 replace it.
- **"The year comes from the file's semester code"**: replace it with row 12. 29 February 2032 is a Sunday, so the old input now gives a suspect column.
- **"Columns with the same heading stay separate..."**: replace it with row 11. The first of two equal dates is now suspect.
- **"Every date comes from the one function #58 will change..."**: rename it to "Every date comes from one function (switching it off removes all dates)". The rest stays.

Don't add row 17 or 18, which check this branch, or row 19, which is already there. Drop the row numbers and the Verified column, as in the existing table. Replace the first sentence of the section with:

```markdown
Covers the course checklist importer, `miles.extract.checklist` (PR #67, issue #57), and its suspect date columns (PR #75, issue #58).
```

### 6.3 `docs/TODO.md`, under "Data extraction (ML-03)"

Remove "Merge #58 before relying on checklist dates" and "#58: what to update with the suspect-date rule". In "Owner to review the checklist format assumptions", change "before #58 and #59 build on them" to "before #59 builds on them". Add:

```markdown
- **Owner to answer two questions about the checklist dates, before ML-04 (#10) uses them.** Are the first five date columns of the latest tab the Monday to Friday before the sixth? If so, a follow-up can date their ticks. Does that semester have a break of three or more whole weeks? If so, raise `MAX_STEP_DAYS` in `src/miles/extract/checklist.py`, because every date before the break is dropped. (From PR #75.)
- **#59: show the `suspect_date_columns` count in the summary.** It should be 5 for the real sheet. A much higher number means a long break, or a wrong date late in the sheet. (From PR #75.)
- **ML-04 (#10): handle checklist ticks whose column has no date.** Their heading is kept. Don't drop them silently. (From PR #75.)
```

## 7. Manual testing for this branch

Run `npm run setup` first if the worktree has no `.venv`, then run every command in one Git Bash shell from the root of the worktree. The app doesn't need to be running. All data is invented and goes into new temporary folders. `uv` may print a `VIRTUAL_ENV ... will be ignored` warning, which doesn't matter.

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

An `item` line shows the row number, label, section, `optional` or `-`, then each tick as `column=True` or `column=False`. Below, `;` separates output lines. The first line (`file 31S2 2031 'Example checklist - 31S2 - Example.csv'`) is left out unless it matters. In August 2031, the 4th is a Monday.

Expected outputs were worked out from the plan, the scope and a calendar before anything was run. Every row then gave the expected result, apart from the label text in row 9 (see the verification run).

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| 1. Five leading headings from months earlier lose their dates and keep their ticks | `NEW; PUT "$N" ',3/3,4/3,5/3,6/3,8/3,4/8,5/8,6/8,7/8,8/8\r\nGeneral item,TRUE,,FALSE,,,FALSE,,TRUE,,'; SHOW` | `col 1 '3/3' None suspect`; `col 2 '4/3' None suspect`; `col 3 '5/3' None suspect`; `col 4 '6/3' None suspect`; `col 5 '8/3' None suspect`; `col 6 '4/8' 2031-08-04 ok`; `col 7 '5/8' 2031-08-05 ok`; `col 8 '6/8' 2031-08-06 ok`; `col 9 '7/8' 2031-08-07 ok`; `col 10 '8/8' 2031-08-08 ok`; `course None`; `item 2 'General item' None - 1=True 3=False 6=False 8=True`; `warn suspect_date_columns 'Example checklist - 31S2 - Example.csv' '5'` | cli | ✅ auto: cols 1-5 `None suspect`, cols 6-10 dated 4 to 8 Aug 2031, ticks at 1, 3, 6, 8, warning `'5'` |
| 2. Five leading headings that duplicate the next five lose their dates, and ticks under equal headings stay separate | `NEW; PUT "$N" ',4/8,5/8,6/8,7/8,8/8,4/8,5/8,6/8,7/8,8/8\r\nGeneral item,TRUE,,,,,FALSE,,,,'; SHOW` | `col 1 '4/8' None suspect`; `col 2 '5/8' None suspect`; `col 3 '6/8' None suspect`; `col 4 '7/8' None suspect`; `col 5 '8/8' None suspect`; `col 6 '4/8' 2031-08-04 ok`; `col 7 '5/8' 2031-08-05 ok`; `col 8 '6/8' 2031-08-06 ok`; `col 9 '7/8' 2031-08-07 ok`; `col 10 '8/8' 2031-08-08 ok`; `course None`; `item 2 'General item' None - 1=True 6=False`; `warn suspect_date_columns 'Example checklist - 31S2 - Example.csv' '5'` | cli | ✅ auto: cols 1-5 `None suspect`, cols 6-10 dated 4 to 8 Aug 2031, ticks `1=True 6=False`, warning `'5'` |
| 3. Weekdays in order, across a weekend, are all trusted | `NEW; PUT "$N" ',7/8,8/8,11/8,12/8'; SHOW` | `col 1 '7/8' 2031-08-07 ok`; `col 2 '8/8' 2031-08-08 ok`; `col 3 '11/8' 2031-08-11 ok`; `col 4 '12/8' 2031-08-12 ok`. No `warn` line | cli | ✅ auto: all four columns dated and `ok`, no `warn` line |
| 4. A leading weekend date is suspect | `NEW; PUT "$N" ',9/8,11/8'; SHOW` | `col 1 '9/8' None suspect`; `col 2 '11/8' 2031-08-11 ok`; `warn suspect_date_columns 'Example checklist - 31S2 - Example.csv' '1'` | cli | ✅ auto: `9/8` `None suspect`, `11/8` dated 2031-08-11, warning `'1'` |
| 5. A step of exactly 21 days is allowed | `NEW; PUT "$N" ',4/8,25/8'; SHOW` | `col 1 '4/8' 2031-08-04 ok`; `col 2 '25/8' 2031-08-25 ok`. No `warn` line | cli | ✅ auto: 2031-08-04 and 2031-08-25 both `ok`, no `warn` line |
| 6. A step of 22 days makes every earlier date suspect | `NEW; PUT "$N" ',28/7,4/8,26/8'; SHOW` | `col 1 '28/7' None suspect`; `col 2 '4/8' None suspect`; `col 3 '26/8' 2031-08-26 ok`; `warn suspect_date_columns 'Example checklist - 31S2 - Example.csv' '2'` | cli | ✅ auto: `28/7` and `4/8` `None suspect`, `26/8` dated 2031-08-26, warning `'2'` |
| 7. A leading date later than the next one is suspect | `NEW; PUT "$N" ',6/8,4/8,5/8'; SHOW` | `col 1 '6/8' None suspect`; `col 2 '4/8' 2031-08-04 ok`; `col 3 '5/8' 2031-08-05 ok`; `warn suspect_date_columns 'Example checklist - 31S2 - Example.csv' '1'` | cli | ✅ auto: `6/8` `None suspect`, `4/8` and `5/8` dated, warning `'1'` |
| 8. Headings that aren't dates are skipped by the rule and not counted | `NEW; PUT "$N" ',3/3,Notes,4/8,,5/8\r\nGeneral item,,,,TRUE,'; SHOW` | `col 1 '3/3' None suspect`; `col 2 'Notes' None suspect`; `col 3 '4/8' 2031-08-04 ok`; `col 4 '' None suspect`; `col 5 '5/8' 2031-08-05 ok`; `course None`; `item 2 'General item' None - 4=True`; `warn suspect_date_columns 'Example checklist - 31S2 - Example.csv' '1'` (1, not 3) | cli | ✅ auto: `3/3`, `Notes` and `''` `None suspect`, `4/8` and `5/8` dated, tick `4=True`, warning `'1'` |
| 9. The new warning comes after all others | `NEW; PUT "Example.csv" ''; PUT "$N" ',9/8,11/8\r\nGeneral\x92s item,x,\r\n,,\r\nABCD123,TRUE,'; SHOW` | `col 1 '9/8' None suspect`; `col 2 '11/8' 2031-08-11 ok`; `course None`; `item 2 'General\u2019s item' None -`; `course 'ABCD123'`; then five `warn` lines in this order: `no_semester_code 'Example.csv' ''`; and, each with the file name `'Example checklist - 31S2 - Example.csv'`, `encoding_repaired` with `'1'`, `unexpected_cell` with `'row 2 col 1'`, `marks_on_heading_row` with `'row 4'`, `suspect_date_columns` with `'1'` | cli | ✅ auto: item label printed with the escape code exactly as expected, col 1 `None suspect`, col 2 dated, five warnings in the listed order with `suspect_date_columns` last |
| 10. The staging file's fields are unchanged; a suspect column has a null date and its heading | `NEW; PUT "$N" ',3/3,4/8'; uv run --frozen python -c "import sys, json, pathlib; from miles.extract.checklist import import_checklist as f; from miles.extract.staging import to_json_bytes as j; d = json.loads(j(f(pathlib.Path(sys.argv[1])))); print(list(d)); print(d['columns']); print(d['warnings'])" "$D"` | `['schema_version', 'source', 'source_file', 'semester', 'year', 'columns', 'courses', 'skipped', 'warnings']`; `[{'col': 1, 'heading': '3/3', 'date': None, 'suspect': True}, {'col': 2, 'heading': '4/8', 'date': '2031-08-04', 'suspect': False}]`; `[{'code': 'suspect_date_columns', 'file': 'Example checklist - 31S2 - Example.csv', 'detail': '1'}]` | cli | ✅ auto: the three printed lines match exactly |
| 11. Columns with the same heading stay separate and only the last keeps its date; a column with no heading is listed only if ticked | `NEW; PUT "$N" ',4/8,4/8,,\r\nGeneral item,TRUE,FALSE,,TRUE'; SHOW` | `col 1 '4/8' None suspect`; `col 2 '4/8' 2031-08-04 ok`; `col 4 '' None suspect`; `course None`; `item 2 'General item' None - 1=True 2=False 4=True`; `warn suspect_date_columns 'Example checklist - 31S2 - Example.csv' '1'`. No `col 3` line | cli | ✅ auto: col 1 `None suspect`, col 2 dated, col 4 listed and no col 3, ticks `1=True 2=False 4=True`, warning `'1'` |
| 12. The year comes from the file's semester code | `NEW; PUT "Example - 28S1.csv" ',29/2'; SHOW` | `file 28S1 2028 'Example - 28S1.csv'`; `col 1 '29/2' 2028-02-29 ok`. No `warn` line | cli | ✅ auto: `file 28S1 2028`, col 1 dated 2028-02-29 `ok`, no `warn` line |
| 13. Known limit: if the last date is on a weekend, every date is suspect | `NEW; PUT "$N" ',7/8,8/8,9/8'; SHOW` | `col 1 '7/8' None suspect`; `col 2 '8/8' None suspect`; `col 3 '9/8' None suspect`; `warn suspect_date_columns 'Example checklist - 31S2 - Example.csv' '3'` | cli | ✅ auto: all three columns `None suspect`, warning `'3'` |
| 14. Known limit: a wrong last date is trusted and the right ones before it are suspect | `NEW; PUT "$N" ',4/8,5/8,6/3'; SHOW` | `col 1 '4/8' None suspect`; `col 2 '5/8' None suspect`; `col 3 '6/3' 2031-03-06 ok`; `warn suspect_date_columns 'Example checklist - 31S2 - Example.csv' '2'` | cli | ✅ auto: `4/8` and `5/8` `None suspect`, `6/3` dated 2031-03-06 `ok`, warning `'2'` |
| 15. Known limit: in a sheet that runs into January, the January dates come out a year early and trusted | `NEW; PUT "$N" ',1/12,2/12,6/1,7/1'; SHOW` | `col 1 '1/12' None suspect`; `col 2 '2/12' None suspect`; `col 3 '6/1' 2031-01-06 ok`; `col 4 '7/1' 2031-01-07 ok`; `warn suspect_date_columns 'Example checklist - 31S2 - Example.csv' '2'` | cli | ✅ auto: `1/12` and `2/12` `None suspect`, `6/1` and `7/1` dated January 2031 `ok`, warning `'2'` |
| 16. Known limit: three whole weeks off (a Friday to a Monday, 24 days) makes every date before the break suspect | `NEW; PUT "$N" ',8/8,1/9'; SHOW` | `col 1 '8/8' None suspect`; `col 2 '1/9' 2031-09-01 ok`; `warn suspect_date_columns 'Example checklist - 31S2 - Example.csv' '1'` | cli | ✅ auto: `8/8` `None suspect`, `1/9` dated 2031-09-01 `ok`, warning `'1'` |
| 17. The 21-day limit is one named number, marked as unconfirmed | `grep -B 2 "^MAX_STEP_DAYS = " src/miles/extract/checklist.py` | The last line is `MAX_STEP_DAYS = 21`. The comment above it says that it is an assumption awaiting the owner's answer, and that a longer break marks every earlier column suspect | cli | ✅ auto: last line `MAX_STEP_DAYS = 21`; comment says "An assumption awaiting the owner's answer: a real break longer than this marks every earlier column suspect." |
| 18. Only the checklist importer, its test builder and its tests changed (this branch only) | `git diff --name-only origin/main...HEAD -- src tests frontend package.json pyproject.toml uv.lock` | Exactly three lines: `src/miles/extract/checklist.py`, `tests/synthetic_exports/checklist.py`, `tests/test_extract_checklist.py` | cli | ✅ auto: exactly the three listed paths, after a fresh `git fetch` |
| 19. The automated tests pass on Windows (CI only covers Linux) | On Windows: `uv run --frozen pytest -q tests/test_extract_checklist.py tests/test_extract_guard.py` | The last line reports only passed tests. Exit code 0 | cli | ✅ auto: `104 passed in 0.35s` on Windows 11, exit code 0 |

### Verification run
- Commit: b26103a · Date: 2026-12-14 · Result: FAILED
- ✅ 18 · ❌ 1 · 👤 0 (of which 0 were automatable rows that could not run)
- ❌ Row 9: expected `item 2 'General’s item' None -`, saw the same line with the `’` printed as an escape code (a backslash, then `u2019`). It is the same character: the `SHOW` helper above prints labels through `ascii()`, so it can never print the `’` that the row expects. This points to the row's expected text, not the importer. Every other line of the row matched, including the order of the five warnings.
- Row 9 correction, 2026-12-14: Execute checked the imported label and the staging JSON, found both right, and reported the table as wrong. With the owner's approval, the row's expected label now has the escaped text that `SHOW` prints. Nothing else in the row changed. It stays `pending` until it has been run again.

### Verification run 2 (row 9 only)
- Commit: a27d58d · Date: 2026-12-14 · Result: PASS
- Overall: ✅ 19 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- Row 9 was run as written, and every line matched its corrected expected output.
- The other 18 rows were not run again. Their results are from b26103a, and only this summary has changed since then (`git diff --name-only b26103a HEAD`).

## 8. Recommendation

**Ready to merge?** Yes, once Verify passes, above all rows 17 and 18. Finish must also commit the doc changes in §6, which are an acceptance criterion.

**Suggested further changes?** None on this branch. If the answer to §5.2 is yes, raising the limit is a one-number follow-up. If the answer to §5.1 is yes, a follow-up can date the first five columns.
