# Import command `python -m miles.extract` (issue #59, epic #4 task T7)

Scope: `plan/epics/issue-4-one-off-data-extraction/scope.md` (§1.3 O1 to O9, §2.2, §3.2 to §3.4, §4, §6 hazards 1, 2, 4, 9, 19 to 21, 24, 33). Every example value in this plan is invented.

## Problem statement

The three importers (`import_notes`, `import_reminders`, `import_checklist`) and the staging writer (`write_staging`) are merged, but nothing calls them. The owner has no way to run an import, and ML-04 (#10) has no staging files to read.

This task adds the one command the owner runs, `uv run python -m miles.extract`. It ties each importer to the writer, keeps a failure in one source from damaging existing staging or stopping the others, and prints a summary that is safe to paste into a public issue. It also closes the safety gaps the earlier tasks left in `docs/TODO.md` for this command, most importantly that a wrongly set private folder could put personal files in a place this public repo doesn't ignore.

## Requirements

### Functional

1. **Entry point.** `src/miles/extract/__main__.py` exposes `main(argv: Sequence[str] | None = None) -> int` and ends with `if __name__ == "__main__": sys.exit(main())`. `None` means `sys.argv[1:]`. `main` always returns the exit code and never lets `SystemExit` from argparse escape.
2. **Arguments.** `python -m miles.extract [notes] [reminders] [checklist] [--private-dir PATH]`.
   - No source named means all three. Naming a source twice runs it once. Sources always run in the order notes, reminders, checklist, whatever order they were typed in.
   - `--private-dir PATH`: a relative value resolves against the current directory. An empty or whitespace-only value is a bad argument.
   - No other option (argparse's own `-h` stays).
3. **Private folder.** With `--private-dir`, `load_settings()` is not called. Without it, the folder is `load_settings().private_dir`. Only `__main__` uses `miles.config`.
4. **Private folder safety check**, done before anything is read or written. The folder is resolved to an absolute path. If it is the repo root (`find_repo_root()`) or inside it, its path below the repo root must have a folder named exactly `private` in it (the same thing `.gitignore`'s `private/` line matches). Otherwise the command stops with exit code 2 and one line on stderr. A folder outside the repo is accepted.
5. **Fixed folders.** Under the private folder: input `notes`, `reminders`, `sheets`; output `staging/notes.json`, `staging/reminders.json`, `staging/checklist.json`.
6. **Per-source run.** For each requested source: call its importer with the input folder, then `write_staging` with the output file. The result is one of:
   - staged: the file was `written` or is `unchanged`;
   - failed: its existing staging file is untouched and the remaining sources still run.
7. **Failures** (each a one-line `FAILED` summary line, no traceback):
   - `SourceFailed` from the importer: its `reason`;
   - `OSError` from the importer: `cannot read input files (<exception class name>)`;
   - the checklist document has no courses: `checklist has no courses`, and nothing is written;
   - `OSError` from `write_staging`: `cannot write staging file (<exception class name>)`;
   - any other `Exception` from the importer or the writer: `unexpected error (<exception class name>)`.
   The exception's own message is never printed, because it can hold an input file name or text from an export.
8. **Summary** on stdout, one line per requested source, each followed by its warning counts:

   ```
   notes: 10 files, 10 records, 0 skipped, 1 warning -> C:\example\private\staging\notes.json (written)
     encoding_repaired: 1
   reminders: FAILED no input files in C:\example\private\reminders
   checklist: 1 file, 2 courses, 16 items, 0 skipped, 1 warning -> C:\example\private\staging\checklist.json (unchanged)
     suspect_date_columns: 5 columns
   ```

   - Notes and reminders: `files` is records plus skipped. `warnings` is the number of warning entries.
   - Checklist: always `1 file`; `courses` counts courses that have a code; `items` counts every item, including the general items that belong to no course.
   - A noun loses its `s` when its count is 1 (`1 file`, `1 record`, `1 warning`). `skipped` never changes.
   - Warning lines are indented two spaces, one per code, sorted by code, each with the number of warnings carrying that code. The exception is `suspect_date_columns`: it shows the number of columns, taken from the warning's `detail`, as `N columns`.
   - A failed source prints `<name>: FAILED <reason> in <folder>`. The folder is the source's input folder, or the staging folder for a write failure.
   - Every printed line is ASCII. Paths are printed in full; a non-ASCII character in a path is written as a backslash escape.
   - Nothing else is printed: no title, body text, list name, tag, course code, label, warning `detail` text or input file name.
9. **Exit codes.**
   - 0: every requested source was staged and no file was skipped. Warnings don't change it.
   - 1: a source failed, or a staged document lists a skipped file (including on an `unchanged` re-run).
   - 2: bad arguments, the private folder safety check failed, or settings failed validation. Nothing was read or written.
10. **Exit-2 messages** go to stderr.
    - Settings: `pydantic.ValidationError` is caught and one line is printed, naming the settings but not their values: `error: invalid setting MILES_PORT (check the environment and .env)`. `RuntimeError` from `find_repo_root()` is caught and printed the same way with its own text.
    - Safety check: `error: private folder <path> is inside the repository but not under a folder named "private"; nothing was read or written`.
    - Bad arguments: argparse's standard usage and error text.
11. **Synthetic-export builder script.** `tests/build_synthetic_exports.py`, run as `uv run python tests/build_synthetic_exports.py <folder>`:
    - `build_exports(private_dir: Path) -> None` writes a full set: `notes/` (via `write_sample_notes`), `reminders/` (a small fixed set defined in this file, written with `write_reminders`) and `sheets/` (via `write_checklists`). Importing the full set gives no skipped file and no failed source, so the command exits 0.
    - `main(argv) -> int` takes one required folder. It refuses, with exit code 2 and one line, a folder inside this repo checkout, and a folder that already holds `notes`, `reminders` or `sheets`. It prints one ASCII line naming the folder it wrote.
    - The reminders set has two lists whose files are interleaved, a list named `Recurring`, a parent with a child, tags on several lines and notes on several lines.
12. **Guard test.** `tests/test_extract_guard.py` also requires `__main__.py` to be among the scanned files, so the entry-point branch of the guard is really exercised. No rule is loosened.
13. **`miles` script follow-up.** At Execute time, check whether `[project.scripts]` exists in `pyproject.toml` on `origin/main`. As of this plan it doesn't (#26 is open), so no entry is needed. If it has appeared, the Finish stage adds a `docs/TODO.md` entry: add a `miles` subcommand that calls `miles.extract.__main__.main`.

### Non-functional

1. **Privacy.** Console output holds counts, warning codes, fixed reason texts, exception class names and folder or staging paths only. Tests, the builder and manual rows use invented data in temporary folders. No test or script reads, lists or writes the real `private/`.
2. **Safe writes.** A source that fails leaves its staging file byte-identical. `write_staging` already replaces the file in one step; the command adds no writing of its own.
3. **Deterministic.** No AI call, no network. The summary for the same input is the same apart from `written` or `unchanged`.
4. **Windows and Linux.** Output is ASCII, so the console's code page doesn't matter (hazard 9). Paths are compared after `Path.resolve()`.
5. **Fast manual step (rule 7).** The owner's run is one command with no arguments. There is no UI, so shortcuts and the action registry don't apply.
6. **No new dependency.** `pyproject.toml` and `uv.lock` are untouched. No `[project.scripts]`, no `src/miles/cli.py`.
7. **Quality gate.** `npm run check` passes on Windows and in CI.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/extract/__main__.py` | New. The command |
| `tests/build_synthetic_exports.py` | New. Builder function and script |
| `tests/test_extract_command.py` | New. Tests for the command and the builder |
| `tests/test_extract_guard.py` | Require `__main__.py` in the scanned set |

Not changed: the importers, `staging.py`, `text.py`, `config.py`, `tests/conftest.py`, `tests/synthetic_exports/`, `pyproject.toml`, `uv.lock`, `.env.example`.

### `__main__.py`

Public names, as a sketch:

```python
def main(argv: Sequence[str] | None = None) -> int: ...


def check_private_dir(private_dir: Path, repo_root: Path) -> str | None: ...
```

- `check_private_dir` is pure (no disk access beyond what the caller resolved). It returns `None` when the folder is acceptable, otherwise the reason text. Being pure, it is tested with made-up roots under `tmp_path`.
- A small table of the three sources: name, input folder name, staging file name, importer. Tests need to swap an importer or the writer for one that raises, so the table must be looked up in a way `monkeypatch` can reach (for example a module-level tuple the tests replace, or entries that call the module attribute at run time). The executor picks one.
- Order inside `main`: parse arguments, work out the private folder (settings only when `--private-dir` is absent), resolve it, run the safety check, then run each source and print its lines as it finishes, then return the exit code.
- All printing goes through one helper that turns non-ASCII characters into backslash escapes (`text.encode("ascii", "backslashreplace").decode("ascii")`).
- Argument parsing uses `argparse` with `prog="python -m miles.extract"`. `SystemExit` raised by argparse is caught and its code returned. Check the no-argument case on Python 3.15: if `choices` together with `nargs="*"` rejects an empty list, validate the names by hand with `parser.error`.
- The setting name in the validation message comes from the error's `loc`, upper-cased with the `MILES_` prefix. Several bad settings are joined with `, `.

### Key decisions

- **Refuse an unignored private folder, by name rule.** This closes hazard 33 and both carry-over comments on the issue. An empty `MILES_PRIVATE_DIR=` resolves to the repo root, which the rule refuses, so it needs no special case. `MILES_PRIVATE_DIR=~/exports` resolves to a folder named `~` inside the repo and is refused the same way.
  - Rejected: asking `git check-ignore`. It needs git on the path and a subprocess, and fails outside a git checkout. A test pins the `private/` line in `.gitignore` instead, so the name rule can't drift from it unnoticed.
  - Rejected: tightening the `Settings` validator in `config.py`. It would also change `db_path` handling, which belongs to #26, and the scope says only `__main__` deals with this.
  - Rejected: only warning. A warning doesn't stop personal files from showing up as untracked in a public repo.
- **`--private-dir` skips `load_settings()`.** The issue says the setting is used "without the option". It also means an unrelated bad setting such as `MILES_PORT=abc` can't block a run that doesn't need settings, and a subprocess test never reads a `.env`.
- **The blank-checklist rule lives in the command, not the importer.** The issue forbids changes to parsing rules. The command refuses to write a checklist document with no courses.
- **Unexpected exceptions are caught per source.** A traceback can carry export text (a pydantic error prints the offending value), and one source's bug shouldn't stop the others. Only the exception's class name is shown. `KeyboardInterrupt` is not caught.
- **A source with every file skipped is still written.** O7 says skipped files are listed in staging, and the staging file is the only place their names appear. The exit code is 1.
- **Checklist counts are courses with a code, and items.** Those are the numbers the owner compares with the sheet (see the `docs/TODO.md` entry from PR #67).

### Tests (`tests/test_extract_command.py`)

All run `main([...])` in-process with exports built under `tmp_path`, always passing a list (never `None`). Expected paths use `tmp_path.resolve()`.

| Observable | Test |
|---|---|
| O1, O9 | `main([])` with exports built into `tmp_path / "private"` (where `conftest.py` points `MILES_PRIVATE_DIR`): exit 0, three staging files, `staging/` created. Every folder handed to an importer and every path handed to `write_staging` is under `tmp_path` |
| O2 | Named sources, alone and combined, duplicated and in reverse order: only those are run, the other staging files keep their bytes and modification time |
| O3 | `--private-dir` with an absolute path, and with a relative path after `monkeypatch.chdir`: that folder is used, and `load_settings` is not called |
| O4 | Second run: exit 0, every staging file byte-identical, every line says `unchanged` |
| O5 | Remove one note file and one reminder file, re-run: their ids are gone from staging |
| O6 | Missing folder, and folder with no matching file, per source: one `FAILED` line with the folder, old staging bytes kept, other sources staged, exit 1. All three failing: nothing created, exit 1 |
| O7 | One note without a title line and one reminder with a bad layout: listed under `skipped`, the rest staged, exit 1, also on the `unchanged` re-run |
| O8 | Output of a normal run, a run with skipped files and a run with failures is ASCII and contains none of the fixture's strings: a hard-coded list (`Example note`, `Example list`, `exampletag`, `ABCD123`, `NotesExport`, `RemindersExport`, `Example checklist`) plus every title, body line, list name, tag, course code, label and file name collected from the built exports and staging (strings of four or more characters) |
| Summary | Exact lines for the full synthetic set; singular and plural nouns; warning codes sorted; `suspect_date_columns: 5 columns` from `suspect_rows()` |
| Failures | Importer raising `PermissionError`; `write_staging` raising `PermissionError` with old staging kept; importer raising `ValueError`; a staging path that is a folder. Each: one `FAILED` line with the class name and no message text, other sources run, exit 1 |
| Blank checklist | Latest CSV holding only spaces or a line break, with good staging already present: `FAILED checklist has no courses`, staging bytes kept, exit 1 |
| Exit 2 | Unknown source, unknown option, empty `--private-dir`; `MILES_PORT=abc` without `--private-dir` gives one stderr line with `MILES_PORT` and not `abc`, no traceback; the same environment with `--private-dir` runs normally |
| Safety check | `check_private_dir` with made-up roots: the root itself, `data/exports`, `~/exports` and `privateer/x` refused; `private`, `private/2031-01-example` and `sub/private/x` accepted; a folder outside accepted. `main` with `find_repo_root` patched to a made-up root: empty `MILES_PRIVATE_DIR=` and `--private-dir` inside the root give exit 2 and create nothing. `.gitignore` holds the line `private/` |
| Module entry | One subprocess run of `sys.executable -m miles.extract --private-dir <tmp>`: exit 0 and stdout bytes decode as ASCII |
| Builder | `build_exports` output imports with no skipped file; the script refuses a folder inside the repo and a folder that already has `notes`; it never needs a default folder |

Tests that exercise a refusal never use the real repo root's folders as a target: they patch `find_repo_root` in `miles.extract.__main__` to a folder under `tmp_path`.

### `docs/TODO.md` entries that mention #59

| Entry | Outcome |
|---|---|
| `OSError` from `write_staging` (PR #63) | Handled: the source fails with one line, old staging kept, others run. Entry removed |
| `OSError` from `import_notes` and `import_reminders` (PR #66, #65) | Handled, for the checklist too. The importers still stop at the first unreadable file, so that source fails as a whole. Entry removed |
| Empty `MILES_PRIVATE_DIR=` resolves to the repo root (PR #35, #62) | Handled in the command by the safety check (exit 2 before any read or write). The entry is reworded: the `MILES_DB_PATH` half stays open for #26, and it notes that `Settings` itself still accepts the value, so any later reader of `private_dir` needs the same check |
| `MILES_PRIVATE_DIR` inside the repo but outside `private/`, and `~` not expanded (PR #62) | Handled in the command by the same check, for the setting and for `--private-dir`. `~` is still not expanded; inside the repo it is refused, elsewhere the sources fail as "input folder not found". Entry reworded like the one above |
| A blank checklist file overwriting good staging (PR #67) | Handled: a checklist with no courses is never written. Entry removed |
| Calling `import_checklist` (PR #67) | Handled as described there. Entry removed |
| Show the `suspect_date_columns` count (PR #75) | Handled: shown as `N columns`. Entry removed |
| Check the package against the real exports (PR #63) | Stays open. Only the owner can run against the real folder. The summary's warning counts are what to look at |
| Confirm what `✓` and `◦` mean (PR #66) | Stays open, for the owner's first run |
| Compare the checklist staging with the real sheet (PR #67) | Stays open, for the owner's first run. The course and item counts in the summary help |
| Check the Reminders importer at the first real import (PR #65) | Stays open, for the owner's first run |
| Owner to review the checklist format assumptions before #59 builds on them (PR #67) | Stays open. The command doesn't depend on any of them, so it doesn't make them harder to change |

### Finish-stage doc work (not committed by Execute)

- `docs/extract-package.md`: a section on the command (arguments, the private folder safety check, per-source failures, summary format including the checklist counts and `suspect_date_columns`, exit codes), the builder script, and an update to "Known limits" (an open staging file now shows as a failed source).
- `docs/TODO.md`: the removals and rewording in the table above, plus new entries: the safety check lives only in the command; a source whose files are all skipped overwrites staging with no records; unexpected errors show only a class name. Add the `miles` subcommand entry if requirement 13 applies.
- README "Backend conventions": one line on `python -m miles.extract` and that only it resolves `private_dir`.
- `docs/setup/data-export.md` and the numbered manual-testing section in `docs/TESTING_AND_EVALUATION.md` belong to #60. Suggested `cli` rows for this PR's summary, all against a temporary folder made by the builder with `--private-dir`: full run; second run (`unchanged`); one named source; a removed input folder; an added unparseable file; `--private-dir` pointing at a non-ignored folder inside the checkout (exit 2, nothing created); a staging file held open in another program on Windows (`human`).

## Acceptance criteria

- [ ] O1 to O3: a no-argument run, a run with named sources (other staging files untouched) and `--private-dir` work as described.
- [ ] O4: a second run leaves every staging file byte-identical and reports `unchanged`.
- [ ] O5: after an input file is removed, its record is gone.
- [ ] O6: a missing or empty input folder gives a one-line failure, old staging kept, other sources run, exit 1.
- [ ] O7: an unparseable file is listed under `skipped`, the rest are staged, exit 1.
- [ ] O8: the output is ASCII and holds no title, body text, list name, tag, course code or input file name from the fixtures.
- [ ] O9: a no-argument run inside a test reads and writes only under `tmp_path`.
- [ ] Exit code 2 with a one-line message and no traceback for invalid settings; exit code 2 for bad arguments.
- [ ] A private folder that is the repo root, or inside the repo and not under a `private` folder, is refused with exit code 2 before anything is read or written. This covers an empty `MILES_PRIVATE_DIR=`.
- [ ] `OSError` while reading or writing fails only that source, with its staging file unchanged.
- [ ] A checklist with no courses is not written.
- [ ] The summary shows the checklist's course and item counts and the number of suspect date columns.
- [ ] `uv run python tests/build_synthetic_exports.py <folder>` writes a full set that the command imports with exit code 0, and refuses a folder inside the checkout.
- [ ] Only `__main__` uses `miles.config`; the guard test scans `__main__.py` and passes.
- [ ] `pyproject.toml`, `uv.lock` and the importers' parsing rules are unchanged.
- [ ] Tests written and passing; `npm run check` passes on Windows; CI green.
- [ ] Permanent documentation updated at the Finish stage as listed above.

## Design notes

**Line shapes.**

```
<name>: <n> file(s), <n> record(s), <n> skipped, <n> warning(s) -> <staging file> (written|unchanged)
checklist: 1 file, <n> course(s), <n> item(s), <n> skipped, <n> warning(s) -> <staging file> (written|unchanged)
  <warning code>: <n>
  suspect_date_columns: <n> columns
<name>: FAILED <reason> in <folder>
```

**Edge cases.**

- The private folder doesn't exist: every source fails with "input folder not found", nothing is created, exit 1.
- `staging` exists as a file, or the staging file is open in another program on Windows: the write fails, that source is `FAILED`, the others run.
- A `suspect_date_columns` warning whose `detail` isn't a whole number (not possible with the current importer): the line falls back to the number of warnings, without `columns`.
- `skipped` is always 0 for the checklist. It is printed anyway so the three lines read alike.
- A re-run whose staging is `unchanged` but lists skipped files still exits 1.
- `Path.resolve()` follows links, so a link inside the repo that points outside is judged by its target.
- `python -m miles.extract -h` prints argparse's help and returns 0.

**Known limits, to record at Finish.**

- The safety check knows only this checkout. From a worktree, a `--private-dir` inside another checkout of the repo is not recognised as "inside the repository".
- The rule requires the exact name `private`. On Windows, git would also ignore `Private`, but the command refuses it.
- `~` is not expanded by the command.

**Assumptions.** Marked **[visible]** when they change what the owner sees or runs, **[data]** when they change what is stored.

- ASSUMED: a private folder that is the repo root, or inside the repo and not under a folder named `private`, is refused with exit code 2, for both the setting and `--private-dir` (because the repo is public and staging files there would be untracked personal files; refusing is the safest reading of the two carry-over comments). **[visible]**
- ASSUMED: the check is a name rule matching `.gitignore`'s `private/` line, pinned by a test, not a call to git (because it needs no subprocess and works without git).
- ASSUMED: `config.py` is not changed; `Settings` still accepts an empty or in-repo `private_dir` (because the validator change touches `db_path` and belongs with #26's startup errors).
- ASSUMED: with `--private-dir`, `load_settings()` is not called, so invalid settings don't stop that run (because the issue says the setting is used "without the option"). **[visible]**
- ASSUMED: an empty `--private-dir` value is a bad argument (because it would silently mean the current directory). **[visible]**
- ASSUMED: `~` is not expanded (because nothing asks for it and shells usually expand it first).
- ASSUMED: sources run in the fixed order notes, reminders, checklist, and a repeated name runs once (because the order typed carries no meaning). **[visible]**
- ASSUMED: bad arguments print argparse's standard usage and error lines; the one-line rule is applied to settings and safety-check errors (because the scope ties "one-line message, no traceback" to settings, and rewriting argparse's messages adds code for no stated need). **[visible]**
- ASSUMED: the settings error names the setting but not its value (because a value could be personal or a secret). **[visible]**
- ASSUMED: the summary goes to stdout and exit-2 messages to stderr. **[visible]**
- ASSUMED: for notes and reminders, `files` is records plus skipped (because every file gives exactly one or the other). **[visible]**
- ASSUMED: the checklist line shows `1 file`, the number of courses with a code, and the number of items including general items (because the checklist has no `records` and these are the numbers the owner compares with the sheet). **[visible]**
- ASSUMED: warning lines are sorted by code and show the number of warnings, except `suspect_date_columns`, which shows the number of columns from its `detail` (because the TODO entry expects to read 5 for the real sheet, and one warning carries that count). **[visible]**
- ASSUMED: non-ASCII characters in a printed path are written as backslash escapes (because O8 requires ASCII and the path can't be left out). **[visible]**
- ASSUMED: `OSError` and any other unexpected exception fail only that source and show the exception's class name, never its message or a traceback (because both can hold file names or export text). **[visible]**
- ASSUMED: a checklist document with no courses fails the source and is not written; the check is in the command, not the importer (because the issue forbids parsing-rule changes and the TODO entry allows either fix). **[visible]** **[data]**
- ASSUMED: a notes or reminders run in which every file is skipped still writes staging and exits 1 (because O7 says skipped files are listed in staging, the only place their names appear). **[data]**
- ASSUMED: a skipped file makes the exit code 1 on every run, including an `unchanged` one (because the lost file is still lost). **[visible]**
- ASSUMED: the builder is `tests/build_synthetic_exports.py`, run by path, and not a `__main__` inside `tests/synthetic_exports/` (because running by path puts `tests/` on the import path with no configuration, and the package's `__init__.py` is not to be edited).
- ASSUMED: the builder refuses a folder inside the checkout and a folder that already holds `notes`, `reminders` or `sheets` (because it must never write into, or mix with, a real private folder). **[visible]**
- ASSUMED: no `docs/TODO.md` entry for a `miles` subcommand is needed now (because #26 is still open and `[project.scripts]` doesn't exist); Execute re-checks.
- ASSUMED: this task adds no numbered section to `docs/TESTING_AND_EVALUATION.md`; its manual rows live in the PR summary and #60 writes the permanent section (because the issue gives that section to T8).

## Open Questions

None blocking. For the owner to confirm at review:

1. Is refusing (exit code 2) the right response to a private folder inside the repo but outside `private/`, or should some other in-repo folder be allowed?
2. Is `1 file, N courses, N items` the right summary for the checklist, with the general items counted as items but not as a course?
