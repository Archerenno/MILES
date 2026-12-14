# Checklist: suspect leading date columns (issue #58, epic #4 task T6)

- Epic scope: `plan/epics/issue-4-one-off-data-extraction/scope.md` (§2.7, §3.8, hazards 13 and 29, open questions 1 and 5).
- Builds on the merged importer from #57 (`src/miles/extract/checklist.py`).
- All example values here are invented.

## Problem statement

In the real sheet, the first five date headings of the latest tab are left over from an earlier tab. They are real `D/M` dates, but the wrong ones: months earlier than, or duplicates of, the sixth heading onwards. The merged importer takes every `D/M` heading as written, so these columns get wrong dates with `suspect: false`, and nothing tells the owner or ML-04.

This task adds the one inferred rule of the importer. It finds the trusted run of date columns at the end of the sheet. Every dated column before it loses its date and is flagged, and its marks and heading are kept. A null date can't be mistaken for a real one.

## Requirements

### Functional

1. **Parsing a heading** is unchanged: `D/M`, one or two digits each, that exists in the semester code's year, gives a date. Anything else gives no date.
2. **Trusted run.** Take the columns whose heading parses to a date, in column order. The trusted run is the longest run of them that ends at the last one and in which:
   - every date is a Monday to Friday in the semester's year,
   - each date is later than the one before (an equal date breaks the run),
   - no step is more than `MAX_STEP_DAYS` (21) days. A step of exactly 21 days is allowed.
3. **Suspect columns.** Every dated column before the trusted run has `date: null`, `suspect: true`, and its `heading` as written. If the last dated column is on a weekend, there is no trusted run and every dated column is suspect.
4. A heading that isn't a date stays `date: null, suspect: true`, as in #57, wherever it is. It doesn't break the run and isn't counted in the warning.
5. **Marks are untouched.** They stay keyed by column index, so two columns with the same heading keep separate marks. No column is dropped and no heading is corrected.
6. **Warning.** When at least one dated column is suspect, the document gets one `suspect_date_columns` warning: `file` is the chosen file's name and `detail` is the count of such columns as a decimal number (`"5"`). It comes after all other warnings. With no such column there is no warning.
7. `MAX_STEP_DAYS = 21` is a named module constant. Its comment says it is an assumption awaiting the owner's answer (scope open question 5, hazard 29).
8. **Synthetic builder.** `tests/synthetic_exports/checklist.py` can build a sheet with five wrong leading headings, with ticks in those columns, in two variants: a week from months earlier (one heading on a Saturday), and duplicates of the next five headings.
9. Row classification, marks, file choice, the document's fields and their order, and all other warnings stay as #57 left them.

### Non-functional

- Deterministic and pure: the same files give the same document. Nothing is written or printed (hard rule 2: the rule is code, no AI).
- No new dependency. Standard library `datetime` only.
- Fixtures are bytes built by test code into `tmp_path`, with invented values only. Nothing under `private/` is read or quoted (hard rule 1).
- Manual steps (hard rule 7): none. The task adds no command, option or setting. The owner sees the result later as one count in the #59 summary.
- No setting or option for the limit (out of scope).

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/extract/checklist.py` | New constants, new helpers, new body of `_assign_dates`, the warning in `import_checklist` |
| `tests/synthetic_exports/checklist.py` | Builder for the sheet with five wrong leading headings |
| `tests/test_extract_checklist.py` | New tests, and updates to the tests the rule changes |

Permanent docs (`docs/extract-checklist.md`, `docs/TESTING_AND_EVALUATION.md`, `docs/TODO.md`) are **Finish-stage work**, listed under "Docs at the Finish stage". Execute doesn't write them.

### `src/miles/extract/checklist.py`

Constants, next to the existing ones:

- `WARN_SUSPECT_DATE_COLUMNS = "suspect_date_columns"`, with a docstring like the other codes: dated columns before the trusted run; `detail` is their count.
- `MAX_STEP_DAYS = 21`, with a comment: an assumption awaiting the owner's answer; a real break longer than this marks every earlier column suspect.

Helpers:

- `_parse_heading(heading: str, year: int) -> date | None`: the body of today's loop in `_assign_dates` (the `_DAY_MONTH` match and the `ValueError` guard), moved unchanged.
- `_trusted_start(days: Sequence[date]) -> int`: the index where the trusted run starts, or `len(days)` if there is none. It walks back from the last date:

```python
def _trusted_start(days: Sequence[date]) -> int:
    """Return the index where the trusted run starts, or ``len(days)``."""
    start = len(days)
    for index in range(len(days) - 1, -1, -1):
        if days[index].weekday() >= 5:
            break
        if start < len(days):
            step = (days[start] - days[index]).days
            if not 0 < step <= MAX_STEP_DAYS:
                break
        start = index
    return start
```

- `_assign_dates(headings, year) -> list[date | None]` keeps its name, signature and role as the only place a column's date is decided. New body: parse every heading, pass the non-null dates to `_trusted_start`, and return the parsed date for a dated column in the trusted run and `None` for every other column. Its docstring states the rule.

`_build_columns` is unchanged: it already sets `suspect` from a null date.

`import_checklist`: build the columns first, then count the columns that are suspect although their heading parses (`_parse_heading(column.heading, year) is not None`). If the count is above zero, append `StagingWarning(code=WARN_SUSPECT_DATE_COLUMNS, file=path.name, detail=str(count))` after `warnings + row_warnings`.

Update the module docstring only if it needs it. Update the `suspect` field docstring on `ChecklistColumn` if its wording no longer fits (it still holds: suspect means `date` is null).

### `tests/synthetic_exports/checklist.py`

- `WRONG_WEEK = ("3/3", "4/3", "5/3", "6/3", "8/3")`: in 2031, Monday to Thursday and a Saturday, months before August.
- `DUPLICATE_WEEK = ("4/8", "5/8", "6/8", "7/8", "8/8")`: the same as the five headings that follow.
- `suspect_rows(leading: Sequence[str] = WRONG_WEEK) -> list[list[str]]`: a small sheet with a blank A1, the headings `*leading, "4/8", "5/8", "6/8", "7/8", "8/8"`, one general item, a spacer, one course with a section and two items, and ticks (`TRUE` and `FALSE`) in both the leading and the later columns. With `DUPLICATE_WEEK`, at least one item has different ticks in two columns that share a heading.

`example_rows` and `write_checklists` stay as they are.

### Tests (`tests/test_extract_checklist.py`)

New, through `import_checklist` on bytes in `tmp_path` unless noted:

1. **O27, wrong week.** `suspect_rows()`: columns 1 to 5 are `(col, heading as written, None, True)`, columns 6 to 10 have dates `2031-08-04` to `2031-08-08` and `suspect: False`. The items' marks in columns 1 to 5 equal the ticks the builder wrote. The warnings are exactly one `suspect_date_columns` with `detail="5"` and the file's name.
2. **O27, duplicates.** `suspect_rows(DUPLICATE_WEEK)`: the same five suspect, and the marks under the two `4/8` columns (1 and 6) stay separate and differ as written.
3. **No suspect column.** `example_rows()`: no suspect column, no warning, dates as before (O26 still holds). `test_write_checklists_is_importable` keeps passing unchanged.
4. **Weekend.** Headings `9/8, 11/8` (Saturday, Monday) give column 1 suspect with a warning `"1"`. A single heading `9/8` gives one suspect column and a warning `"1"` (no trusted run).
5. **21-day limit**, parametrised: `4/8, 25/8` (21 days) gives no suspect column and no warning. `28/7, 4/8, 26/8` (22 days before the last) gives columns 1 and 2 suspect and a warning `"2"`.
6. **Order.** `6/8, 4/8, 5/8`: column 1 suspect. `4/8, 4/8`: column 1 suspect (equal isn't later).
7. **Non-date headings.** `4/8, 5/8, Notes`: dates kept, `Notes` suspect, no warning (already in `test_document_matches_the_documented_example`). `3/3, Notes, 4/8, , 5/8` with a mark under the blank heading: column 1 suspect, the two non-date columns suspect, `4/8` and `5/8` trusted, and the warning's detail is `"1"`.
8. **Warning order.** Extend `test_warning_order` (or add a twin) with a suspect leading heading, and assert `suspect_date_columns` is last.
9. **Constant.** `checklist.MAX_STEP_DAYS == 21`.
10. `_assign_dates` unit cases: `[]` gives `[]`; `["", "4/8", "Notes"]` still gives `[None, date(2031, 8, 4), None]`.

Tests the rule changes:

- `test_out_of_order_and_weekend_headings_keep_their_dates`: rename and invert. `_assign_dates(["6/8", "4/8", "9/8"], 2031)` is now `[None, None, None]` (the last date is a Saturday). Remove the "Issue #58 changes this" comment.
- `test_duplicate_headings_stay_separate`: column 1 is now `(1, "4/8", None, True)`. The marks assertion stays.
- `test_leap_day_depends_on_the_year`: 29 February 2032 is a Sunday, so it would now be suspect. Use code `28S1` (29 February 2028 is a Tuesday) for the leap case; keep `31S1` for the common year.
- Any other test whose date row breaks the rule: change its headings to in-order weekdays, keeping what the test proves.

`npm run check` must pass (ruff, the type checker, pytest and the build).

### Docs at the Finish stage

Not written by Execute. The summary stage drafts them and Finish commits them:

- `docs/extract-checklist.md`:
  - Intro: #58 is done, not pending.
  - "Dates": replace the second paragraph with the rule (trusted run, weekday, later than the one before, at most 21 days, non-date headings ignored by the run), the constant's name and that it is an unconfirmed guess, and what a suspect column keeps.
  - Document example: optionally a suspect dated column and the warning, as in scope §3.8.
  - Warnings table: add `suspect_date_columns` (detail: the count) as the last row; the order sentence still holds.
  - Known limits: a real break of more than 21 days marks every earlier column suspect; a sheet that runs past 31 December does the same; if the last dated column is on a weekend, every date is suspect.
- `docs/TESTING_AND_EVALUATION.md` section 7: replace the "Until #58" row with rows for the wrong leading week, duplicate headings with separate marks, the 21 and 22 day steps, and a weekend heading. Reword the "one function #58 will change" row. Mention #58 and its PR in the section's first line.
- `docs/TODO.md`: remove "Merge #58 before relying on checklist dates" and "#58: what to update with the suspect-date rule". Drop "#58 and" from the "Owner to review the checklist format assumptions" entry. Add: the owner's answers to scope open questions 1 and 5 decide whether `MAX_STEP_DAYS` and the null dates stay; #59's summary must show the `suspect_date_columns` count; ML-04 (#10) must handle marks in columns with no date.

### Key decisions and rejected alternatives

- **Keep `_assign_dates(headings, year)` as the single decision point**, with the same signature. Tests and a manual-testing row already call it. Rejected: returning the count from it, which changes the signature for one number that `import_checklist` can derive.
- **Count in `import_checklist` by re-parsing the suspect headings.** It is a few cheap regex matches. Rejected: a new field on `ChecklistColumn` to say why a column is suspect, which changes the staging format.
- **Non-date headings are skipped by the run**, not treated as a break. Rejected: a break. A trailing free-text column would then remove every date in the sheet, and the documented #57 example (`4/8`, `5/8`, `Notes`, no warning) would stop holding.
- **Correcting or dropping suspect columns**: rejected by the scope (§3.8).
- **A setting for the limit**: out of scope.

## Acceptance criteria

- [ ] O27: with five leading headings months earlier than the sixth onwards, columns 1 to 5 keep their marks and raw heading, have `date: null`, `suspect: true`; the later columns keep their dates.
- [ ] O27: with five leading headings that duplicate the next five, the same holds, and marks from two columns with the same heading stay separate.
- [ ] One `suspect_date_columns` warning with the file name and the count as `detail`; it is the last warning.
- [ ] A sheet whose headings are all in order on weekdays has no suspect column and no warning (O26 still holds).
- [ ] A leading heading on a weekend in the semester's year is suspect.
- [ ] A gap of more than 21 days marks every earlier dated column suspect; exactly 21 days does not.
- [ ] A heading that isn't `D/M` stays `date: null, suspect: true`, gives no warning and isn't counted.
- [ ] `MAX_STEP_DAYS` is a named constant with the "assumption awaiting the owner's answer" comment.
- [ ] Row classification, marks, file choice and the document's shape are unchanged; the diff touches only the three files listed.
- [ ] The synthetic builder provides both wrong-heading variants; all fixture values are invented.
- [ ] Tests written and passing; `npm run check` passes; CI green (including `ruff format --check .`).
- [ ] Permanent documentation updated at the Finish stage as listed above.

## Design notes

### Example

Semester `31S2`, headings and result:

| col | heading | weekday in 2031 | date | suspect |
|---|---|---|---|---|
| 1 | `3/3` | Mon | null | true |
| 2 | `4/3` | Tue | null | true |
| 3 | `5/3` | Wed | null | true |
| 4 | `6/3` | Thu | null | true |
| 5 | `8/3` | Sat | null | true |
| 6 | `4/8` | Mon | `2031-08-04` | false |
| 7 | `5/8` | Tue | `2031-08-05` | false |

Walking back from the end: `5/8`, then `4/8` (one day earlier, fine), then `8/3` (a Saturday, and far more than 21 days earlier), so the run starts at column 6. Warning: `{"code": "suspect_date_columns", "file": "Example checklist - 31S2 - Example.csv", "detail": "5"}`.

### Edge cases

| Case | Result |
|---|---|
| No dated column | No trusted run, nothing to flag, no warning |
| One dated column on a weekday | Trusted |
| Last dated column on a weekend | Every dated column suspect, with the warning |
| A weekend heading in the middle | It and every dated column before it are suspect |
| Equal neighbouring dates | The earlier column and all before it are suspect |
| Non-date heading between dated ones | Skipped by the run; suspect on its own, not counted |
| Blank heading with a mark | As a non-date heading |
| Sheet running past 31 December | The January dates look earlier, so every column before them is suspect (visible in the count) |
| 29 February in a common year | Not a date, as in #57 |

### For later tasks

- #59 prints warning counts by code, so the suspect count reaches the owner there.
- ML-04 (#10) gets marks whose column has no date and must decide what to do with them. The heading is kept so the owner's answer to open question 1 can be applied later.

## Assumptions

- ASSUMED: headings that aren't dates are skipped when finding the trusted run; they neither break it nor join it (because the issue says they stay as in T5, and otherwise one trailing free-text column would remove every date). **[data]**
- ASSUMED: the warning counts only dated columns before the trusted run, not non-date headings, and is absent when the count is zero (because T5 gives no warning for a non-date heading and the issue says that stays). **[visible]**
- ASSUMED: if the last dated column falls on a weekend there is no trusted run, so every dated column is suspect (because the run must reach the last column and hold only weekdays; flagging is the safe side). **[data]**
- ASSUMED: every heading is in the semester code's year; a sheet that runs past 31 December gets its earlier columns flagged (because the issue says the year comes from the semester code, and a semester doesn't cross the new year). **[data]**
- ASSUMED: the `suspect_date_columns` warning is the last warning in the document (because the scope sets no order and appending leaves the existing order untouched). **[data]**
- ASSUMED: the warning's `file` is the chosen file's name and `detail` is the count as a decimal string (because that is the §3.8 example).
- ASSUMED: the constants are named `MAX_STEP_DAYS` and `WARN_SUSPECT_DATE_COLUMNS` (because they match the module's naming).
- ASSUMED: the builder gets a new `suspect_rows` function and `write_checklists` stays as it is (because existing tests rely on its clean sheet, and the full synthetic set belongs to T7).
- ASSUMED: `test_leap_day_depends_on_the_year` moves to code `28S1` (because 29 February 2032 is a Sunday and would now be suspect).
- ASSUMED: doc updates, including `docs/TODO.md`, are Finish-stage work (because the pipeline commits permanent docs there).

## Open Questions

None blocking. The scope's open questions 1 (are the five columns the week before the sixth?) and 5 (is any break longer than three weeks?) stay with the owner; this task is built so that either answer needs only a small follow-up.
