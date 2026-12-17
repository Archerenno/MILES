# Move the private folder check and atomic write into `miles.privatefiles`

Issue #110, task T2 of epic #3 (ML-02 systems framework). Scope: `plan/epics/issue-3-systems-framework/scope.md` §2.4, §3.1 ("Moving the helpers", "Check `main` first"), §6.7 item 42.

Code facts were read from `origin/main` at `57532e7` on 2026-12-17. Nothing under `private/` or `.env` was read. Every example value is invented.

## Problem statement

The systems export (T24) must check that the private folder is safe and must write files atomically. Both pieces exist, but inside `miles.extract`, a one-off import package that the app doesn't import:

- `check_private_dir` is in `src/miles/extract/__main__.py`.
- The atomic write is the body of `write_staging` in `src/miles/extract/staging.py`, and it accepts only a `StagingDocument`.

This task moves both to a new module, `src/miles/privatefiles.py`, that any layer above `miles.config` can import. Nothing changes in behaviour. `miles.extract` ran on the owner's real exports and is well tested, so its tests are the safety net: they must pass without being edited.

**Checked on `main` first (scope §3.1).** Neither helper has been moved. `origin/main` has no `miles.privatefiles`, and no open PR (#126, #141, #143, #144, #74) adds one, moves `check_private_dir`, or adds another `os.replace` writer.

## Requirements

### Functional

1. A new module `src/miles/privatefiles.py` exists with these public names:
   - `IGNORED_FOLDER = "private"`
   - `WriteResult = Literal["written", "unchanged"]`
   - `check_private_dir(private_dir: Path, repo_root: Path) -> str | None`
   - `write_bytes_atomic(path: Path, data: bytes) -> WriteResult`
2. `check_private_dir` is the current function moved as it is: same signature, same docstring content, same returned text, same `OSError` and `FileNotFoundError` behaviour, and it still calls `os.path.samefile` through the `os` module.
3. `write_bytes_atomic` is the current write logic of `write_staging` moved as it is, taking bytes in place of a document:
   - creates the parent folder if needed (`parents=True, exist_ok=True`);
   - returns `"unchanged"` and writes nothing when the file already holds exactly `data`;
   - otherwise writes a temporary file in the same folder (name `<target name>.<random>.tmp`), flushes, calls `os.fsync`, then `os.replace`;
   - on any failure removes the temporary file, leaves the old file intact and re-raises;
   - returns `"written"`.
4. `miles.extract` keeps every current name, with the same behaviour:
   - `miles.extract.staging.write_staging(document, path)` becomes a thin caller: `return write_bytes_atomic(path, to_json_bytes(document))`.
   - `miles.extract.staging.WriteResult` stays importable (re-exported from `miles.privatefiles`).
   - `miles.extract.__main__.check_private_dir` and `miles.extract.__main__.IGNORED_FOLDER` stay importable (re-exported), and `main` calls the same function as before.
   - `miles.extract.__main__` still has an `os` attribute, because two existing tests patch `command.os.path.samefile`.
5. `miles.privatefiles` imports nothing from `miles` except, at most, `miles.config`. It never calls `load_settings()` or `find_repo_root()`: callers pass paths.
6. Not built here: any export or import code, the exports folder, any route, `SettingsDep`, or a call to `check_private_dir` from the desktop window (T24 to T26 and the `docs/TODO.md` follow-up).

### Non-functional

- **No behaviour change.** No file under `tests/test_extract_*.py` or `tests/synthetic_exports/` is edited. The diff must show that.
- **Privacy (hard rule 1).** Tests write only under `tmp_path` and use invented values. Nothing opens `private/` or `.env`.
- **No new dependency.** `uv.lock` and `frontend/package-lock.json` stay out of the diff.
- **Windows.** The owner runs MILES on Windows and CI is Linux only. The two existing manual rows for `write_staging` in `docs/TESTING_AND_EVALUATION.md` (first write and unchanged write; a file held open by another program) are run on Windows for this PR and must give the same output as before.
- **Manual steps (hard rule 7).** None are added. No UI, command or setting changes.
- `npm run check` passes.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/privatefiles.py` (new) | Module docstring; `IGNORED_FOLDER`; `WriteResult`; `check_private_dir`; `write_bytes_atomic`. Imports: `contextlib`, `os`, `tempfile`, `pathlib.Path`, `typing.Literal`. |
| `src/miles/extract/staging.py` | `write_staging` becomes the thin caller. `WriteResult` is imported from `miles.privatefiles` in the explicit re-export form (`from miles.privatefiles import WriteResult as WriteResult`). Remove the imports it no longer uses (`contextlib`, `os`, `tempfile`). Keep its docstring's promises; point to `write_bytes_atomic` for the mechanics. |
| `src/miles/extract/__main__.py` | Delete the function body and the constant; import `check_private_dir` and `IGNORED_FOLDER` from `miles.privatefiles` (explicit re-export form for the constant, since `main` no longer uses it). Keep `import os` in the explicit re-export form with a one-line comment naming why (tests patch `command.os.path.samefile`). |
| `tests/test_privatefiles.py` (new) | Direct tests of both helpers (below). |
| `tests/test_privatefiles_imports.py` (new) | Guard test (below). |
| `docs/extract-package.md` | Say where the two helpers now live and that the extract names are thin callers or re-exports. Touch: the `WriteResult` and `write_staging` rows, "Folder check", and the "Writes are skipped if nothing changed" bullet. |
| `docs/TODO.md` | Rewrite the "`Settings` accepts an unsafe `MILES_PRIVATE_DIR`" entry: the check is now shared in `miles.privatefiles`, so the "share `check_private_dir`" half of the follow-up is done. What stays open: `Settings` itself doesn't check, any other reader or writer must call it, and the desktop window still doesn't. Add "(… and PR for #110)" to its sources. |
| `README.md`, "Backend conventions" | One sentence in the "Extract package" bullet or beside the private-folder sentence: code that reads or writes under `private_dir` calls `miles.privatefiles.check_private_dir` first and writes files with `write_bytes_atomic`; the module takes explicit paths. |
| `docs/architecture.md` | One sentence where the layers are listed: `miles.privatefiles` sits directly above `miles.config` and any layer may import it. |

Not touched: `tests/conftest.py`, `tests/test_extract_*.py`, `tests/test_api_imports.py`, `tests/test_db_imports.py`, `tests/test_extract_guard.py`, `docs/TESTING_AND_EVALUATION.md`, `.claude/`.

### Approach

Move, don't rewrite. Cut each body and paste it into the new module, changing only what the new signature forces (`new` becomes `data`; the `to_json_bytes` call stays behind in `write_staging`). The error text of `check_private_dir` keeps its wording, including "nothing was read or written", because an existing test compares it exactly.

Why the existing tests keep passing without edits:

| Existing test hook | Why it still works |
|---|---|
| `monkeypatch.setattr(os, "replace" / "fsync", …)` in `test_extract_staging.py` | It patches the shared `os` module. `write_bytes_atomic` must call `os.replace` and `os.fsync` as attributes of `os`, never through `from os import replace`. |
| `monkeypatch.setattr(command.os.path, "samefile", …)` in `test_extract_command.py` | `command.os` is kept, and `os.path` is the one shared module that `miles.privatefiles` also uses. `check_private_dir` must call `os.path.samefile` as an attribute. |
| `monkeypatch.setattr(command, "write_staging", …)` | `__main__` still imports the name and calls it through its own global. |
| `from miles.extract.__main__ import check_private_dir`, `command.IGNORED_FOLDER` | Both are re-exported. |
| `tests/test_extract_guard.py` | It forbids `miles.db` everywhere and `miles.config` outside `__main__`. `miles.privatefiles` is neither. |
| `tests/test_no_toplevel_webview.py` (imports every module) | The new module imports only the standard library. |

### New tests

`tests/test_privatefiles.py`, all against `tmp_path`, invented bytes such as `b"example one\n"`:

- `write_bytes_atomic`:
  - **written**: a first write into a folder that doesn't exist returns `"written"`, the file holds the bytes, and the folder holds only that file.
  - **unchanged**: a second identical write returns `"unchanged"` with `os.replace` patched to fail the test, and the modification time doesn't move.
  - **changed**: different bytes return `"written"` and replace the content; no temporary file remains.
  - **failed replace** and **failed fsync** (parametrised): the patched function raises `OSError`; it propagates, the old bytes are intact, and the folder holds only the target.
  - **failed first write**: with no old file, a failed replace leaves the folder empty.
  - bytes are written exactly: `b"a\r\nb\n"` and non-ASCII UTF-8 bytes come back identical (no newline translation).
- `check_private_dir`:
  - **unsafe folder**: the repo root itself, and a folder inside the repo not under `private`, each return the exact message.
  - **safe**: under `private` inside the repo, under a nested `private`, and outside the repo return `None`.
  - a folder named `privateer` is refused; a `private` folder *above* the repo doesn't count.
  - a missing repo root raises `FileNotFoundError`; an `OSError` from `os.path.samefile` propagates.
- The re-exports are the same objects: `miles.extract.__main__.check_private_dir is miles.privatefiles.check_private_dir`, and the same for `IGNORED_FOLDER` and `staging.WriteResult`.

`tests/test_privatefiles_imports.py`:

- Uses `imported_names` from `tests/conftest.py` on `src/miles/privatefiles.py`. Every name whose first part is `miles` must be `miles.config` or below it. An empty list of `miles` imports passes.
- A small parametrised self-check of the predicate, as `test_extract_guard.py` does: `miles.db`, `miles.extract.staging`, `miles.api` and `miles.systems` are offenders; `miles.config` and `os.path` are not.
- The source contains neither `load_settings` nor `find_repo_root` (requirement 5).

These duplicate some cases of the extract tests on purpose: the extract tests pin the old names, the new tests pin the new home, and T24 will rely on the new ones.

### Alternatives rejected

- **Leave the helpers and let `miles.systems` import `miles.extract`.** Rejected by the scope: `miles.extract` is a one-off import package outside the app's layer chain, and importing its `__main__` pulls in every importer.
- **Keep the folder creation in `write_staging` and give `write_bytes_atomic` none.** A smaller helper, but it splits logic that is tested as one unit today and forces every later caller to repeat the `mkdir`. See the first ASSUMED line.
- **Move `to_json_bytes` or the staging format too.** Not asked for. The systems export defines its own format in T24.
- **Make `Settings` run the check.** A behaviour change for every entry point, and outside this task.
- **Edit the two extract tests to patch `miles.privatefiles.os` instead.** Forbidden by the issue: the extract tests must pass unchanged.

## Acceptance criteria

- [ ] `src/miles/privatefiles.py` exists with `IGNORED_FOLDER`, `WriteResult`, `check_private_dir` and `write_bytes_atomic` as specified.
- [ ] `git diff origin/main --stat -- tests/test_extract_*.py tests/synthetic_exports tests/conftest.py` is empty, and every existing `tests/test_extract_*.py` test passes.
- [ ] `miles.extract.staging.write_staging`, `miles.extract.staging.WriteResult`, `miles.extract.__main__.check_private_dir` and `miles.extract.__main__.IGNORED_FOLDER` are still importable; the last three are the same objects as in `miles.privatefiles`.
- [ ] New tests cover, directly against `tmp_path`: written, unchanged, a failed replace, a failed fsync, and an unsafe folder (plus the cases listed above).
- [ ] A guard test pins that `miles.privatefiles` imports only `miles.config` from `miles`, and uses neither `load_settings` nor `find_repo_root`.
- [ ] No file is written outside `tmp_path` by any new test; no test reads `private/` or `.env`.
- [ ] `uv.lock`, `frontend/package-lock.json` and `pyproject.toml` are unchanged.
- [ ] On Windows, the two existing `write_staging` rows in `docs/TESTING_AND_EVALUATION.md` (identical second write; file held open) give their documented output.
- [ ] Tests written and passing; `npm run check` passes locally; CI green.
- [ ] Permanent documentation updated: `docs/extract-package.md`, the `docs/TODO.md` entry about other users of `private_dir`, `README.md` "Backend conventions", `docs/architecture.md`.

## Design notes

**Target shape of the module** (signatures and contracts only; bodies are the moved code):

```python
IGNORED_FOLDER = "private"
"""The folder name ``.gitignore`` keeps out of the repo."""

WriteResult = Literal["written", "unchanged"]


def check_private_dir(private_dir: Path, repo_root: Path) -> str | None:
    """Return why ``private_dir`` is unsafe, or ``None`` if it is fine."""


def write_bytes_atomic(path: Path, data: bytes) -> WriteResult:
    """Write ``data`` to the file ``path``, creating its folder if needed."""
```

**Layering after this task:**

```text
miles.config  <-  miles.privatefiles  <-  miles.extract (staging, __main__)
                                      <-  miles.systems (T24, later)
```

**Edge cases that must stay as they are:**

- `check_private_dir` expects a path that is already resolved and doesn't resolve it itself. The folder need not exist. A caller with a possible link (such as `staging`) checks the resolved target too; that stays the caller's job.
- A failed comparison (`OSError` from `samefile`) and a missing repo root must never count as "safe": they raise.
- The `.gitignore` pin (`test_gitignore_covers_the_folder_name_the_check_relies_on`) reads `command.IGNORED_FOLDER`, so the constant must be one object with one value in both modules.
- The cleanup catches `BaseException`, so a `KeyboardInterrupt` during the write also removes the temporary file. Keep that.
- The equality check reads the whole old file. That's fine for the sizes involved and isn't changed.
- On Windows, `os.replace` onto a file that another program holds open raises `PermissionError`; the old file stays and the temporary file is removed. CI can't show this, hence the manual row.
- The returned message of `check_private_dir` contains the folder path. The extract command prints it; T24 must not put it in an API answer (scope §3, "409 `private_dir_unsafe`, with no path in the message"). That's T24's concern, noted here so nobody "fixes" the message in this task.

**Assumptions**

- ASSUMED: `write_bytes_atomic` creates the target's parent folder, as `write_staging` does today (because the issue says to move the write logic with no change in behaviour, and splitting off the `mkdir` would change what the moved unit does; T24 checks the resolved exports folder before it calls the helper).
- ASSUMED: `IGNORED_FOLDER` and `WriteResult` move with the helpers and are re-exported from their old modules (because `check_private_dir` needs the constant, `write_bytes_atomic` needs the type, and existing tests and docs use both old names).
- ASSUMED: `miles.privatefiles` imports nothing from `miles` at all, and the guard allows `miles.config` only as an upper limit (because both helpers take explicit paths; the issue's "importing only `miles.config`" is read as "at most").
- ASSUMED: `miles.privatefiles` never calls `load_settings()` or `find_repo_root()`, and the guard test pins it (because the README says only entry points look up settings, and `miles.extract.staging`, which may not use `miles.config`, now imports this module).
- ASSUMED: `import os` stays in `src/miles/extract/__main__.py` although the module no longer uses it, written as an explicit re-export with a comment (because two existing tests patch `command.os.path.samefile` and may not be edited).
- ASSUMED: `check_private_dir` keeps its exact message, including "nothing was read or written" (because an existing test compares the text, and rewording is a behaviour change; T24 maps a refusal to its own error code and message).
- ASSUMED: the guard lives in a new file, `tests/test_privatefiles_imports.py`, and `tests/conftest.py` isn't edited (because PRs #126, #141 and #143 all edit `conftest.py`, and a new file can't conflict).
- ASSUMED: the guard calls `imported_names` with whatever signature is on `main` when the task is executed (because PR #143 changes it from `imported_names(path)` to `imported_names(path, root)`; if #143 has merged, pass `SRC` as the root).
- ASSUMED: the `README.md`, `docs/architecture.md` and `docs/TODO.md` edits are one sentence or one entry each and are rebased by hand if PR #126, #141 or #143 merges first (because all three edit those files, but none touches the extract bullet, the `miles.extract` sentence or the `MILES_PRIVATE_DIR` entry).
- ASSUMED: `docs/TESTING_AND_EVALUATION.md` isn't edited (because its two `write_staging` rows still describe the same behaviour through the same names, and PRs #126, #141 and #143 each add sections to that file).
- ASSUMED: the desktop window isn't changed to call `check_private_dir` (because the issue limits this task to the move; the `docs/TODO.md` follow-up stays open and is reworded).
- ASSUMED: no open PR from epic #17 or #6 conflicts in source files (because #126, #141 and #143 touch `miles.api`, `miles.db.engine`, `miles.config` and `miles.ai` only, and none touches `src/miles/extract/`).

## Open Questions

None that block the work. Every choice the issue leaves open is recorded above as `ASSUMED:`.
