# Apple Notes importer: header, verbatim body and parsed lines view

Issue #55, task T3 of epic #4 (ML-03, one-off data extraction). Base: `origin/main` with #54 merged (PR #63). Branch: `feat/issue-55-notes-importer`.

Scope: `plan/epics/issue-4-one-off-data-extraction/scope.md` §2.5, §3.4, §3.6, §3.9 and §6 hazards 1, 3, 5, 6, 31, 32. Contract of the base package: `docs/extract-package.md`, `src/miles/extract/text.py`, `src/miles/extract/staging.py`.

## Problem statement

The owner's Apple Notes were exported once as one text file per note. ML-04 (#10) needs them as structured staging data it can draft systems from, with nothing lost on the way. The shared base (#54) can decode, split, date-parse and order export files and can write a staging document, but nothing reads a note yet.

This task adds the Notes importer: a pure function from an input folder to the `apple_notes` staging document. It keeps each note's body verbatim and adds a parsed view of its lines, so later consumers can see bullets and checklist items without re-parsing. The command that calls it and writes the file is #59.

## Requirements

### Functional

1. `miles.extract.notes.import_notes(folder: Path) -> NotesDocument` reads every `*.txt` file directly in `folder`, in the order given by `text.list_export_files(folder, ".txt")`, and returns the document. A missing folder or one with no `.txt` file raises `staging.SourceFailed` (raised by `list_export_files`; the importer doesn't catch it).
2. Each file is read with `text.read_export` and split with `text.split_lines`.
3. **Title.** If line 1 starts with `# `, the title is the rest of that line, exactly as written (a title ending in `…` stays as it is). Otherwise the file gives no record and is listed as `SkippedFile(file=<name>, reason="missing_header")`. This includes an empty file.
4. **Header.** The lines after the title are header lines for as long as each one has the form `<Word>:` or `<Word>: <value>` and its label hasn't already appeared in this header. `<Word>` is one or more ASCII letters. The value has surrounding whitespace removed.
   - `Folder` fills `folder`.
   - `Created` and `Modified` fill `created` and `modified` through `text.parse_export_date` and `staging.format_datetime`. A blank value is null with no warning. A non-blank value that doesn't parse is null with a `date_unparsed` warning whose `detail` is the label.
   - Any other label goes into `extra_headers` (label to value), in the order the lines appear.
   - A header that is absent leaves its field null (`folder`, `created`, `modified`) or `extra_headers` empty.
5. **Blank line.** If the first line after the header is empty, it is dropped. Only one line is dropped, and only if it is exactly empty.
6. **Body.** The remaining lines joined with LF, with one final LF removed if there is one. Nothing else is trimmed or changed. A note with nothing after the header has `body` `""`.
7. **Lines view.** `lines` has one entry per body line (`text.split_lines(body)`), or is empty when `body` is `""`. Each entry's kind follows the table in Design notes: `text`, `bullet`, `check`, `numbered`, `blank`. No nesting level is recorded.
8. **Record.** Fields in this order: `id` (the file name), `title`, `folder`, `created`, `modified`, `extra_headers`, `body`, `lines`, `encoding_repaired`.
9. **Encoding.** If `read_export` reports repaired bytes, the record has `encoding_repaired: true` and the document gets an `encoding_repaired` warning whose `detail` is the byte count as text. A skipped file with repaired bytes still gets the warning.
10. **Order.** `records`, `skipped` and `warnings` are in file order. Within one file, the `encoding_repaired` warning comes first, then date warnings in header order.
11. **Synthetic builder.** `tests/synthetic_exports/notes.py` builds note files as bytes and can write a full sample set into a folder.

### Non-functional

1. **Privacy.** Every value in tests, the builder, the docs and this plan is invented. Nothing reads `private/`. The importer prints and logs nothing.
2. **Pure and deterministic.** The importer takes an explicit path, writes nothing, and doesn't call `load_settings()` or `find_repo_root()` or import `miles.config` or `miles.db` (`tests/test_extract_guard.py` checks this for every module in the package). The same files always give the same document and the same `to_json_bytes` output.
3. **Imported text is data.** Titles and bodies are stored verbatim and never interpreted.
4. **No reimplementation.** Decoding, line splitting, date parsing, date formatting and file ordering come from `text` and `staging`. `str.splitlines()` isn't used.
5. **No new dependency.** `pyproject.toml` and `uv.lock` are unchanged.
6. **Parallel work.** `staging.py`, `text.py`, `tests/synthetic_exports/__init__.py`, the README, `docs/extract-package.md`, `docs/TESTING_AND_EVALUATION.md` and `docs/TODO.md` aren't edited (#56 and #57 are being built at the same time).
7. **Manual steps (CLAUDE.md rule 7).** This task adds no step for the owner and no UI. The command the owner runs is #59.
8. **Speed.** About 700 small files and one of about 120 KB import in well under a few seconds. One compiled pattern per line is enough, and no tuning is planned.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/extract/notes.py` | New. Models, line parsing, note parsing, `import_notes` |
| `tests/synthetic_exports/notes.py` | New. Builder for note files |
| `tests/test_extract_notes.py` | New. Tests for O10 to O15 and the edge cases below |
| `docs/extract-notes.md` | New. Permanent doc: parsing rules, record shape, known limits |

No existing file changes.

### `src/miles/extract/notes.py`

Public names:

```python
SKIP_MISSING_HEADER = "missing_header"


class TextLine(StagingModel):
    kind: Literal["text"] = "text"
    text: str


class BulletLine(StagingModel):
    kind: Literal["bullet"] = "bullet"
    marker: Literal["⁃", "•", "–", "-"]
    text: str


class CheckLine(StagingModel):
    kind: Literal["check"] = "check"
    marker: Literal["✓", "◦"]
    text: str
    checked: bool


class NumberedLine(StagingModel):
    kind: Literal["numbered"] = "numbered"
    marker: str
    text: str


class BlankLine(StagingModel):
    kind: Literal["blank"] = "blank"
    text: Literal[""] = ""


NoteLine = Annotated[
    TextLine | BulletLine | CheckLine | NumberedLine | BlankLine,
    Field(discriminator="kind"),
]


class NoteRecord(StagingModel):
    id: str
    title: str
    folder: str | None
    created: str | None
    modified: str | None
    extra_headers: dict[str, str]
    body: str
    lines: list[NoteLine]
    encoding_repaired: bool


class NotesDocument(StagingDocument):
    source: Literal["apple_notes"] = "apple_notes"
    records: list[NoteRecord] = Field(default_factory=list)


def parse_line(line: str) -> NoteLine: ...


def import_notes(folder: Path) -> NotesDocument: ...
```

Private helpers (names indicative): `_parse_note(name, decoded)` returning a record or `None` plus that file's warnings, and two compiled patterns:

- header line: `([A-Za-z]+):(?: (.*))?`, used with `fullmatch`;
- list line: `(?:\t| *)(⁃|•|–|-|✓|◦|[0-9]+\.)[\t ](.*)`, used with `fullmatch`. `.` matches U+2028, so a bullet line with a soft break is still one entry.

`parse_line` order: a line that is only whitespace (`line.strip() == ""`) is `blank`. Otherwise a list-line match gives `bullet`, `check` or `numbered` by its marker. Otherwise `text`. `text` in every entry is the line, or the part after the marker, passed through `str.strip()`.

`import_notes` loop, per file from `list_export_files`:

1. `decoded = text.read_export(path)`. Add the `encoding_repaired` warning if needed.
2. `lines = text.split_lines(decoded.text)`. If `lines[0]` doesn't start with `# `, add the `SkippedFile` and go on.
3. Read header lines from index 1. Stop at the first line that doesn't match, or whose label was already seen.
4. Drop the next line if it is `""`.
5. `body = "\n".join(rest)`, then remove one trailing `"\n"`.
6. Build `lines` and the record.

### `tests/synthetic_exports/notes.py`

- `note_bytes(title, *, folder="Notes", created=None, modified=None, extra_headers=None, body="", blank_line=True, final_newline=True, space=NNBSP, newline="\n") -> bytes`. `created` and `modified` take a `datetime` (formatted with the shared `export_date`) or a ready-made string. `None` leaves the header line out. The result is UTF-8. Tests that need invalid bytes or a BOM add them to the returned bytes themselves.
- `write_sample_notes(folder: Path) -> list[Path]`: writes a small, valid set through the shared `write_export`: `NotesExport.txt`, `NotesExport-2.txt` up to `NotesExport-10.txt` with one number left out, and one file with another name holding `Folder:` and `Source:` and no dates. The set includes a title-only note, two notes with the same title, each marker in each layout, a body line with U+2028, U+00A0 and trailing spaces, and one file with an invalid byte. No file in it is skipped, so #59 can use it for a clean run.
- Invisible characters are written as escapes or through the shared constants.

### `tests/test_extract_notes.py`

All fixtures are bytes written into `tmp_path`.

- O10: full header gives `title`, `folder`, `created`, `modified`. The date with U+202F and with an ordinary space both give `2031-06-03T19:02`.
- O11: `Folder:` plus `Source:` and no dates gives null dates and `extra_headers == {"Source": ...}`. A title-only file (with and without a final newline, with and without a `Folder:` line) has `body == ""` and `lines == []`. Two files with the same title give two records with different ids.
- O12: trailing spaces, U+2028, U+00A0 and blank spacer lines (including one at the start and one at the end of the body) are in `body` unchanged. The line with U+2028 is one `lines` entry. A body ending in two newlines keeps one.
- O13: parametrised over the seven markers and the layouts (leading tab or none, then one tab, two tabs or one space after the marker): right kind, `marker` and `text`. `✓` is `checked: true` and `◦` is `false`.
- Lines view edge cases: leading spaces before a marker; two leading tabs is `text`; a marker with nothing after it is `text`; `-5 degrees` and `3.5 hours` are `text`; `12.` is `numbered` with marker `12.`; a whitespace-only line (spaces, tab, U+00A0) is `blank`; a marker followed by a tab and nothing is a list line with `text == ""`.
- O14: a file with an invalid byte inside the body gives a record with `encoding_repaired: true`, a warning with the count, and correct bullets and `created`. A file with a BOM and CRLF gives the same record as the plain one, apart from `id`.
- O15: `NotesExport.txt`, `-2`, `-10` and a few between come out in number order.
- Skips: a file whose first line isn't `# ...`, an empty file and a file starting `#Title` are each skipped as `missing_header`, and the other files are still imported.
- Dates: `Created: tomorrow` gives null and `date_unparsed` with `detail == "Created"`. `Created:` with no value gives null and no warning.
- Header: a repeated label ends the header and the repeated line is the first body line. A `Word: value` line straight after the title with no blank line is read as a header (hazard 31, pinned so a change is noticed). A blank line is dropped once only. A whitespace-only line after the header is kept.
- Source failure: a missing folder and a folder with only a `.csv` raise `SourceFailed` with the two fixed reasons.
- Shape: `to_json_bytes` of a one-note document equals the exact expected bytes (key order, no `marker` key on a `text` line, `skipped` and `warnings` last). Two runs give equal bytes. The input folder's file list and bytes are unchanged after a run.
- Builder: `write_sample_notes` imports with no skipped file and exactly one `encoding_repaired` warning. Its file names include no folder named `private`.

### Key decisions

- **One model per line kind, joined by a discriminated union.** The §3.6 example shows a `text` line with no `marker` key. The shared writer never drops nulls, so one model with optional fields would write `"marker": null` and `"checked": null` on most lines of every note. Separate models give the example's shape with no change to `staging.py`.
- **Tests go through `import_notes` and `parse_line`.** `parse_line` is public so the marker and layout matrix is tested directly, without building a file per case.
- **A repeated header label ends the header.** `extra_headers` is a dict and `created` holds one value, so a second `Created:` line would have to overwrite or be dropped. Leaving it in the body loses nothing.

### Alternatives rejected

- **One `NoteLine` model with nullable `marker` and `checked`.** Rejected for the reason above: nulls on every line and a shape that differs from §3.6.
- **Keeping the raw text of an unparsed date in the record.** Not in the §3.6 record. The base contract says the warning's `detail` is the field label only.
- **Stripping `title` or `body`.** The issue says the body is never trimmed and a cut-off title is kept as written.
- **Dropping every blank line after the header, or a whitespace-only one.** §3.6 says one blank line. Spacer lines are content (O12).
- **Adding record models to `staging.py`.** The issue and `docs/extract-package.md` put them in the importer's own module.
- **Editing `docs/extract-package.md` or the README to describe the importer.** #56 and #57 would edit the same lines. A new doc file can't conflict.

## Acceptance criteria

- [ ] O10: header fields are read, and both date spellings give `2031-06-03T19:02`.
- [ ] O11: a `Source:` header with no dates gives null dates and the extra header. A title-only note has an empty body. Two notes with the same title both appear with different ids.
- [ ] O12: trailing spaces, U+2028, U+00A0 and blank spacer lines survive in `body`, and a line with U+2028 is one `lines` entry.
- [ ] O13: each marker (`⁃`, `•`, `◦`, `✓`, `–`, `-`, `1.`) is recognised in each layout variant from §2.5. `✓` is checked and `◦` unchecked.
- [ ] O14: a file with invalid UTF-8 is imported, flagged on the record and in `warnings`, and its bullets and date are read correctly. BOM and CRLF make no difference.
- [ ] O15: records are in numeric file order.
- [ ] A file without a `# ` first line is listed under `skipped` as `missing_header`, and the rest are imported.
- [ ] A missing folder, or one with no `.txt` file, raises `SourceFailed`.
- [ ] The JSON for a note matches the §3.6 example's keys and order, and two runs give the same bytes.
- [ ] `import_notes` writes nothing and prints nothing. `tests/test_extract_guard.py` passes with `notes.py` present.
- [ ] `staging.py`, `text.py`, `tests/synthetic_exports/__init__.py`, `pyproject.toml` and `uv.lock` are unchanged.
- [ ] Tests are written and passing, with synthetic data built into `tmp_path` only (U+202F in dates, U+2028 in a body line, invalid UTF-8).
- [ ] `npm run check` passes and CI is green.
- [ ] Permanent documentation is updated: `docs/extract-notes.md` describes the parsing rules, the record and line shapes and the known limits.

## Design notes

### Line kinds

A line is first checked for being blank. Then, after at most one leading tab or any number of leading spaces:

| `kind` | The line starts with | Fields |
|---|---|---|
| `blank` | nothing: the whole line is whitespace | `kind`, `text` (always `""`) |
| `bullet` | `⁃`, `•`, `–` or `-`, then a tab or a space | `kind`, `marker`, `text` |
| `check` | `✓` or `◦`, then a tab or a space | `kind`, `marker`, `text`, `checked` (true for `✓`) |
| `numbered` | ASCII digits and `.`, then a tab or a space | `kind`, `marker` (e.g. `1.`), `text` |
| `text` | anything else | `kind`, `text` |

### Example

Input (`<TAB>` is a tab and `<U+202F>` a narrow no-break space):

```
# Example note
Folder: Notes
Created: 3 Jun 2031 at 7:02<U+202F>PM
Modified: 14 Nov 2031 at 10:15<U+202F>AM

Intro line
<TAB>⁃<TAB>First point
<TAB>✓<TAB>Done thing
```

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

### Edge cases

| Input | Result |
|---|---|
| Empty file, or first line without `# ` (including `#Title`) | Skipped, `missing_header` |
| `# ` and nothing else on line 1 | Record with `title` `""` |
| `# Title` only, with or without a final newline | Record, `body` `""`, `lines` `[]`, `folder` null |
| Header, then end of file with no blank line | `body` `""` |
| Header, blank line, blank line, text | `body` starts with `"\n"` (one spacer kept) |
| Body ending in two newlines | One is removed, one kept |
| Whitespace-only line straight after the header | Kept as the first body line |
| `Created:` with no value | null, no warning |
| `Created: tomorrow` | null, `date_unparsed`, detail `Created` |
| Second `Created:` line in the header | Ends the header and starts the body |
| `created: ...` (lower case) | Goes into `extra_headers` as `created` |
| `Folder:Notes` (no space) | Not a header line: the header ends there |
| `Word: value` straight after the title, meant as body | Read as a header (hazard 31). No real file does this |
| `- text` or `1. text` meant as prose | Tagged as a list line (hazard 32). `body` is unchanged |
| Two leading tabs before a marker | `text` |
| Marker followed by U+00A0, or by nothing | `text` |
| Bullet line containing U+2028 | One `bullet` entry, the U+2028 stays inside `text` |
| Invalid bytes in a file with no `# ` line | Skipped, and the `encoding_repaired` warning is still added |
| A file that can't be read (`OSError`) | The error propagates. The importer doesn't catch it |

### Known limits (go into `docs/extract-notes.md`)

- The text of a date that didn't parse isn't kept in staging. The warning names the file and field, and the original export still has it.
- `text` in a `lines` entry is stripped, so trailing spaces, U+00A0 and a U+2028 at either end are only in `body`.
- No nesting level, and a cut-off title isn't joined to its body (both out of scope for the epic).
- `id` is the file name, so it is stable for re-runs over the same files but not between two exports.
- Tested with invented data only. The first check against the real notes is the owner's run of #59.

### Assumptions

Those marked **[data]** change what is stored in staging. None changes what the owner sees or runs, because this task has no command or UI.

- ASSUMED: the entry point is `import_notes(folder: Path) -> NotesDocument` (because the issue fixes the module and behaviour but not the name, and #59 needs one name to call).
- ASSUMED: each line kind has its own model, so a `text` line has no `marker` or `checked` key (because the §3.6 example shows that shape, and a shared model would write nulls on every line). **[data]**
- ASSUMED: a `blank` entry has `text` `""` (because every entry then has `kind` and `text`, and §3.6 lists no extra field for it). **[data]**
- ASSUMED: `lines` is `[]` for an empty body (because an empty body has no lines to describe). **[data]**
- ASSUMED: `text` in a `lines` entry is stripped with `str.strip()`, which also removes U+00A0 and U+2028 at the ends, and a line is `blank` when that leaves nothing (because §3.6 says surrounding whitespace is removed and `blank` is "nothing but whitespace", and `body` keeps the exact text). **[data]**
- ASSUMED: a marker counts only when followed by a tab or an ordinary space, after one leading tab or any number of leading spaces, and two leading tabs make the line `text` (because that is the literal §3.6 rule, and §2.5 found never more than one leading tab). **[data]**
- ASSUMED: a numbered marker is ASCII digits and a full stop, of any length (because §2.5 says "digits and `.`"). **[data]**
- ASSUMED: a header label is one or more ASCII letters, matched with its exact case, and `Word:` with no value counts as a header line with an empty value (because the Shortcut writes fixed capitalised labels, and treating a blank `Folder:` as body would push the date lines into the body too). **[data]**
- ASSUMED: header values have surrounding whitespace removed, and `title` doesn't (because header values are metadata, while the issue says a title is kept as written). **[data]**
- ASSUMED: a header that is absent gives null for `folder`, `created` and `modified`, and a present but blank `Folder:` gives `""` (because null means "not in the file"). **[data]**
- ASSUMED: a repeated header label ends the header, and that line becomes body text (because overwriting or dropping the second value would lose data). **[data]**
- ASSUMED: only an exactly empty line is dropped after the header, and a whitespace-only one is kept (because the body is never trimmed). **[data]**
- ASSUMED: `# ` with an empty title is imported with `title` `""`, not skipped (because §3.6 skips only when line 1 doesn't start with `# `). **[data]**
- ASSUMED: the raw text of an unparsed date isn't stored (because the record in §3.6 has no field for it and the base contract sets the warning's detail to the field label). **[data]**
- ASSUMED: a skipped file with repaired bytes still gets an `encoding_repaired` warning (because the repair may be why its header is missing). **[data]**
- ASSUMED: an `OSError` while reading a file propagates (because `read_export` documents that, and handling a failed source is #59's job).
- ASSUMED: the sample set written by the builder has no skipped file (because #59 exits with 1 when a file is skipped and needs a clean set for its normal run).
- ASSUMED: the permanent doc is a new file, `docs/extract-notes.md`, and no shared doc links to it in this PR (because #56 and #57 edit in parallel, and #60's docs task or the merge stage can add the link without a conflict).
- ASSUMED: no manual-testing section is added to `docs/TESTING_AND_EVALUATION.md` (because the importer has no command until #59, and the epic's docs task adds that section).

## Open Questions

None block the work. Two carried over from the epic scope, for the owner when the real import is run:

1. Are `✓` and `◦` in the notes ticked and unticked checklist items? The importer assumes so, and `body` keeps the original either way.
2. Should the text of a date that fails to parse be kept in staging? It isn't now. It only matters if the real run shows `date_unparsed` warnings.
