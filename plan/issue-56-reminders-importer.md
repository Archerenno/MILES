# Apple Reminders importer (#56, epic #4 task T4)

Scope: `plan/epics/issue-4-one-off-data-extraction/scope.md` (§2.6, §3.4, §3.7, §3.9). Base contract: `docs/extract-package.md`, `src/miles/extract/text.py`, `src/miles/extract/staging.py` (merged in #54).

Every example value in this plan is invented.

## Problem statement

The owner's open reminders sit in a folder of text files, one reminder per file, exported by a Shortcut. Nothing in MILES can read them. Migration (ML-04, #10) needs them as one normalised staging document that keeps list order, subtask links and tags, and that marks the items whose repeat setting the export lost.

This task adds the Reminders importer: a pure function from an input folder to the `apple_reminders` staging document. The command that calls it and writes the file is #59.

## Requirements

### Functional

1. `miles.extract.reminders.import_reminders(folder: Path) -> RemindersDocument` reads every `.txt` file directly in `folder`, in the order `text.list_export_files(folder, ".txt")` gives (numeric file order, O19).
2. A missing folder, or one with no `.txt` file, raises `staging.SourceFailed`. This comes from `list_export_files` and isn't caught or reworded.
3. Each file is read with `text.read_export` and split with `text.split_lines`. If the decoded text ends with a newline, that one newline is dropped before parsing. A file with no final newline (the real layout) gives a full record (O16).
4. A file is parsed by fixed label order (§3.7), never by searching for labels:
   1. Line 1 is exactly `=== REMINDER`.
   2. Lines 2 to 5 start with `List:`, `Title:`, `Due:`, `Created:`, in that order.
   3. Line 6 starts with `Tags:`.
   4. Tag lines continue until the first later line that starts with `Parent:`.
   5. The line right after the `Parent:` line starts with `Notes:`. Everything from there to the end of the file is notes, whatever it looks like (O17).
   6. A file that doesn't fit (including an empty file) produces no record and one `SkippedFile(file=<name>, reason="bad_layout")`. The other files are still imported.
5. Values:
   - The label and colon are removed, then exactly one following space if there is one. Nothing else is trimmed from `list`, `title`, `parent_title` or `notes`.
   - `list`, `title`, `parent_title`: a value that is empty or only whitespace is null.
   - `tags`: the value of the `Tags:` line and each following tag line are one tag each. Each is stripped of surrounding whitespace, and blank ones are dropped. No tags gives `[]`.
   - `notes`: the value of the `Notes:` line joined with the remaining lines by LF. Blank gives `""`, never null.
   - `due_date`, `due_time`: blank gives null for both, with no warning. A value `parse_export_date` can't read gives null for both, with a `date_unparsed` warning whose detail is `Due`. A parsed value at 12:00 AM gives `due_date` (`YYYY-MM-DD`) and null `due_time`. Any other time also fills `due_time` as `HH:MM` (O18).
   - `created`: `YYYY-MM-DDTHH:MM`. Blank is null with no warning. Unparseable is null with a `date_unparsed` warning whose detail is `Created`.
6. Each record has, in this key order: `id`, `position`, `list`, `list_position`, `title`, `due_date`, `due_time`, `created`, `tags`, `parent_title`, `parent_id`, `notes`, `completed`, `repeat`, `repeat_unknown`, `encoding_repaired`.
   - `id` is the file name (`path.name`).
   - `position` is the 1-based place among the records, in file order. `list_position` is the 1-based place among the records with the same `list` value, in the same order (O19).
   - `completed` is always false. `repeat` is always null.
   - `repeat_unknown` is true only when `list`, with surrounding whitespace and case ignored, equals the constant `RECURRING_LIST_NAME = "recurring"`. The due date plays no part (O21).
   - `encoding_repaired` is true when `read_export` reported repaired bytes. The file also gets an `encoding_repaired` warning whose detail is the byte count as text.
7. Parent links are resolved after all files are read (O20). For a record with a non-null `parent_title`, the candidates are the other records with the same `list` value whose `title` equals `parent_title` exactly:
   - one candidate: `parent_id` is its id, wherever it sits in the order;
   - several: the nearest earlier one is taken (the nearest later one if none is earlier), with a `parent_ambiguous` warning whose detail is the candidate count as text;
   - none: `parent_id` is null, with a `parent_not_found` warning with an empty detail.
   - `parent_title` is always kept as written. A record with a null `parent_title` has a null `parent_id` and no warning.
8. Warnings are ordered: first the per-file ones in file order (`encoding_repaired`, then `date_unparsed` for `Due`, then for `Created`), then the parent warnings in record order. `skipped` is in file order.
9. `tests/synthetic_exports/reminders.py` builds Reminders exports as bytes in the §2.6 layout, for these tests and for #59 to reuse.

### Non-functional

1. **Privacy.** Fixtures and docs hold invented values only. The importer prints and logs nothing. `SkippedFile.file` and `StagingWarning.file` are file names, never paths. Warning details hold a field label, a count or nothing: no title, list name or tag.
2. **Deterministic.** No AI, no network, no clock, no locale use. The same files always give an equal document.
3. **Imported text is data.** Titles and notes are stored as written and never interpreted.
4. **Pure.** The importer takes the folder path, returns the document, writes nothing and doesn't call `load_settings()` or `find_repo_root()` (`tests/test_extract_guard.py` already enforces the last part for any new module).
5. **Windows and Linux.** Files are read as bytes through `text.read_export`. No `str.splitlines()`.
6. **No new dependency.** `pyproject.toml` and `uv.lock` are unchanged.
7. **Manual steps (CLAUDE.md rule 7).** This task has no manual step and no UI. The owner-facing command is #59.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/extract/reminders.py` | New. Constants, `ReminderRecord`, `RemindersDocument`, `import_reminders` and private helpers |
| `tests/synthetic_exports/reminders.py` | New. The Reminders builder |
| `tests/test_extract_reminders.py` | New. Tests for the importer and the builder |
| `docs/extract-reminders.md` | New. Permanent doc: parsing rules, record fields, warning and skip codes, known limits |

Not edited: `staging.py`, `text.py`, `tests/synthetic_exports/__init__.py`, `tests/test_extract_guard.py`, `docs/extract-package.md`, README, `pyproject.toml`. #55 and #57 run in parallel, so this task adds files only.

### Public names in `reminders.py`

```python
RECURRING_LIST_NAME = "recurring"
SKIP_BAD_LAYOUT = "bad_layout"
WARN_PARENT_AMBIGUOUS = "parent_ambiguous"
WARN_PARENT_NOT_FOUND = "parent_not_found"


class RemindersDocument(StagingDocument):
    source: Literal["apple_reminders"] = "apple_reminders"
    records: list[ReminderRecord] = Field(default_factory=list)


def import_reminders(folder: Path) -> RemindersDocument: ...
```

`ReminderRecord` subclasses `StagingModel` with the sixteen fields of requirement 6, declared in that order, because `to_json_bytes` writes keys in declaration order. Types: `id: str`, `position: int`, `list: str | None`, `list_position: int`, `title: str | None`, `due_date`, `due_time`, `created`, `parent_title`, `parent_id` as `str | None`, `tags` a list of `str`, `notes: str`, `completed: bool`, `repeat: None`, `repeat_unknown: bool`, `encoding_repaired: bool`.

The field must be named `list`, because the staging key is `list` and `to_json_bytes` doesn't write aliases. Inside the class body that name can shadow the built-in in later annotations (`tags: list[str]`). Declare a module-level alias before the class (for example `_Tags = list[str]`) and annotate `tags` with it. A test checks that `tags` holds a list and that the key order is right.

### Approach

Two passes inside `import_reminders`:

1. **Per file.** Read, decode, drop one final newline, split, and run a small private parser that returns the raw field values or `None` for a bad layout. `None` adds a `SkippedFile`. Otherwise build the record with `position` and `list_position` from running counters (one overall, one per `list` value in a dict), and add the per-file warnings. Parent fields are filled with `parent_id=None` for now.
2. **Parents.** Index the records by `(list, title)` to lists of positions. For each record with a `parent_title`, pick the candidate as in requirement 7 and set `parent_id` (build the final record with `model_copy(update=...)` or collect plain values first and construct the models once at the end; either is fine).

The parser walks by index, not by search: check line 1 by equality, lines 2 to 6 by `startswith` on the expected label, then scan forward from line 7 for the first line starting with `Parent:`, then require the next line to start with `Notes:`. Fewer lines than needed at any point is a bad layout.

`due_time` is formatted in this module as `f"{value.hour:02d}:{value.minute:02d}"`. `staging` has no time-only helper and isn't edited.

`OSError` from reading a file propagates, as `read_export` documents.

### The builder (`tests/synthetic_exports/reminders.py`)

- `reminder_export(*, list_name="Example list", title="Example task", due="", created=<an invented export date with U+202F>, tags=(), parent="", notes="") -> bytes`: the seven labels in the fixed order, one space after each colon even when the value is blank, tags one per line, LF newlines, UTF-8, **no final newline**. Values are raw text, so a test can pass anything, including a notes text holding `Parent: x` or a date built with `export_date`.
- `reminder_file_name(number: int) -> str`: `RemindersExport.txt` for 1, `RemindersExport-<n>.txt` from 2.
- `write_reminders(folder: Path, exports: Sequence[bytes]) -> list[Path]`: writes the exports with those names in order, through the shared `write_export`.

Odd cases (CRLF, a final newline, invalid bytes, a broken layout) are made in the tests by editing the bytes or passing bytes straight to `write_export`. The builder stays the plain real layout. Making the package runnable as a script is #59's job.

### Decisions and rejected alternatives

- **Strict layout, skip on mismatch.** Rejected: accepting labels in any order or `=== REMINDER` with stray whitespace. A wrong guess would look like real data, while a skipped file is listed and makes #59 exit 1.
- **Blank `List:` or `Title:` gives null, not a skip.** Rejected: skipping as `bad_layout`. §3.7 says a blank value is null, the labels are all in place, and the rest of the record (notes, dates) is worth keeping.
- **Parent warnings carry no title.** The record already holds `parent_title`, and details stay free of export text so #59 can never print any by accident.
- **A new doc file, not a new section in `docs/extract-package.md`.** Rejected only to avoid three parallel PRs appending to the same file.
- **No cycle or depth check on parent links.** Not stated in the scope. Real nesting is one level, and ML-04 owns the interpretation.

## Acceptance criteria

- [ ] O16: a builder file with no final newline gives a record with every field filled. Blank `Due:`, `Tags:`, `Parent:` and `Notes:` give null `due_date` and `due_time`, `[]`, null `parent_title` and `parent_id`, and `""`. The same file with a final newline, with CRLF or with a BOM gives an equal record.
- [ ] O17: three tag lines become a three-item list. Multi-line notes are one text joined by LF, including a notes line `Parent: Example` and one `Notes: again`, and a line holding U+2028 stays one line.
- [ ] O18: a due value at 12:00 AM (with U+202F before AM) gives `due_date` only. A due value at another time gives `due_date` and `due_time` such as `14:30`. An unparseable `Due:` or `Created:` gives null with a `date_unparsed` warning naming the field.
- [ ] O19: with `RemindersExport.txt`, `-2`, `-10` and `-11`, records come in that order with `position` 1 to 4. With lists interleaved (A, B, A, B, A), `list_position` is 1, 1, 2, 2, 3.
- [ ] O20: a child's `parent_id` is the id of the reminder with that title in the same list, also when the parent isn't next to it and when another list has a reminder with the same title. Two matching candidates give the nearest earlier one and a `parent_ambiguous` warning. No match gives a null `parent_id`, the kept `parent_title` and a `parent_not_found` warning. A reminder whose parent title is its own title isn't its own parent.
- [ ] O21: `repeat` is null and `completed` false on every record. `repeat_unknown` is true for lists named `recurring`, `Recurring` and ` RECURRING `, with and without a due date, and false for every other list, including one where every item has a due date and one named `recurring items`.
- [ ] Bad layout: a file with a wrong first line, with two labels swapped, with no `Parent:` line, with `Parent:` not followed by `Notes:`, and an empty file are each listed in `skipped` as `bad_layout`, and the good files beside them are still imported with contiguous positions.
- [ ] A tag line that starts with `Notes:` is a tag, and the first line starting with `Parent:` ends the tags.
- [ ] Invalid UTF-8 in a file still gives a record, with `encoding_repaired` true and an `encoding_repaired` warning holding the byte count.
- [ ] A missing folder and a folder with no `.txt` file raise `SourceFailed` with the reasons from `staging`.
- [ ] `to_json_bytes(import_reminders(folder))` has the record keys in the order of requirement 6, with `skipped` and `warnings` last, and two runs over the same folder give equal bytes.
- [ ] The importer writes nothing: the input folder's file list is the same after a run.
- [ ] Builder tests: output has no final newline, has U+202F in its default date and one space after every colon.
- [ ] Tests written and passing, `npm run check` passes locally, and CI is green.
- [ ] `tests/test_extract_guard.py` passes unchanged with the new module.
- [ ] Permanent documentation: `docs/extract-reminders.md` describes the rules above and the limits below.
- [ ] `staging.py`, `text.py`, `tests/synthetic_exports/__init__.py`, `pyproject.toml` and `uv.lock` are unchanged.

## Design notes

### Input and output example

Input `RemindersExport-2.txt` (`<U+202F>` stands for the real character; no newline after the last line):

```
=== REMINDER
List: Example list
Title: Example task
Due: 20 Jan 2032 at 12:00<U+202F>AM
Created: 5 Dec 2031 at 8:41<U+202F>PM
Tags: exampletag
secondtag
Parent: Example category
Notes: First line of notes
second line of notes
```

Record, given `RemindersExport.txt` is titled `Example category` in the same list:

```json
{
  "id": "RemindersExport-2.txt",
  "position": 2,
  "list": "Example list",
  "list_position": 2,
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

### Codes

| Kind | Code | `detail` |
|---|---|---|
| skip reason | `bad_layout` | (none) |
| warning | `encoding_repaired` (shared) | repaired byte count, e.g. `"2"` |
| warning | `date_unparsed` (shared) | `Due` or `Created` |
| warning | `parent_ambiguous` | candidate count, e.g. `"2"` |
| warning | `parent_not_found` | `""` |

### Edge cases

| Case | Result |
|---|---|
| `Due:` with no space after the colon | Blank value, same as `Due: ` |
| `Title:   Example` (extra spaces) | Title keeps the two extra leading spaces |
| File ends `Notes: ` then a newline | `notes` is `""` |
| File ends with two newlines | One is dropped, and `notes` ends with one LF |
| Notes first line blank, later lines filled | `notes` starts with LF: kept as written |
| Blank `List:` on several files | `list` null. They count as one group for `list_position` and parent lookup. `repeat_unknown` false |
| Only match for a parent title comes later in the order | Taken, no warning |
| Parent's title differs by case or a trailing space | `parent_not_found` |
| Parent is itself a child, or two records name each other | Links stored as found. No check |
| A skipped file between two good ones | Positions stay contiguous: the skipped file takes none |
| `.TXT` suffix, or a subfolder | Read (suffix case is ignored by `list_export_files`); subfolders are ignored |

### Known limits (for the doc)

- A real due time of exactly 12:00 AM can't be told from "no time".
- Ids and positions are stable for re-runs over the same files, not between two exports (hazard 18).
- Tested with invented data only. The first proof against the real export is the owner's run of the #59 command.

## Assumptions

Marked **[data]** when the choice changes what is stored in staging. None changes what the owner sees or runs, because this task has no command or UI.

- ASSUMED: the entry function is `import_reminders(folder: Path) -> RemindersDocument`, with models `ReminderRecord` and `RemindersDocument` and a `records` field (because the docs show `NotesDocument` with `records`, and #59 needs one obvious name to call).
- ASSUMED: a blank `List:` or `Title:` gives null and the record is kept, not skipped (because §3.7 says a blank value is null, and the real export never has one). **[data]**
- ASSUMED: `list`, `title`, `parent_title` and `notes` lose only the one space after the colon and are otherwise kept as written, and a whitespace-only value counts as blank (because imported text is data, and §3.7 removes "the one space"). **[data]**
- ASSUMED: each tag is stripped of surrounding whitespace and blank tag lines are dropped (because real tags hold no spaces, and a stray space would make two spellings of one tag). **[data]**
- ASSUMED: one final newline at the end of a file is dropped before parsing (because the real files have none, the Notes importer has the same rule, and a file re-saved by an editor should read the same). **[data]**
- ASSUMED: labels and the `=== REMINDER` line are matched exactly, with case and no surrounding whitespace allowed, and a label is accepted with or without the space after its colon (because every real file is identical, and a mismatch is reported as a skip, not guessed at). **[data]**
- ASSUMED: `position` counts records, so a skipped file takes no position (because `list_position` is defined over records, and the two then agree). **[data]**
- ASSUMED: `list_position` and parent lookup group by the exact `list` value, and a parent title matches by exact equality (because §3.7 says "equals", and only `repeat_unknown` is stated to ignore case and spaces). **[data]**
- ASSUMED: a record is never its own parent. A single matching candidate later in the order is taken without a warning. With several candidates and none earlier, the nearest later one is taken with `parent_ambiguous` (because §3.7 defines only the nearest earlier case, and §2.6 says not to rely on position). **[data]**
- ASSUMED: `parent_ambiguous` carries the candidate count and `parent_not_found` an empty detail, and neither holds a title (because the record has `parent_title`, and details stay free of export text).
- ASSUMED: parent warnings come after all per-file warnings (because parents are resolved in a second pass, and any fixed order keeps re-runs byte-identical). **[data]**
- ASSUMED: an unparseable `Due:` gives null `due_date` and `due_time` with one `date_unparsed` warning whose detail is `Due` (because `docs/extract-package.md` sets that rule for dates). **[data]**
- ASSUMED: parent links aren't checked for cycles or depth (because the scope doesn't ask for it and ML-04 interprets the links).
- ASSUMED: the permanent doc is a new file, `docs/extract-reminders.md`, with no edit to `docs/extract-package.md` or the README (because #55 and #57 edit docs in parallel and T8 owns the owner's guide).
- ASSUMED: the builder writes the plain real layout only, and isn't made runnable as a script here (because tasks.md gives the script to #59).

## Open Questions

None blocking. For the owner, already listed in the scope: did any reminder have a due time that matters? The export shows midnight for all of them.
