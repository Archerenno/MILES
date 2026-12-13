# Extract package base (#54, epic #4 task T2)

Issue: #54. Epic scope: `plan/epics/issue-4-one-off-data-extraction/scope.md` (§3.1, §3.4, §3.5, §3.9, §4, §6 hazards 5 to 12, 20, 34). Base branch: `main`. Branch: `feat/issue-54-extract-package-base`.

## Problem statement

The three importers (Notes #55, Reminders #56, checklist #57) and the command (#59) all need the same pieces: tolerant decoding, line splitting that keeps U+2028 inside a line, the export date parser, numeric file ordering, the staging envelope and a safe, idempotent writer. If each importer wrote its own, they would drift, and the easy mistakes (`str.splitlines()`, an ordinary space before AM/PM, a text sort of file names) pass on hand-typed fixtures and fail on the real exports.

This task creates `src/miles/extract/` with those shared pieces and nothing else. It lands first so #55, #56 and #57 can be built in parallel against one fixed contract. **The "Public API" section below is that contract.** The parallel importers code against it exactly as written.

## Requirements

### Functional

1. A new package `miles.extract` with modules `text` and `staging`. `__init__.py` holds a docstring only: no re-exports, no code.
2. **Decoding** (`text.decode_export`): bytes in, text out.
   - A leading UTF-8 BOM (`EF BB BF`) is dropped.
   - Valid UTF-8 is decoded as it is.
   - Each byte of an invalid sequence is decoded on its own as cp1252, or as U+FFFD when cp1252 has no character for it (`0x81`, `0x8D`, `0x8F`, `0x90`, `0x9D`). Valid text around it is unaffected.
   - The number of repaired bytes is reported (0 for valid input).
   - CRLF and lone CR become LF.
3. **Lines** (`text.split_lines`): split on LF only. U+2028, U+2029, U+0085, VT and FF stay inside their line. `str.splitlines()` is never used anywhere in the package.
4. **Export dates** (`text.parse_export_date`): parses `D Mon YYYY at H:MM AM|PM`. Any run of Unicode whitespace (including U+202F and U+00A0) counts as one space. Months come from a fixed English three-letter table. No `strptime`, no `locale`. Anything that doesn't fit gives `None`.
5. **File order** (`text.list_export_files`): the files directly in a folder with a given suffix, ordered by name stem, then by the number in a trailing `-<n>`, with no number counting as 1. A missing folder or no matching file raises `SourceFailed`.
6. **Envelope models** (`staging`): pydantic models for `schema_version`, `source`, `skipped` and `warnings`, which each importer's document model extends.
7. **Date formatting** (`staging.format_datetime`, `staging.format_date`): `YYYY-MM-DDTHH:MM` and `YYYY-MM-DD`.
8. **Source failure** (`staging.SourceFailed`): the exception an importer raises when its source can't be read at all. It carries an ASCII reason and nothing from an export.
9. **Writer** (`staging.write_staging`): UTF-8, no BOM, LF, two-space indent, non-ASCII written as itself, fixed key order, one final newline. Written to a temporary file in the target folder, then `os.replace`. The folder is created if needed. If the new bytes equal the existing file, nothing is written. Returns `"written"` or `"unchanged"`.
10. **Guard test**: no module in `miles.extract` except `__main__` refers to `load_settings` or `find_repo_root`.
11. **Shared test helper location**: `tests/synthetic_exports/`, a package for building synthetic exports as bytes into `tmp_path`. This task adds its `__init__.py` with the shared helpers. Later tasks each add their own module (`notes.py`, `reminders.py`, `checklist.py`) and don't edit `__init__.py`.

### Non-functional

- **Privacy.** Every fixture value is invented. No fixture file is committed: fixtures are bytes built in test code. No folder is named `private` or `state` (both are gitignored at any depth). Nothing in the package prints.
- **Deterministic.** No AI, no network, no clock, no locale, no machine detail. The same document always gives the same bytes.
- **No hidden inputs.** Every function takes explicit paths or values. The package doesn't import `miles.config` or `miles.db`. Importing it reads no file and no environment variable.
- **Windows and Linux alike.** Files are read and written as bytes. No text-mode `open`, so no newline translation and no default encoding.
- **Safe writes.** A failed write never leaves a partial or emptied target, and leaves no temporary file behind.
- **Dependencies.** Standard library and pydantic (already installed through `pydantic-settings`/`sqlmodel`). `pyproject.toml` and `uv.lock` are unchanged.
- **Manual steps (rule 7).** Not applicable: this task has no command, no UI and no step the owner does by hand.
- **Quality gate.** `npm run check` passes on Windows (run locally) and CI (Linux).

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/extract/__init__.py` | New. Docstring only. |
| `src/miles/extract/text.py` | New. Decoding, lines, export dates, file order. |
| `src/miles/extract/staging.py` | New. Envelope models, date formatting, `SourceFailed`, writer. |
| `tests/synthetic_exports/__init__.py` | New. Shared helpers for synthetic exports. |
| `tests/test_extract_text.py` | New. |
| `tests/test_extract_staging.py` | New. |
| `tests/test_extract_guard.py` | New. The AST guard. |
| `tests/test_synthetic_exports.py` | New. Small tests of the shared helpers. |
| `README.md` | One new bullet at the end of "Backend conventions". |

Not touched: `src/miles/config.py`, `tests/conftest.py`, `.env.example`, `pyproject.toml`, `uv.lock`, `.claude/`, `docs/`.

### Public API (the contract for #55, #56, #57 and #59)

Importers use `from miles.extract import staging, text` or import the names directly. Everything below is public. Anything else in the two modules is prefixed `_` and private.

#### `miles.extract.text`

```python
@dataclass(frozen=True, slots=True)
class DecodedText:
    text: str            # no BOM, newlines normalised to LF
    repaired_bytes: int  # bytes that were not valid UTF-8; 0 if none

def decode_export(data: bytes) -> DecodedText: ...

def read_export(path: Path) -> DecodedText: ...
    # decode_export(path.read_bytes()). OSError propagates.

def split_lines(text: str) -> list[str]: ...
    # text.split("\n"). Lossless: "\n".join(split_lines(t)) == t.
    # "a\nb\n" -> ["a", "b", ""].  "a\nb" -> ["a", "b"].  "" -> [""].

def parse_export_date(value: str) -> datetime | None: ...
    # Naive datetime (no tzinfo), seconds 0. None if the value doesn't fit.

def list_export_files(folder: Path, suffix: str) -> list[Path]: ...
    # suffix includes the dot: ".txt" or ".csv".
    # Raises staging.SourceFailed(staging.REASON_FOLDER_MISSING) or
    # staging.SourceFailed(staging.REASON_NO_FILES). Never returns [].
```

#### `miles.extract.staging`

```python
SCHEMA_VERSION = 1

Source = Literal["apple_notes", "apple_reminders", "course_checklist"]
WriteResult = Literal["written", "unchanged"]

WARN_ENCODING_REPAIRED = "encoding_repaired"   # detail: str(repaired_bytes)
WARN_DATE_UNPARSED = "date_unparsed"           # detail: the field label, e.g. "Created"

REASON_FOLDER_MISSING = "input folder not found"
REASON_NO_FILES = "no input files"

class StagingModel(BaseModel):
    """Base for every staging model. extra="forbid"."""
    model_config = ConfigDict(extra="forbid")

class SkippedFile(StagingModel):
    file: str     # file name only, never a path
    reason: str   # snake_case code, e.g. "missing_header"

class StagingWarning(StagingModel):
    code: str         # snake_case code
    file: str         # file name only, never a path
    detail: str = ""  # short, always a string ("" when there is nothing to add)

class StagingDocument(StagingModel):
    schema_version: Literal[1] = SCHEMA_VERSION
    source: Source
    skipped: list[SkippedFile] = Field(default_factory=list)
    warnings: list[StagingWarning] = Field(default_factory=list)

class SourceFailed(Exception):
    reason: str
    def __init__(self, reason: str) -> None: ...
    # ValueError if reason is empty or not ASCII. str(exc) == reason.

def format_datetime(value: datetime) -> str: ...   # "2031-06-03T19:02"
def format_date(value: date) -> str: ...           # "2031-06-03" (a datetime is accepted)

def to_json_bytes(document: StagingDocument) -> bytes: ...
def write_staging(document: StagingDocument, path: Path) -> WriteResult: ...
    # path is the target file, e.g. <private>/staging/notes.json. OSError propagates.
```

#### How an importer uses it

- **Document model.** Subclass `StagingDocument` in the importer's own module, narrow `source` and add the body fields. Record models subclass `StagingModel`.

  ```python
  class NotesDocument(StagingDocument):
      source: Literal["apple_notes"] = "apple_notes"
      records: list[NoteRecord] = Field(default_factory=list)
  ```

- **Key order** in the written file: `schema_version`, `source`, the subclass's own fields in declaration order, then `skipped`, `warnings`. The writer moves `skipped` and `warnings` to the end, so the subclass doesn't have to redeclare them. Nested models are written in declaration order. A `dict` field (e.g. `extra_headers`) is written in insertion order, so the importer must insert in a deterministic order (file order).
- **Null fields are written** as `null`, never omitted.
- **Dates are `str | None` fields.** The importer converts with `format_datetime`/`format_date` before building the record. Don't put `datetime` or `date` objects in a staging model: pydantic's own JSON form (with seconds) would end up in the file.
- **`file`** in `SkippedFile` and `StagingWarning` is `path.name`. A record's `id` is also `path.name`.
- **Reading a folder.** `for path in text.list_export_files(folder, ".txt"): decoded = text.read_export(path)`. If `decoded.repaired_bytes` is non-zero, set `encoding_repaired` on the record and add `StagingWarning(code=WARN_ENCODING_REPAIRED, file=path.name, detail=str(decoded.repaired_bytes))`.
- **Dates.** A blank value is null with no warning. A non-blank value for which `parse_export_date` returns `None` is null with `StagingWarning(code=WARN_DATE_UNPARSED, file=path.name, detail=<label>)`.
- **Source failure.** `list_export_files` already raises for a missing folder and for no matching files. An importer with its own whole-source failure (the checklist's "no file has a semester code") raises `SourceFailed("<short ASCII reason>")` with a fixed string that contains no file name, path or cell text. #59 prints the reason next to the folder path it already knows.
- **An importer returns the document and writes nothing.** #59 calls `write_staging`.
- **CSV (#57).** `decode_export` returns LF-only text. Feed it to `csv.reader(io.StringIO(decoded.text, newline=""))`.

### Approach

**`decode_export`.** Strip a leading `b"\xef\xbb\xbf"`. Then loop: try `data[pos:].decode("utf-8")`; on `UnicodeDecodeError` keep the valid prefix (`exc.object[:exc.start]`), decode each byte of `exc.object[exc.start:exc.end]` with cp1252 (falling back to `"�"` on `UnicodeDecodeError`), add `exc.end - exc.start` to the count, and continue after it. Finally replace `"\r\n"` then `"\r"` with `"\n"`.

**`parse_export_date`.** One compiled pattern, applied with `fullmatch` to `value.strip()`:

```
([0-9]{1,2})\s+([A-Za-z]{3})\s+([0-9]{4})\s+at\s+([0-9]{1,2}):([0-9]{2})\s+(AM|PM)
```

`\s` is the Unicode-aware default for `str` patterns, so it matches U+202F and U+00A0. Digits are `[0-9]`, not `\d`, so other scripts' digits don't match. The month is looked up in a module-level dict `{"Jan": 1, ..., "Dec": 12}`. The hour must be 1 to 12 and the minute 0 to 59. 12 AM is hour 0 and 12 PM is hour 12. The `datetime(...)` constructor runs inside `try/except ValueError`, so 31 Feb gives `None`.

**`list_export_files`.** If `folder` isn't a directory, raise `SourceFailed(REASON_FOLDER_MISSING)`. Take `folder.iterdir()` entries that are files and whose `suffix.lower()` equals `suffix.lower()`. Sort by the key `(base, number, name)`: when the stem matches `^(.*)-([0-9]+)$`, `base` is group 1 and `number` is `int(group 2)`; otherwise `base` is the stem and `number` is 1. `name` breaks ties (`Export.txt` before `Export-1.txt`). Strings compare by code point, so the order is the same on Windows and Linux. No recursion into subfolders. If the list is empty, raise `SourceFailed(REASON_NO_FILES)`.

**`format_datetime` / `format_date`.** Built with f-strings from the integer fields (`f"{v.year:04d}-{v.month:02d}-..."`), not `strftime`, so there is no locale or platform difference. Seconds and tzinfo are ignored.

**`to_json_bytes`.** `data = document.model_dump(mode="json")`; pop `skipped` and `warnings` and re-insert them last; `json.dumps(data, ensure_ascii=False, indent=2) + "\n"`; encode as UTF-8. No `sort_keys`.

**`write_staging`.**

1. `new = to_json_bytes(document)`. A serialisation error happens here, before anything on disk changes.
2. `path.parent.mkdir(parents=True, exist_ok=True)`.
3. If `path.is_file()` and `path.read_bytes() == new`, return `"unchanged"`. The comparison is on full bytes, never size or time (hazard 34).
4. `tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False)`. Write, flush, `os.fsync`, close.
5. `os.replace(temp, path)`. Return `"written"`.
6. On any exception in steps 4 and 5, remove the temporary file (ignoring a failure to remove it) and re-raise. The old target is untouched, because it is only ever replaced in one step. On Windows `os.replace` raises `PermissionError` when the target is open in another program (hazard 20); that propagates for #59 to report.

**Guard test** (`tests/test_extract_guard.py`), in the style of `tests/test_no_toplevel_webview.py`. It parses every `*.py` under `src/miles/extract/` and walks the whole tree (not only top-level statements):

- In every module except `__main__.py`: no `ast.Name`, `ast.Attribute` or import alias named `load_settings` or `find_repo_root`, and no import of `miles.config`.
- In every module: no import of `miles.db`, and no attribute named `splitlines`.

The check is a function taking source text, and the file also tests that function against small in-test source strings (one per offence, plus a clean one, plus `__main__` being allowed `load_settings`). This proves the guard isn't vacuous while the package has no offender. It also asserts that it found at least `text.py` and `staging.py`, so a moved package can't make it pass by scanning nothing.

**`tests/synthetic_exports/__init__.py`.** `tests/` has a `conftest.py` and no `__init__.py`, so pytest puts `tests/` on `sys.path` and test modules import the package as `synthetic_exports`. Ruff already treats `tests` as a source root (`src = ["src", "tests"]`), so import sorting sees it as first-party. Contents:

```python
NNBSP = " "     # narrow no-break space: the character before AM/PM in real exports
NBSP = " "
LINE_SEP = " "

def write_export(folder: Path, name: str, data: bytes) -> Path: ...
    # Creates folder if needed, writes the bytes unchanged, returns the file path.
    # TypeError if data is not bytes, so nobody passes text by mistake.

def export_date(value: datetime, *, space: str = NNBSP) -> str: ...
    # "3 Jun 2031 at 7:02<space>PM": day and hour not zero-padded.
```

`export_date` has its own month table (it must not call the code under test). Later tasks add `synthetic_exports/notes.py`, `reminders.py` and `checklist.py`. #59 makes the package runnable as a script; this task adds no `__main__.py`.

**README.** One bullet at the end of "Backend conventions" (after "Ignore rules", away from the settings bullets that #53 edits):

> **Extract package.** `miles.extract` modules take explicit paths; only its `__main__` may call `load_settings()` (`tests/test_extract_guard.py` enforces this). Read exports as bytes through `miles.extract.text`, and never use `str.splitlines()`, which splits on U+2028. Synthetic exports are built as bytes into `tmp_path` with the helpers in `tests/synthetic_exports/`; no fixture file is committed.

### Tests

All inputs are bytes or strings built in the test. All values are invented (`Export.txt`, `Example note`, 2031 dates).

`tests/test_extract_text.py`

- Decode: plain UTF-8 with `⁃`, `✓` and U+202F round-trips with `repaired_bytes == 0`.
- Decode: BOM input equals the same input without BOM. A BOM is not counted as repaired.
- Decode: CRLF input and lone-CR input equal the LF input.
- Decode: one `0x92` between valid multi-byte text (`"\t⁃\tFirst".encode() + b"\x92" + "3 Jun 2031 at 7:02 PM".encode()`) gives `’` at that place, `repaired_bytes == 1`, and the text before and after unchanged, so the date still parses.
- Decode: `0x81` gives U+FFFD. A truncated sequence (`b"\xe2\x80"` then `A`) counts 2 and keeps the `A`. Invalid bytes at the very start and the very end. Empty input gives `""` and 0.
- `read_export` on a file written with `write_export` equals `decode_export` of the same bytes.
- Lines: a line holding U+2028 stays one line (also U+2029, U+0085, `\x0b`, `\x0c`). The three documented examples. `"\n".join(split_lines(t)) == t`.
- Dates: `3 Jun 2031 at 7:02<U+202F>PM` and the same with an ordinary space both give `datetime(2031, 6, 3, 19, 2)`. U+00A0 and a run of several spaces work. `12:00 AM` is hour 0, `12:05 PM` is hour 12, `1:00 AM` is hour 1. All twelve months. Leading and trailing whitespace is ignored.
- Dates giving `None`: `""`, `"tomorrow"`, `Sept`, `jun`, hour 0, hour 13, minute 60, `31 Feb`, a 24-hour time with no AM/PM, text after the date.
- Dates and locale: the module source doesn't mention `strptime` or `locale` (checked on the AST or source text).
- Files: `Export.txt`, `Export-2.txt`, `Export-10.txt` created in a shuffled order come back in that order. Two stems interleave correctly (`Alpha-3` before `Export`). Other suffixes and a subfolder holding a `.txt` are left out. `.TXT` is matched. `Export.txt` comes before `Export-1.txt`.
- Files: a missing folder raises `SourceFailed` with `REASON_FOLDER_MISSING`; an empty folder, or one with only other suffixes, raises with `REASON_NO_FILES`.

`tests/test_extract_staging.py` (with a small document subclass and record model defined in the test file)

- `format_datetime(datetime(2031, 6, 3, 19, 2, 59))` is `"2031-06-03T19:02"`. `format_date(date(2031, 8, 4))` is `"2031-08-04"`, and a `datetime` gives its date.
- `SourceFailed("no input files")` has that `reason` and `str`. An empty or non-ASCII reason raises `ValueError`.
- Models reject an unknown field. `detail` defaults to `""`.
- `to_json_bytes`: the exact expected bytes for a small document, covering key order (`schema_version`, `source`, `records`, `skipped`, `warnings`, with `source` narrowed in the subclass), two-space indent, `null` for a None field, non-ASCII (`⁃`, U+202F, U+2028) present as raw UTF-8 with no `\u` escape, no BOM, no `\r`, exactly one final newline.
- `write_staging` to a path whose parent doesn't exist creates it and returns `"written"`; the file equals `to_json_bytes`.
- Writing the same document again returns `"unchanged"`, the bytes are identical, and the file was not rewritten (`os.replace` monkeypatched to fail the test if called).
- Writing a changed document returns `"written"` and the file holds the new bytes.
- Failed write: with `os.replace` monkeypatched to raise `OSError`, `write_staging` raises, the old file's bytes are intact, and the folder holds only the target file (no temporary file left).
- After a successful write the folder holds only the target file.

`tests/test_extract_guard.py`: as described above.

`tests/test_synthetic_exports.py`: `write_export` writes CRLF and invalid bytes unchanged and creates the folder; passing `str` raises `TypeError`; `export_date` uses U+202F by default and its output parses back to the same value with `parse_export_date`.

### Key decisions and rejected alternatives

- **`list_export_files` raises `SourceFailed` itself.** Rejected: returning `[]` and leaving each importer to check. Three parallel importers would each write the same two checks with their own reason strings, and #59 prints the reason.
- **Envelope as a base class whose `skipped` and `warnings` the writer moves last.** Rejected: a base with only `schema_version` and `source`, with each importer redeclaring `skipped` and `warnings` at the end. Key order would then depend on three authors remembering it, and #59 would have no common type to read counts from. Rejected: `sort_keys=True`. It is deterministic but breaks the readable order shown in scope §3.4.
- **A manual decode loop.** Rejected: `codecs.register_error` with a custom handler. It registers a process-wide name at import time. Rejected: whole-file cp1252 fallback (scope §3.5: one bad byte would corrupt every bullet and date).
- **A regex and a month table.** Rejected: `datetime.strptime` with `%b`/`%p`, which follow the process locale (hazard 7).
- **Decoding and newline normalisation in one function.** No caller needs un-normalised text, and one function means no importer can forget the second step.
- **Comparing bytes before writing.** Rejected: always writing and comparing afterwards. It would change the file's modification time on every run, and "unchanged" would no longer mean untouched.
- **Helper package in `tests/`, not `src/`.** Synthetic-export builders are test code and must not ship in the `miles` package.
- **No constants for folder or staging file names here.** They belong to the command (#59).

## Acceptance criteria

- [ ] `src/miles/extract/__init__.py`, `text.py` and `staging.py` exist with exactly the public names and signatures in "Public API".
- [ ] `parse_export_date` returns `datetime(2031, 6, 3, 19, 2)` for `3 Jun 2031 at 7:02 PM` written with U+202F and with an ordinary space (O10). An unparseable value gives `None`.
- [ ] A line holding U+2028 stays one line through `decode_export` and `split_lines` (O12).
- [ ] BOM input and CRLF input decode to the same text as plain input. Invalid bytes are repaired and counted without changing the valid text around them (O14).
- [ ] `Export.txt`, `Export-2.txt`, `Export-10.txt` are listed in that order (O15).
- [ ] A missing folder and a folder with no matching file each raise `SourceFailed` with an ASCII reason.
- [ ] `to_json_bytes` output is UTF-8 with no BOM, LF only, two-space indent, raw non-ASCII, the fixed key order and one final newline.
- [ ] Writing the same document twice leaves the bytes identical and returns `"unchanged"` the second time (part of O4).
- [ ] A failed write leaves the old file intact and no temporary file behind.
- [ ] The guard test fails for a module (other than `__main__`) that refers to `load_settings` or `find_repo_root`, and passes on the package.
- [ ] No module in the package imports `miles.config` or `miles.db`, or uses `splitlines`, `strptime` or `locale`.
- [ ] `tests/synthetic_exports/__init__.py` exists and is importable from tests as `synthetic_exports`.
- [ ] No fixture file is committed, no new folder is named `private` or `state`, and every fixture value is invented.
- [ ] Tests are written and pass. `npm run check` passes on Windows. CI is green.
- [ ] `pyproject.toml` and `uv.lock` are not in the diff.
- [ ] Permanent documentation is updated: the README "Backend conventions" bullet, and a docstring on every public name.

Manual testing: none. This task has no command or UI. The manual-testing section for the feature is #60's.

## Design notes

### Staging bytes, by example

A document built from the test subclass:

```json
{
  "schema_version": 1,
  "source": "apple_notes",
  "records": [
    {
      "id": "Export-2.txt",
      "title": "Example ⁃ note",
      "created": null
    }
  ],
  "skipped": [
    {
      "file": "Export-3.txt",
      "reason": "missing_header"
    }
  ],
  "warnings": [
    {
      "code": "date_unparsed",
      "file": "Export-2.txt",
      "detail": "Created"
    }
  ]
}
```

followed by one `\n`. Empty lists are written as `[]`.

### Edge cases

| Case | Behaviour |
|---|---|
| UTF-16 or other BOMs | Not handled specially. The bytes go through the repair path. |
| NUL and other control characters | Kept as decoded. JSON escapes them on writing. |
| BOM in the middle of a file | Kept (it is a valid U+FEFF). Only a leading one is dropped. |
| `0x80` to `0x9F` invalid bytes | cp1252 characters (`€`, `’`, ...), except the five undefined ones, which become U+FFFD. |
| Overlong or surrogate UTF-8 | Invalid, so repaired byte by byte and counted. |
| Final newline | `split_lines` returns a last empty string. Each importer applies its own rule for it (scope §3.6 step 4). |
| `Export-0.txt` | Number 0, so before `Export.txt`. |
| `My-note-2031.txt` | Base `My-note`, number 2031. Harmless: order is still deterministic. |
| Stems differing only in case | Ordered by code point (upper case first). Same on both platforms. |
| Target path is a directory, or the folder can't be created | `OSError` propagates. Nothing is written. |
| Existing target is not valid JSON | It is compared as bytes only, so it is simply replaced. |
| Process killed between write and replace | A `<name>.<random>.tmp` file may remain in the staging folder. The target is intact. Nothing reads `.tmp` files. |
| Time zone on a `datetime` passed to `format_datetime` | Ignored. Exports carry none, and `parse_export_date` never sets one. |

### Dependency direction

```
text  ->  staging (for SourceFailed and the two reasons)  ->  pydantic, stdlib
notes / reminders / checklist (later)  ->  text, staging
__main__ (later)  ->  importers, staging, miles.config
```

`staging` doesn't import `text`.

### Size

About 170 lines of source and 350 of tests. One PR.

## Open Questions

None blocking. Assumptions made in pipeline mode (**[data]** changes what is stored in staging, **[visible]** changes what the owner sees):

- ASSUMED: `list_export_files` raises `SourceFailed` for a missing folder and for no matching files, with the fixed reasons `input folder not found` and `no input files` (because three parallel importers would otherwise each write the same checks with different wording, and #59 prints the reason). **[visible]**
- ASSUMED: `SourceFailed` carries only the reason, not the folder path (because #59 already knows the folder, and a path is a machine detail that may not be ASCII).
- ASSUMED: the envelope is a base class `StagingDocument`, and the writer places `skipped` and `warnings` after the subclass's fields (because scope §3.4 shows them last, and pydantic would otherwise put inherited fields first). **[data]**
- ASSUMED: null fields are written as `null`, not omitted, and empty lists as `[]` (because the scope's record examples show `null` values). **[data]**
- ASSUMED: `StagingWarning.detail` is always a string, `""` when there is nothing to add, and counts are written as digit strings (because scope §3.8 shows `"detail": "5"`). **[data]**
- ASSUMED: the repaired count is the number of invalid bytes, not the number of sequences, and a BOM isn't counted (because the scope says "the number of bytes"). **[data]**
- ASSUMED: `decode_export` also normalises newlines (because no caller needs the un-normalised text).
- ASSUMED: only a UTF-8 BOM is handled (because the scope names no other encoding, and every real file is UTF-8).
- ASSUMED: the date parser is strict about case (`Jun`, `AM`, `PM`), needs whitespace between every part including before AM/PM, and rejects `Sept` (because that is the only form in the exports, and a value that doesn't fit becomes null with a visible `date_unparsed` warning instead of a guess). **[data]**
- ASSUMED: file suffixes match with case ignored, stems order by code point, and the file name breaks ties (because the order must be the same on Windows and Linux).
- ASSUMED: a trailing `-<n>` is read as a number on any stem, including hand-named files (because the scope gives one rule for all files).
- ASSUMED: the temporary file is flushed and `fsync`ed before `os.replace`, and write errors propagate as `OSError` for #59 to report (because scope §4 item 6 asks for safe writes, and exit codes are #59's).
- ASSUMED: there is no shared `HH:MM` formatter (because only Reminders `due_time` needs one, and the issue lists two formats).
- ASSUMED: the two warning codes used by more than one importer (`encoding_repaired`, `date_unparsed`) are constants in `staging`, and per-source codes stay in each importer (because Notes and Reminders must spell them the same).
- ASSUMED: the guard test also forbids importing `miles.config` (outside `__main__`) and `miles.db`, and any use of `splitlines`, in the package (because the issue states all three as constraints, and three importers are about to be written in parallel).
- ASSUMED: the helper location is the package `tests/synthetic_exports/`, imported as `synthetic_exports`, with `write_export` and `export_date` shared (because pytest already puts `tests/` on the path, and both Notes and Reminders builders need the same date text).
- ASSUMED: the permanent documentation for this task is one README "Backend conventions" bullet plus docstrings (because the owner's guide and testing section are #60's, and the README is where shared backend conventions are recorded until `docs/architecture.md` exists).
