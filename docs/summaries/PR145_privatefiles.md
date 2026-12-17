# PR #145 summary: move the private folder check and atomic write into `miles.privatefiles`

Issue #110, task T2 of epic #3 (ML-02 systems framework). Plan: `plan/issue-110-privatefiles.md`. Branch `feat/issue-110-privatefiles`. Review: two rounds. Round 1 was approved and Verify passed 5 of 5, but the thorough review declined because `docs/TODO.md` conflicted with `main` and the new head had no CI run. The revision merged `origin/main` and resolved that one conflict; round 2 was approved. Head `3c6c87a`, CI green, mergeable.

## 1. Criticality
Criticality: med

- Technical risk: med. The code is a word-for-word move of two helpers that already ran on the owner's real exports, the extract tests pass unedited, and reverting the PR would put everything back exactly, so no lasting damage is possible. It is med, not low, for three reasons. First, one acceptance criterion, "on Windows, writing to a file another program holds open fails safely", has no automated test (CI is Linux only) and rests on manual row 2. Verify ran it on Windows and it passed on commit `24d0175`; it has to be run again on the current head. Second, the new module is a shared utility that the later systems export (T24) will build on. Third, a second review round was needed, though only to merge `main` and resolve a `docs/TODO.md` conflict; no code under this PR changed.
- Design decisions: low. Nothing users experience changes (§3). The import command behaves, prints and refuses exactly as before.
- Considered higher: high, for privacy, because `check_private_dir` is the guard that keeps personal files out of the public repo. It doesn't apply: the function body is unchanged byte for byte, the existing extract tests that pin its exact message and its refusal cases pass without edits, and new tests pin it again in its new home. If it were somehow wrong, reverting the PR would fully restore the old guard.
- Criteria resting only on testing-table rows: rows 1 and 2 (the Windows criterion; row 2 is the only check of the open-file case anywhere, row 1 repeats on Windows what Linux CI already tests).

## 2. What was built vs. what was planned

### 2.1 The problem

The systems export (T24, later in this epic) has to do two things the one-off import command already does well: refuse a private folder that git wouldn't ignore, and write files so that a crash never leaves a half-written file. Both pieces lived inside `miles.extract`, the one-off import package that the app itself never imports. T24 couldn't reuse them without pulling in every importer, and the scope forbids the app layers from importing `miles.extract`.

### 2.2 What shipped

A new module, `src/miles/privatefiles.py`, now holds both helpers, with nothing in it that looks up settings or the repo root; callers hand it paths.

- **The private folder check** (`check_private_dir`) answers "is it safe to put personal files in this folder?". A folder outside the repo is fine. A folder inside the repo is fine only if it sits in or under a folder named exactly `private`, the name `.gitignore` covers. Otherwise it returns the same refusal message as before ("... is inside the repository but not under a folder named "private"; nothing was read or written"). It recognises the repo on disk rather than by comparing path text, because Windows has several spellings of one path, and a failed comparison raises rather than counting as safe. This was cut from `miles.extract.__main__` and pasted unchanged, together with the `IGNORED_FOLDER = "private"` constant it uses.
- **The atomic write** (`write_bytes_atomic`) takes a target file and raw bytes. If the file already holds exactly those bytes it does nothing and says `"unchanged"`. Otherwise it creates the folder if needed, writes a temporary file beside the target, forces it to disk, swaps it in with one rename and says `"written"`. If anything fails, even Ctrl+C, the temporary file is removed and the old file is left as it was. This is the body of the old `write_staging`, changed only so it takes bytes instead of a staging document. The `WriteResult` type (`"written"` or `"unchanged"`) moved with it.

The old names keep working. `write_staging` in `miles.extract.staging` is now one line: turn the document into JSON bytes and hand them to `write_bytes_atomic`. `check_private_dir`, `IGNORED_FOLDER` and `WriteResult` are re-exported from their old modules, and a test confirms they are the very same objects. `miles.extract.__main__` keeps an `import os` it no longer uses, with a comment, because two existing tests patch `os.path.samefile` through it and those tests were not allowed to change.

### 2.3 Tests added

- `tests/test_privatefiles.py` tests both helpers directly against temporary folders with invented bytes: first write creates the folder, an identical write changes nothing (not even the file time), a changed write replaces the content, a failed rename or a failed flush to disk keeps the old file and leaves no temporary file, a failed first write leaves the folder empty, and bytes such as Windows line endings and non-ASCII text come back exactly. For the folder check: the repo root, an unignored subfolder and a `privateer` folder are refused; `private`, a nested `private` and a folder outside the repo are accepted; a `private` folder *above* the repo doesn't count; a missing repo root and a failed comparison both raise.
- `tests/test_privatefiles_imports.py` is a guard: `miles.privatefiles` may import nothing from `miles` except, at most, `miles.config`, and its source may not mention `load_settings` or `find_repo_root`. This keeps it safe for any layer to import.

### 2.4 Divergence from the plan

None found. Every file in the plan's table changed as described, and nothing outside it did. `tests/test_extract_*.py`, `tests/synthetic_exports/`, `tests/conftest.py`, `pyproject.toml`, `uv.lock`, `frontend/package-lock.json` and `docs/TESTING_AND_EVALUATION.md` are untouched. The planned self-check of the guard predicate also includes `miles.config.Settings` as a non-offender, a small addition within the plan's intent.

### 2.5 Revision since the first summary

The only change since round 1 is a merge of `origin/main` (commit `3c6c87a`). It brought in PR #143 (the `miles.ai` package and its pricing rules, with edits to `miles.config`, `README.md`, `docs/architecture.md`, `docs/TODO.md` and several tests). The one conflict was in `docs/TODO.md`: both sides edited the follow-up list, and the resolution keeps `main`'s entries and this PR's rewording of the "`Settings` accepts an unsafe `MILES_PRIVATE_DIR`" entry. `src/miles/privatefiles.py`, `src/miles/extract/` and the two new test files are byte for byte what Verify tested. Compared with `main`, the PR still changes exactly the files listed in the plan, plus the plan and this summary.

## 3. Design decisions

None. Nothing users see or do changes; this is plumbing so that T24 can reuse two existing helpers.

## 4. Technical notes

### 4.1 Layering

`miles.privatefiles` sits directly above `miles.config` (and today imports nothing from `miles` at all). `miles.extract` now imports it, and T24's `miles.systems` will too. `tests/test_extract_guard.py` still passes because it forbids only `miles.db` and (outside `__main__`) `miles.config`.

### 4.2 Why the old tests still pass unedited

The helpers call `os.replace`, `os.fsync` and `os.path.samefile` as attributes of the shared `os` module, never through `from os import ...`. The existing tests patch those attributes on the shared module, so the patches still reach the moved code. If someone later "tidies" the imports to `from os import replace`, the failure tests in both test files would stop failing the write and would start failing.

### 4.3 Planner assumptions (all with no user-visible change)

- `write_bytes_atomic` creates the parent folder, as `write_staging` did. T24 must therefore check the resolved exports folder before it writes, not rely on the helper refusing a missing folder.
- `IGNORED_FOLDER` and `WriteResult` moved with the helpers and are re-exported from their old modules.
- The module imports nothing from `miles` and never calls `load_settings()` or `find_repo_root()`; the guard test pins both.
- `import os` is kept in `extract/__main__.py` as an explicit re-export, for the existing test patches.
- `check_private_dir` keeps its exact message, including "nothing was read or written" and the folder path. T24 must not put that message in an API answer (the scope asks for a 409 `private_dir_unsafe` with no path); it should map a refusal to its own message.
- The guard is a new test file and `tests/conftest.py` is unedited, to avoid conflicts with the PRs that were open then (#126, #141 and #143; #141 and #143 have since merged, #126 is still open).
- The doc edits are one sentence each, and `docs/TESTING_AND_EVALUATION.md` is not edited.
- The desktop window is still not changed to call `check_private_dir`; the `docs/TODO.md` follow-up stays open and is reworded.

### 4.4 Risks, in terms of what the owner would experience

- **Windows open-file behaviour.** If the import command writes a staging file while another program (an editor, antivirus) holds it open, Windows refuses the rename. Expected: the command reports the failure, the old staging file is intact and no `.tmp` file is left. The code path is unchanged, but only manual row 2 checks it on Windows. If it were wrong, the owner could find a stray `notes.json.<random>.tmp` in the private staging folder; reverting would fix it.
- **Merge order with #126.** #141 and #143 have merged and their changes are already merged into this branch. #126 is still open and also edits `README.md` and `docs/TODO.md`. The edits here touch different lines, but whichever of the two merges second may need a hand merge of those docs, as happened in this revision. No source-file overlap.
- **The unsafe `MILES_PRIVATE_DIR` gap is still open.** The check is now shareable, but `Settings` still accepts an unsafe value and the desktop window still writes `<private_dir>/webview` without checking. This PR doesn't widen or narrow that gap.

## 5. Check before deciding to merge

- Rows 1 to 5 of §7 passed in Verify on `24d0175`, before the merge of `main`. They are reset to `pending` for the current head. The merge didn't touch the code they test, but it did change `miles.config`, which the import command in row 4 loads, so a rerun is cheap insurance. Row 2 matters most: it is the only check of the Windows open-file case.
- Optionally glance at the resolved `docs/TODO.md` entry (§6) to confirm the follow-up still says what you want: "call `miles.privatefiles.check_private_dir` before the window starts".

## 6. Proposed doc changes

The branch already updates the permanent docs the plan named, so Finish & Cleanup has little left:

- `README.md` "Backend conventions": one sentence added to the "Extract package" bullet saying any code that reads or writes under `private_dir` calls `miles.privatefiles.check_private_dir` first and writes with `write_bytes_atomic`. (On the branch.)
- `docs/architecture.md`: a `miles.privatefiles` row in the layer table ("at most `miles.config`; takes explicit paths, so any layer may import it", enforced by `tests/test_privatefiles_imports.py`). (On the branch.)
- `docs/extract-package.md`: notes on the `WriteResult` and `write_staging` rows, the "Folder check" paragraph and the "Writes are skipped" bullet saying where the helpers now live. (On the branch.)
- `docs/TODO.md`: the "`Settings` accepts an unsafe `MILES_PRIVATE_DIR`" entry reworded; the "share `check_private_dir`" half is done, the "call it before the window starts" half stays open. (On the branch.)
- `docs/TESTING_AND_EVALUATION.md`: no new rows are needed. The behaviours in §7 already have rows (section 5, the two `write_staging` rows; section 16, "A second run changes nothing" and "A folder inside the repo that git doesn't ignore is refused"). Finish should **keep those rows as they are** and, optionally, add rows 3 and 5 below to section 5 as "the new home of the helpers"; they are a cheap direct check that the shared module works on Windows. Suggested section 5 intro addition: "Since PR #145 (#110), the folder check and the atomic write live in `miles.privatefiles`; the extract names call them."

## 7. Manual testing for this branch

Run in **Git Bash on Windows** from the root of the worktree, after `npm run setup` if there is no `.venv`. The app doesn't need to be running. All data is invented and goes into new temporary folders; never point a row at a real `private/` folder. A `VIRTUAL_ENV ... will be ignored` warning from uv doesn't matter. Rows 1, 2 and 4 are existing rows of `docs/TESTING_AND_EVALUATION.md` (sections 5 and 16), rerun because the code under them moved.

For row 4, define these helpers once in the shell (from section 16):

```bash
unset VIRTUAL_ENV
NEW() { D="$(mktemp -d)/exports"; uv run --frozen python tests/build_synthetic_exports.py "$D"; }
RUN() { uv run --frozen python -m miles.extract "$@"; echo "exit $?"; }
```

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Through the old name, the first write creates the folder and file; an identical second write touches nothing; the format is right (existing section 5 row) | `uv run python -c "import json, tempfile, pathlib; from miles.extract.staging import *; p = pathlib.Path(tempfile.mkdtemp()) / 'new' / 'notes.json'; d = StagingDocument(source='apple_notes', warnings=[StagingWarning(code='date_unparsed', file='Export ' + chr(0x2043) + '.txt', detail='Created')]); print(write_staging(d, p)); m = p.stat().st_mtime_ns; print(write_staging(d, p), p.stat().st_mtime_ns == m); b = p.read_bytes(); print(list(json.loads(b)), b.count(bytes([13])), b[:1], list(b[-2:]), chr(0x2043).encode() in b); print([x.name for x in p.parent.iterdir()])"` | Four lines: `written`; `unchanged True`; `['schema_version', 'source', 'skipped', 'warnings'] 0 b'{' [125, 10] True`; `['notes.json']` | cli | ✅ auto: `written`; `unchanged True`; `['schema_version', 'source', 'skipped', 'warnings'] 0 b'{' [125, 10] True`; `['notes.json']` |
| 2 | On Windows, writing while another program has the file open fails safely (existing section 5 row; CI can't check this) | `uv run python -c "import atexit, tempfile, pathlib; from miles.extract.staging import *; p = pathlib.Path(tempfile.mkdtemp()) / 'notes.json'; write_staging(StagingDocument(source='apple_notes'), p); old = p.read_bytes(); h = open(p, 'rb'); atexit.register(lambda: print(p.read_bytes() == old, [x.name for x in p.parent.iterdir()])); write_staging(StagingDocument(source='apple_reminders'), p)"` | A traceback ending in a `PermissionError` line, then `True ['notes.json']` (the old content is kept and no temporary file is left). Exit code 1 | cli | ✅ auto: traceback ending `PermissionError: [WinError 5] Access is denied` from `os.replace`, then `True ['notes.json']`, exit 1 |
| 3 | The shared atomic write works directly from its new home, including Windows line endings | `uv run python -c "import tempfile, pathlib; from miles.privatefiles import write_bytes_atomic as w; p = pathlib.Path(tempfile.mkdtemp()) / 'sub' / 'example.bin'; print(w(p, b'a\r\nb\n')); print(w(p, b'a\r\nb\n')); print(w(p, b'two\n')); print(p.read_bytes(), [x.name for x in p.parent.iterdir()])"` | Four lines: `written`; `unchanged`; `written`; `b'two\n' ['example.bin']` | cli | ✅ auto: `written`; `unchanged`; `written`; `b'two\n' ['example.bin']` |
| 4 | The import command still refuses a folder inside the repo that git doesn't ignore, with the same message, and creates nothing (existing section 16 row) | Define the helpers above, then `for P in . data/exports; do RUN --private-dir "$P"; done; ls -d staging data; git status --short; echo done` | Twice `error: private folder <path> is inside the repository but not under a folder named "private"; nothing was read or written` and `exit 2`, where `<path>` is the worktree's Windows path and then that path followed by `\data\exports`. Then two `No such file or directory` errors, for `staging` and `data`. `git status` lists nothing, or only this summary file if Verify has edited it. Then `done` | cli | ✅ auto: both refusals with exact message (worktree path, then `...\data\exports`), `exit 2` twice; `staging` and `data` not found; `git status` empty; `done` |
| 5 | The shared folder check accepts a `private` folder inside the repo and a folder outside it, and refuses the repo root | `uv run python -c "import tempfile, pathlib; from miles.privatefiles import check_private_dir as c; t = pathlib.Path(tempfile.mkdtemp()).resolve(); r = t / 'repo'; r.mkdir(); print(c(r / 'private' / 'x', r)); print(c(t / 'elsewhere', r)); print(c(r, r) is not None)"` | Three lines: `None`; `None`; `True` | cli | ✅ auto: `None`; `None`; `True` |

### Verification run
- Commit: e82a9eb (summary commit on top of `3c6c87a`) · Date: 2026-12-17 · Result: PASS
- ✅ 5 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- All rows run in Git Bash on Windows 11 from the worktree root, using temporary folders only. Row 2 confirmed on Windows on the current head.

## 8. Ready to merge? / Suggested further changes?

Ready to merge once Verify confirms rows 1 to 5 again on head `3c6c87a`, row 2 in particular on Windows. They all passed on `24d0175`, and the revision only merged `main` and resolved a `docs/TODO.md` conflict. The change is a faithful move with unchanged behaviour, the old tests pass unedited, and new tests and a guard pin the new module for T24. No further changes suggested. The optional addition of rows 3 and 5 to `docs/TESTING_AND_EVALUATION.md` section 5 (§6) is for Finish & Cleanup to decide.
