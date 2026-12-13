# PR #63: Extract package base

Issue #54 (task T2 of epic #4, ML-03 one-off data extraction). Branch `feat/issue-54-extract-package-base`. Plan: `plan/issue-54-extract-package-base.md`. Review: approved in round 1. CI `backend` and `frontend` green.

## 1. Criticality
Criticality: med

- Technical risk: med. This is the shared base that three importers (#55, #56, #57) and the command (#59) will be written against, so it meets the "shared/core utilities" criterion. A subtle mistake would put wrong characters, missing dates or the wrong reminder order into the staging files without an error. The damage is contained: nothing calls this code yet, it never changes the exports, staging can be rebuilt by running the import again, and reverting the PR removes it completely.
- Design decisions: low. Nothing in MILES behaves differently after this merge. The choices that will show up later are small (§2).
- Considered higher: high. It doesn't apply: the two differences from the plan are minor (§3.6), and every acceptance criterion has an automated test or a `cli` row.
- Criteria resting only on testing-table rows: 8, 9, 10, 11, 12 (of §7)

## 2. Design decisions

The owner sees no change today. These planner assumptions take effect when the importers and the command land. None is large.

### 2.1 A missing or empty export folder is a failure, not an empty result

**Before:** the epic scope said such a source fails and its earlier staging file is left alone, but not how the failure is worded. **After:** file listing itself stops the source, with one of two fixed messages: `input folder not found` or `no input files`. The command (#59) will print them. The alternative was for each importer to check for itself, which risked three different wordings. Chosen by the planner (`ASSUMED:`).

### 2.2 What staging files look like

Staging files are the JSON files the importers will write to the private folder, for the owner to inspect and ML-04 (#10) to read. The scope fixed most of the format. The planner settled the rest:

- Skipped files and warnings come last in each file, after the source's own data.
- A missing value is written as `null` and an empty list as `[]`, so every record has the same shape.
- A warning's extra detail is always text, so a count of 5 is written `"5"`.
- The repair count is the number of invalid bytes, not the number of damaged places. A byte-order mark isn't counted.

These are cheapest to change now, before #55 to #59 are built on them.

### 2.3 Dates are matched strictly

Only the form found in the real exports is accepted: `3 Jun 2031 at 7:02 PM`, with any kind of space. `Sept`, `jun` or a 24-hour time is not read as a date; the importer will store an empty date and add a warning. The planner chose this over guessing, because a wrong guess would look like real data. The scope records that the current exports use `Sep`, so nothing should be lost today. A later export (#51) from a phone with another region setting could lose its dates, but the warnings would show it.

## 3. What was built

### 3.1 Reading damaged or unusual text

An export is a folder of text files. A file might start with a hidden byte-order mark, use Windows line endings, or hold a few bytes that aren't valid text. Falling back to another encoding for the whole file would fix one bad byte and garble every bullet and date around it.

So only the invalid bytes are repaired. Each is read as the Windows character it most likely was (for example a curly apostrophe), or becomes the `U+FFFD` replacement character if there is none. The rest of the file is untouched, and the number of repaired bytes is reported so the importer can flag the record. Line endings are made uniform in the same step, so no importer can forget it. This is `decode_export` and `read_export` in `src/miles/extract/text.py`.

### 3.2 Keeping lines whole

Notes and reminders can hold a soft line break (U+2028) inside one line. Python's usual line splitter treats it as a new line, which would cut a record in half. `split_lines` splits only on real newlines.

### 3.3 Dates and file order

Export dates have an invisible narrow space before AM/PM, so a pattern that expects an ordinary space fails on every real file. `parse_export_date` accepts any kind of space and uses its own English month table, so the computer's language settings can't change the result.

Files are numbered `Export.txt`, `Export-2.txt`, `Export-10.txt`. An ordinary text sort puts 10 before 2, which would silently scramble the reminder order that later steps depend on. `list_export_files` sorts by the number, the same way on Windows and Linux.

### 3.4 Writing staging files safely

Two things could go wrong when an import is run: a crash could leave a half-written file, or an identical run could look like a change. `write_staging` in `src/miles/extract/staging.py` writes to a temporary file first, then swaps it in as one step. If that fails, the old file stays as it was and the temporary file is removed. If the new content is identical, nothing is written and it reports `unchanged`.

The same module defines the common outer structure of every staging file. Importers extend it with their own records. Unknown fields are rejected, so a typo in an importer fails at once.

### 3.5 Guard rails for the parallel tasks

Three importers are about to be written at the same time. `tests/test_extract_guard.py` fails if any module in the package looks up settings itself (only the future command may), touches the database, or uses the unsafe line splitter. The settings rule keeps a test from reaching the real private folder by accident. `tests/synthetic_exports/` holds helpers for building invented exports inside a temporary folder. The README has one new bullet with these rules.

### 3.6 Differences from the plan

- **File order.** The plan's sort key contradicted its own stated order: it would have put `Export-1.txt` before `Export.txt`. The code follows the stated order. The reviewer accepted this.
- **Plan file layout.** The formatter also checks Python blocks in Markdown, so the plan file was reformatted. Its content is unchanged.

## 4. Technical notes

- **Public names are a contract.** #55, #56, #57 and #59 code against the plan's "Public API" section. Renaming anything after they start breaks parallel branches. Finish & Cleanup removes the plan file. The docstrings cover each name, but the plan's "How an importer uses it" notes have no other home (§5).
- **No new dependency.** Standard library and the already installed pydantic. The lockfile is unchanged.
- **A target open in another program fails the write on Windows.** The old file stays intact and the caller gets a `PermissionError`. #59 has to turn that into a clear message.
- **Killing the process mid-write** can leave a `notes.json.<random>.tmp` file in the staging folder. The real file is intact and nothing reads `.tmp` files.
- **Badly damaged large files are slow.** The time grows with the square of the number of invalid bytes. Measured here: 120 KB (about the largest real note, per the scope) with every byte invalid took about 0.5 s, and with 1 byte in 100 invalid it was too fast to register. A 1 MB file with every byte invalid hadn't finished when the two-minute limit on the whole check ran out. This doesn't matter for these exports.
- **Invisible characters in the test helper** (`tests/synthetic_exports/__init__.py`). The three special spaces are typed as raw characters, so they look like ordinary spaces in an editor. They are correct now. If a tool replaced them with ordinary spaces, no test would notice: this was tried in a scratch copy and all 81 text, staging and helper tests still passed. The importers could then be tested only against ordinary spaces, which is the mistake the helper exists to prevent.

## 5. Anything the human should check

- **Nothing blocks the merge.** Read §2.2 and §2.3 if you care about the staging format.
- **Not verified: the real exports.** This PR was tested with invented data only, as the rules require. That the date form, encoding and file names match the real files rests on the scope's earlier check (its §2.5 and §2.6). The first real proof is your own run of the finished import (#59).
- **Usage notes for #55, #56, #57 and #59.** The plan's "How an importer uses it" notes (for example, when to add a warning and how to format dates) go away with the plan file at cleanup, and those issues don't repeat them. The docstrings cover most of it. Whoever plans those tasks can read the rest in git history.
- **Optional fix:** the invisible characters in the test helper (§8).

## 6. Proposed doc changes

1. **`docs/TESTING_AND_EVALUATION.md`:** add a section "Manual Extract Package Testing (dev/test-only)" with rows 1 to 7 and 13 of §7, the next free number and a Contents entry. Other open PRs may also add sections, so check the number when merging. No existing rows change. Row 8 repeats the existing "Full check" rows, and rows 9 to 12 check this PR only, so they needn't be kept. #60 still owns the feature's own testing section.
2. **`docs/TODO.md`:** add a heading "Data extraction (ML-03)" with these items:
   - "**Write the special spaces in `tests/synthetic_exports/__init__.py` as escapes** and pin their code points (U+202F, U+00A0, U+2028) in a test. They are raw invisible characters now, and no test fails if they become ordinary spaces. (From PR #63.)" Leave this out if it is fixed on this branch.
   - "**#59: handle `OSError` from `write_staging`.** On Windows it raises `PermissionError` when the staging file is open in another program. (From PR #63.)"
3. **`README.md`:** nothing more. The "Extract package" bullet is already in this PR.

## 7. Manual testing for this branch

There is no command or screen yet, so every row is a shell check. Run them in Git Bash from the root of the feature worktree after `npm run setup`. The app doesn't need to be running. All data is invented and goes into new temporary folders. Never point a row at a real `private/` folder. `uv` may print a `VIRTUAL_ENV ... will be ignored` warning, which doesn't matter.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| 1. Export dates parse with the narrow space and an ordinary one; other forms give nothing | `uv run python -c "from miles.extract.text import parse_export_date as p; [print(p(v)) for v in ('3 Jun 2031 at 7:02' + chr(0x202F) + 'PM', '3 Jun 2031 at 7:02 PM', 'tomorrow', '3 Sept 2031 at 7:02 PM')]"` | Four lines: `2031-06-03 19:02:00`, `2031-06-03 19:02:00`, `None`, `None` | cli | pending |
| 2. Invalid bytes are repaired and counted; a byte-order mark and Windows newlines are cleaned up | `uv run python -c "from miles.extract.text import decode_export as d; [print([hex(ord(c)) for c in r.text], r.repaired_bytes) for r in map(d, (bytes.fromhex('e29c9392e29c93'), bytes.fromhex('618162'), bytes.fromhex('efbbbf610d0a620d63')))]"` | Three lines: `['0x2713', '0x2019', '0x2713'] 1`, `['0x61', '0xfffd', '0x62'] 1`, `['0x61', '0xa', '0x62', '0xa', '0x63'] 0` | cli | pending |
| 3. A soft line break stays inside its line | `uv run python -c "from miles.extract.text import decode_export as d, split_lines as s; x = s(d(('one' + chr(0x2028) + 'still one' + chr(13) + chr(10) + 'two' + chr(10)).encode()).text); print(len(x), x[0] == 'one' + chr(0x2028) + 'still one', x[1:])"` | `3 True ['two', '']` | cli | pending |
| 4. Files are listed in number order, other types left out | `uv run python -c "import tempfile, pathlib; from miles.extract.text import list_export_files as f; t = pathlib.Path(tempfile.mkdtemp()); [(t / n).write_bytes(b'') for n in ('Export-10.txt', 'Export-1.txt', 'Export-2.txt', 'Export.txt', 'Other.csv')]; print([p.name for p in f(t, '.txt')])"` | `['Export.txt', 'Export-1.txt', 'Export-2.txt', 'Export-10.txt']` | cli | pending |
| 5. A missing folder and an empty folder each fail with a fixed reason | Run both: `uv run python -c "import tempfile, pathlib; from miles.extract.text import list_export_files as f; f(pathlib.Path(tempfile.mkdtemp()) / 'missing', '.txt')"` and `uv run python -c "import tempfile, pathlib; from miles.extract.text import list_export_files as f; f(pathlib.Path(tempfile.mkdtemp()), '.txt')"` | Both exit with code 1 and a traceback. The last line is `miles.extract.staging.SourceFailed: input folder not found` for the first and `miles.extract.staging.SourceFailed: no input files` for the second | cli | pending |
| 6. The first write creates the folder and file; an identical second write touches nothing; the format is right | `uv run python -c "import json, tempfile, pathlib; from miles.extract.staging import *; p = pathlib.Path(tempfile.mkdtemp()) / 'new' / 'notes.json'; d = StagingDocument(source='apple_notes', warnings=[StagingWarning(code='date_unparsed', file='Export ' + chr(0x2043) + '.txt', detail='Created')]); print(write_staging(d, p)); m = p.stat().st_mtime_ns; print(write_staging(d, p), p.stat().st_mtime_ns == m); b = p.read_bytes(); print(list(json.loads(b)), b.count(bytes([13])), b[:1], list(b[-2:]), chr(0x2043).encode() in b); print([x.name for x in p.parent.iterdir()])"` | Four lines: `written`; `unchanged True`; `['schema_version', 'source', 'skipped', 'warnings'] 0 b'{' [125, 10] True`; `['notes.json']` | cli | pending |
| 7. On Windows, writing while another program has the file open fails safely (CI can't check this) | On Windows: `uv run python -c "import atexit, tempfile, pathlib; from miles.extract.staging import *; p = pathlib.Path(tempfile.mkdtemp()) / 'notes.json'; write_staging(StagingDocument(source='apple_notes'), p); old = p.read_bytes(); h = open(p, 'rb'); atexit.register(lambda: print(p.read_bytes() == old, [x.name for x in p.parent.iterdir()])); write_staging(StagingDocument(source='apple_reminders'), p)"` | A traceback ending in a `PermissionError` line, then `True ['notes.json']` (the old content is kept and no temporary file is left). Exit code 1 | cli | pending |
| 8. The full check passes on Windows (CI covers Linux only) | On Windows: `npm run check; echo "exit $?"` | ruff prints `All checks passed!`, pytest reports `120 passed`, vitest reports `2 passed`, Vite prints `built in`, and the last line is `exit 0` | cli | pending |
| 9. The public names and signatures match the plan's "Public API" | `uv run python -c "import inspect; from miles.extract import text as t, staging as s; [print(m.__name__, sorted(k for k, v in vars(m).items() if getattr(v, '__module__', '') == m.__name__ and not k.startswith('_'))) for m in (t, s)]; print({k: v for k, v in vars(s).items() if k.isupper()}); print(s.Source, s.WriteResult); [print(f.__name__, inspect.signature(f)) for f in (t.decode_export, t.read_export, t.split_lines, t.parse_export_date, t.list_export_files, s.format_datetime, s.format_date, s.to_json_bytes, s.write_staging)]"` and compare with the "Public API" section of `plan/issue-54-extract-package-base.md` | `miles.extract.text` lists exactly `DecodedText`, `decode_export`, `list_export_files`, `parse_export_date`, `read_export`, `split_lines`. `miles.extract.staging` lists exactly `SkippedFile`, `SourceFailed`, `StagingDocument`, `StagingModel`, `StagingWarning`, `format_date`, `format_datetime`, `to_json_bytes`, `write_staging`. The constants are `SCHEMA_VERSION` 1, `WARN_ENCODING_REPAIRED` `encoding_repaired`, `WARN_DATE_UNPARSED` `date_unparsed`, `REASON_FOLDER_MISSING` `input folder not found`, `REASON_NO_FILES` `no input files`. The two type names and nine signatures match the plan | cli | pending |
| 10. The README rule exists and every public class and function is documented | `grep -c "Extract package" README.md`, then `uv run python -c "import ast, pathlib; print([x.name for n in ('text', 'staging') for x in ast.parse(pathlib.Path(f'src/miles/extract/{n}.py').read_text('utf-8')).body if hasattr(x, 'name') and not x.name.startswith('_') and not ast.get_docstring(x)])"` | `1`, then `[]` | cli | pending |
| 11. No fixture file, ignored folder or dependency change is in the PR | `git diff --name-only origin/main...HEAD` | Only `README.md`, files under `docs/summaries/`, `plan/issue-54-extract-package-base.md`, three `.py` files under `src/miles/extract/`, `tests/synthetic_exports/__init__.py` and four `tests/test_*.py` files. No `pyproject.toml`, no `uv.lock`, no `.txt`, `.csv` or `.json` file, and no folder named `private` or `state` | cli | pending |
| 12. Test data uses generic file names and one invented year | `sort -u <(grep -rhoiE -e "[a-z]+(-[0-9]+)?[.]txt" -e "[a-z]+(-[0-9]+)?[.]csv" -e "[a-z]+(-[0-9]+)?[.]json" -e "\b[12][0-9]{3}\b" --include=*.py tests/synthetic_exports tests/test_extract_text.py tests/test_extract_staging.py tests/test_extract_guard.py tests/test_synthetic_exports.py)` | Only `2031` and the names `Alpha-3.txt`, `Export.txt`, `Export.TXT`, `Export-0.txt`, `Export-1.txt`, `Export-2.txt`, `Export-3.txt`, `Export-10.txt`, `folder.txt`, `notes.json` and `Other.csv`, in any order | cli | pending |
| 13. The guard catches a module that looks up settings | `echo "from miles.config import load_settings" > src/miles/extract/_tmp.py; uv run pytest -q tests/test_extract_guard.py; rm src/miles/extract/_tmp.py; uv run pytest -q tests/test_extract_guard.py; git status --porcelain src` | The first run reports `1 failed, 14 passed` and names `_tmp.py:1: miles.config`. The second reports `15 passed`. `git status` prints nothing | cli | pending |

## 8. Ready to merge? / Suggested further changes?

**Ready to merge** once the extra med-level review pass and Verify are done.

One suggested change, which doesn't block: in `tests/synthetic_exports/__init__.py`, write the three special spaces as escape sequences and add a test that checks their code points (U+202F, U+00A0, U+2028). It is a few lines and is best done before #55 and #56 rely on the helper. Otherwise it goes to `docs/TODO.md` (§6).
