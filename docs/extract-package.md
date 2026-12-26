# The `miles.extract` package

Shared base for the one-off data importers (ML-03, epic #4): Notes (#55), Reminders (#56), the course checklist (#57) and the import command (#59). The importers are built in parallel against the names below, so **don't rename or change a public name** without updating every importer. The docstrings in `src/miles/extract/text.py` and `src/miles/extract/staging.py` define each name's behaviour. This page covers how they fit together and why. (From PR #63, issue #54.) The Notes importer's parsing rules and record shape are in [`extract-notes.md`](extract-notes.md). The Reminders importer's are in [`extract-reminders.md`](extract-reminders.md). The course checklist's rules and document are in [`extract-checklist.md`](extract-checklist.md).

## Public API

Import the modules (`from miles.extract import staging, text`) or the names directly. `__init__.py` re-exports nothing. Anything prefixed `_` is private.

`miles.extract.text`:

| Name | Signature or fields |
|---|---|
| `DecodedText` | frozen dataclass: `text: str`, `repaired_bytes: int` |
| `decode_export` | `(data: bytes) -> DecodedText` |
| `read_export` | `(path: Path) -> DecodedText` |
| `split_lines` | `(text: str) -> list[str]` |
| `parse_export_date` | `(value: str) -> datetime \| None` |
| `list_export_files` | `(folder: Path, suffix: str) -> list[Path]`; the suffix includes the dot; raises `SourceFailed`, never returns `[]` |

`miles.extract.staging`:

| Name | Signature, fields or value |
|---|---|
| `SCHEMA_VERSION` | `1` |
| `Source` | `Literal["apple_notes", "apple_reminders", "course_checklist"]` |
| `WriteResult` | `Literal["written", "unchanged"]`, re-exported from `miles.privatefiles` |
| `WARN_ENCODING_REPAIRED` | `"encoding_repaired"` |
| `WARN_DATE_UNPARSED` | `"date_unparsed"` |
| `REASON_FOLDER_MISSING` | `"input folder not found"` |
| `REASON_NO_FILES` | `"no input files"` |
| `StagingModel` | pydantic base for every staging model; unknown fields are rejected |
| `SkippedFile` | `file: str`, `reason: str` |
| `StagingWarning` | `code: str`, `file: str`, `detail: str = ""` |
| `StagingDocument` | `schema_version: Literal[1] = 1`, `source: Source`, `skipped: list[SkippedFile] = []`, `warnings: list[StagingWarning] = []` |
| `SourceFailed` | exception: `SourceFailed(reason: str)`, with `.reason` |
| `format_datetime` | `(value: datetime) -> str`, e.g. `2031-06-03T19:02` |
| `format_date` | `(value: date) -> str`, e.g. `2031-06-03` |
| `to_json_bytes` | `(document: StagingDocument) -> bytes` |
| `write_staging` | `(document: StagingDocument, path: Path) -> WriteResult`; `path` is the target file. A thin caller of `miles.privatefiles.write_bytes_atomic` |

`text` imports `staging`; `staging` doesn't import `text`. Importers import both. Only `__main__` (#59) may use `miles.config`.

## How an importer uses it

- **Document model.** Subclass `StagingDocument` in the importer's own module, narrow `source` and add the body fields. Record models subclass `StagingModel`.

  ```python
  class NotesDocument(StagingDocument):
      source: Literal["apple_notes"] = "apple_notes"
      records: list[NoteRecord] = Field(default_factory=list)
  ```

- **Reading a folder.** Loop over `text.list_export_files(folder, ".txt")` and call `text.read_export(path)` on each. If `repaired_bytes` isn't zero, set `encoding_repaired` on the record and add `StagingWarning(code=WARN_ENCODING_REPAIRED, file=path.name, detail=str(decoded.repaired_bytes))`.
- **Lines.** Use `text.split_lines`, never `str.splitlines()`. Text ending in a newline gives a last empty string, and each importer applies its own rule for it.
- **Dates.** A blank value is null with no warning. A non-blank value for which `parse_export_date` returns `None` is null with `StagingWarning(code=WARN_DATE_UNPARSED, file=path.name, detail=<field label>)`, e.g. `Created`. Convert parsed dates with `format_datetime` or `format_date` before building the record, and declare the fields `str | None`. A `datetime` or `date` object in a staging model would be written in pydantic's own form, with seconds.
- **File names.** `file` in `SkippedFile` and `StagingWarning`, and a record's `id`, are `path.name`, never a path.
- **Source failure.** `list_export_files` already raises `SourceFailed` for a missing folder and for no matching file. An importer with its own whole-source failure raises `SourceFailed` with a fixed, short ASCII reason holding no file name, path or export text, because the command prints it (next to the folder it already knows).
- **CSV (#57).** Pass the decoded text to `csv.reader(io.StringIO(decoded.text, newline=""))`.
- **Writing.** An importer returns its document and writes nothing. The command (#59) calls `write_staging`. Nothing in the package prints, except the command.
- **Warning codes.** The two codes shared by several importers are constants in `staging`. Codes used by one source stay in that importer.
- **Tests.** Each importer adds its own builder module to `tests/synthetic_exports/` (`notes.py`, `reminders.py`, `checklist.py`) and doesn't edit that package's `__init__.py`, which holds the shared `write_export`, `export_date` and special spaces. Write invisible characters as escapes such as `\u202f`; a test fails if the shared ones change.

## The import command

`src/miles/extract/__main__.py` is what the owner runs (PR #78, issue #59):

```
uv run python -m miles.extract [notes] [reminders] [checklist] [--private-dir PATH]
```

The owner's steps for producing the exports and running the command are in [`setup/data-export.md`](setup/data-export.md).

No source named means all three. They always run in that order, once each. Source names must be together: `notes --private-dir X checklist` is refused. `main(argv) -> int` returns the exit code, so another entry point can call it.

**Folders.** Input is `notes`, `reminders` and `sheets` under the private folder. Output is `staging/notes.json`, `staging/reminders.json` and `staging/checklist.json`. With `--private-dir`, settings aren't loaded at all, and a relative path starts from the current directory.

**Folder check.** Before anything is read or written, `check_private_dir` (in `miles.privatefiles`, re-exported from `miles.extract.__main__` with `IGNORED_FOLDER`) makes sure that personal files can't land where git would track them. A folder inside the repo must be in or under one named exactly `private`, the name in `.gitignore` (a test pins that line). The resolved `staging` folder gets the same check, because it may be a link. The repo is recognised with `os.path.samefile` and not by comparing text, because Windows has several spellings of one path. The function reads the disk and may raise `OSError`, which `main` treats as a refusal. An empty or blank `MILES_PRIVATE_DIR=` is refused earlier, by `Settings`.

**Failures.** Each source stands alone. A failed one prints `<name>: FAILED <reason> in <folder>`, keeps its staging file, and the others still run. An `OSError` or any other exception shows only its class name, because its message can quote an export. A checklist with no courses fails, so a blank sheet can't replace good staging.

**Summary.** One line per source, then one line per warning code with its count. The checklist line counts courses that have a code, and all items including general ones. `suspect_date_columns` shows the number of columns and not of warnings. The output is ASCII and never holds text or file names from an export. Paths are printed in full.

| Exit code | Meaning |
|---|---|
| 0 | Every requested source was staged and no file was skipped. Warnings don't matter |
| 1 | A source failed, or a file was skipped, also when staging is `unchanged` |
| 2 | Refused: bad arguments, settings, `.env` or private folder. Nothing was read or written |

**Trying it out.** `uv run python tests/build_synthetic_exports.py <folder>` writes an invented set of all three exports to a folder outside the checkout. Then run the command with `--private-dir <folder>`.

## Staging file format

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

- Key order is `schema_version`, `source`, the importer's own fields in declaration order, then `skipped` and `warnings`. The writer moves those two last. A `dict` field is written in insertion order, so fill it in a deterministic order (file order).
- A missing value is written as `null` and an empty list as `[]`, never left out.
- A warning's `detail` is always text, so a count of 5 is `"5"`.
- Dates are text with no seconds or time zone.
- The file is UTF-8 without a BOM, with LF, two-space indent, non-ASCII written as itself and one final newline. The same document always gives the same bytes.

## Why it works this way

- **Invalid bytes are repaired one by one.** Falling back to cp1252 for the whole file would fix one bad byte and garble every bullet and date around it. The count is of bytes, not damaged places, and a BOM isn't counted. Only a UTF-8 BOM is handled.
- **Dates are matched strictly.** Only `3 Jun 2031 at 7:02 PM` is read, with any kind of space. `Sept`, `jun` or a 24-hour time becomes null with a warning, because a wrong guess would look like real data. A later export (#51) from a phone with other region settings could lose its dates this way, but the warnings would show it. `strptime` isn't used because it follows the machine's locale.
- **Files sort by number, not text.** The number in the file name carries the reminder order, and a text sort puts `Export-10` before `Export-2`. No number counts as 1, and `Export.txt` comes before `Export-1.txt`. The order is the same on Windows and Linux.
- **Missing and empty folders fail in one place**, so three importers can't word the same failure differently, and an empty folder never produces an empty staging file.
- **Writes are skipped if nothing changed, and atomic otherwise.** `write_staging` compares full bytes, then writes a temporary file and swaps it in. The mechanics are `miles.privatefiles.write_bytes_atomic`, which also creates the target's folder, so a caller must check the folder before writing rather than rely on the helper refusing a missing one. The helpers call `os.replace`, `os.fsync` and `os.path.samefile` through the shared `os` module, and the failure tests patch those attributes. Changing the imports to `from os import replace` (or similar) would silently stop those patches from reaching the code.
- **One JSON file per source, rebuilt whole on every run.** One file per record would leave orphans when an export file is removed, and a crash could leave a half-updated set. SQLite tables weren't used because the issue asked for JSON and the importers don't need the database. A run time or content hash in the document would stop a re-run from giving the same bytes, which is the simple proof that it changed nothing.
- **A setting, not a path built from the repo root.** The command finds the private folder through `MILES_PRIVATE_DIR`, because the test fixture can redirect a setting into `tmp_path`. A `find_repo_root() / "private"` inside the command would make a test that runs it with no arguments read the real exports and overwrite real staging. `tests/test_extract_guard.py` keeps the other modules from doing that.
- **Test exports are built in code, never committed.** `.gitattributes` would turn a committed CRLF file into LF, and might treat invalid bytes unpredictably. `.gitignore` ignores a folder named `private` at any depth, so a fixture folder with that name would be left out of commits silently, and tests would pass locally and fail in CI.
- **Imported text is data.** Titles, bodies, notes and labels are stored verbatim and never interpreted. A later epic that passes them to the AI must treat them as data, never as instructions.

## What staging can't tell ML-04 (#10)

- **Ids don't survive a new export.** A record's `id` is its file name. The Notes export numbers files newest-modified first, so editing one note renumbers others, and adding a reminder shifts the reminder numbers. Note titles aren't unique either. Matching records between two exports is ML-04's job, using the fields staging keeps (title, created date, list, parent).
- **The exports drop things without a trace.** Attachments and images in a note leave no placeholder, so their loss can't be detected. Reminders lose repeat settings, due times, priority, flags and every completed reminder. The checklist CSV loses colours, cell notes and formatting. Only the `recurring` list is flagged (`repeat_unknown`).

## Known limits

- On Windows, `write_staging` raises `PermissionError` if the staging file is open in another program. The command reports that source as failed, and the old file stays intact.
- Killing the process mid-write can leave a `<name>.<random>.tmp` file in the staging folder. The real file is intact and nothing reads `.tmp` files.
- Decoding time grows with the square of the number of invalid bytes. 120 KB with every byte invalid took about 0.5 s, and 1 MB with every byte invalid didn't finish within two minutes. This doesn't matter for the exports being imported.
- The package has been tested with invented data only. The first proof against the real exports is the owner's first run of the command.
- The folder check knows only the checkout it runs from. A folder inside another checkout or worktree counts as outside the repo. So does a network share whose own root is a subfolder of the repo.
- Only the exact name `private` counts. `Private` is refused, although git on Windows ignores it too. `~` isn't expanded.
- A notes or reminders run in which every file is skipped still overwrites staging, with no records. Put the right exports back and run it again.
- A checklist with only general items, or with one stray label (read as a course), is written with exit code 0. The counts show it.
- The builder script compares path text in its own inside-the-checkout check. It handles invented data only.
- The tests for the `\\?\` and `\\localhost` spellings of a path run only on Windows, so CI skips them. Another test covers the same logic everywhere. After changing the folder check, run `npm run check` on Windows.
