# PR #444: Read the editable system documents safely

Issue #419, task T2 of epic #146 (system changes by request). Plan: `plan/issue-419-editable-system-documents.md`.

## 1. Criticality
Criticality: med
Rated: b652e4e79614973482529a8687d2e5e257fe5df4

Raised from low to med by the pipeline's floor: two checks in §5 couldn't be made in the cloud (real junctions on Windows, and whether the owner's active document is a link). Both axes below stay low. The thorough review then approved it.

- Technical risk: low. The new code only reads files, and nothing in the app calls it yet, so a mistake in it can't reach the owner today. Reverting the PR would put everything right: no file, database row or setting is written. The one change to code in use moves chat's title rule into a function of its own, with the same result (§4 row 7 compares old and new). The reader is covered by 54 automated tests, and it was approved in one review round.
- Design decisions: low. Nothing the owner sees or does changes (§2.2).
- Considered higher: med, because chat's file reader is touched and real junctions haven't been tried on Windows (§3.2). It didn't apply: chat's behaviour is unchanged, and no write uses the reader yet.
- Criteria resting only on testing-table rows: none

## 2. What shipped

### 2.1 A strict reader for documents that will be changed

MILES will later let the owner ask for a change to their systems in plain words, then edit the document after approval. Before that, it needs to know which documents it may change, and to load them without losing a byte. Chat's existing readers can't do this: they drop line endings and headings, and are more forgiving about what they open.

The new reader (`src/miles/ai/editable_files.py`) lists the active system document first, then the other text documents in the systems folder, then those in its `designed` subfolder if there is one. Each comes with a title to show, a key that identifies it, and its exact content in the model from PR #431.

Because the result will lead to a write, anything doubtful is left out: links and junctions, which could make a write land on some other file; files over 1 MiB; and files that aren't plain UTF-8 text, which a write could corrupt. If the private folder is somewhere git could track, or that can't be checked, nothing is read at all.

One document can also be read again by its key, so that later code can check it hasn't changed since a draft was made. The key is only compared with the keys of the documents just listed and is never turned into a path. That is why no key, however it is written, can reach a file outside the two folders.

The title rule is now one shared function (`system_title` in `src/miles/ai/files.py`), so a document has the same title in chat and in a change request.

### 2.2 Design decisions

None that the owner experiences, since nothing uses the reader yet. The choices below will matter once change requests work. All fill in details.

- All documents in the two folders can be changed, including the ARRO work document (the issue, and scope assumption 5).
- A blank document is listed (planner, `ASSUMED:`).
- A file holding a NUL byte is left out, as chat does, because it may be UTF-16 (planner, `ASSUMED:`).
- A file whose name isn't valid text is left out, because its key couldn't be stored or shown (planner, `ASSUMED:`).
- `Active-System.md`, differing only in case, is the active document on Windows and is left out on Linux, as in chat (planner, `ASSUMED:`).

### 2.3 Compared with the plan

Built as planned. A separate check for links was dropped during the build, because comparing each path with where it really leads already refuses every link.

## 3. Technical notes

### 3.1 A linked active document can't be changed

Chat accepts an `active-system.md` that is a link; this reader doesn't. If the owner's is a link, chat keeps working, but every change request to it would fail until a real file replaces it. The epic's scope accepts this (risk 34).

### 3.2 Not run on Windows

The owner uses Windows, but everything so far ran on Linux, where a junction can only be imitated. If the junction check failed there, a later write could change a file outside the systems folder. No write exists yet, and the comparison in §2.3 is a second guard. `docs/TODO.md` asks for a Windows run before the writing task (T6).

### 3.3 Missing documents have no reason

The reader leaves a file out silently, so the owner could wonder why a document can't be changed. The drafting task has to word its message for that; it is in `docs/TODO.md`.

### 3.4 Small conflict with PR #410

Both edit `_system_file` in `src/miles/ai/files.py`. Whichever merges second must keep the shared title function.

## 4. Manual testing for this branch

The setup script, which must be run first, is in [`manual-tests/editable-document-reader.md`](../manual-tests/editable-document-reader.md).

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Only the `.md` and `.txt` files directly in the two folders are listed, active document first, each with its key and title | `uv run python "$W/check.py" listing` | `[('active-system.md', 'Active system'), ('plain_old-list.txt', 'plain old list'), ('tea-rules.md', 'Kettle'), ('designed/sleep.md', 'Sleep')]`. No `hidden`, `picture`, `ferns`, `moss` or `goals` | cli | ✅ auto: printed the four expected entries in order; no hidden, picture, ferns, moss or goals |
| 2 | A file that isn't UTF-8 text, holds a NUL byte, is over 1 MiB or isn't a regular file is left out; one of exactly 1 MiB is kept | `uv run python "$W/check.py" damaged` | `[('exact.md', 'exact'), ('good.md', 'good')]` | cli | ✅ auto: `[('exact.md', 'exact'), ('good.md', 'good')]` |
| 3 | A linked folder isn't entered and a linked file is left out. On Windows this makes a real junction | `uv run python "$W/check.py" link` | `True` (the link works), then `[('one.md', 'one')]`. No `hidden` or `linked` | cli | ✅ auto: real junction on Windows: `True`, then `[('one.md', 'one')]` |
| 4 | A private folder that git could track, or that doesn't exist, gives no documents and no error | `uv run python "$W/check.py" unsafe` | `[('one.md', 'one')]` for the safe folder, then `[]` twice | cli | ✅ auto: `[('one.md', 'one')]`, then `[]` twice |
| 5 | One document is read fresh by its key, and a key that names no listed file is refused | `uv run python "$W/check.py" key` | `b'First.\n'`, `b'Second.\n'`, `designed/two.md`, then `None` five times | cli | ✅ auto: `b'First.\n'`, `b'Second.\n'`, `designed/two.md`, then `None` five times |
| 6 | Printing a loaded document shows no file name, title, path or text | `uv run python "$W/check.py" private` | One line starting `[EditableDocument(document=RawDocument(sha256=`. No `zeppelin`, `Walrus`, `Velvet` or folder name | cli | ✅ auto: one line starting `[EditableDocument(document=RawDocument(sha256=`; no zeppelin, Walrus, Velvet or folder name |
| 7 | Chat's titles and lines for system documents are the same as before this change | `uv run python "$W/check.py" same` | `different: 0`. It compares 50,000 invented documents with the code from before PR #444 | cli | ✅ auto: `different: 0` |
| 8 | The automated tests pass on Windows, where the linked-folder ones make real junctions | On Windows, `uv run pytest tests/test_ai_editable_files.py` | No failures. A few skips are normal: file links need extra rights, and one test needs a file name Windows can't hold | cli | ✅ auto: 49 passed, 5 skipped (4 file links, 1 file name), 0 failures on Windows |

### Verification run
- Commit: 9414af7 · Date: 2027-01-02 · Result: PASS
- ✅ 8 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 5. To check before merging

- Nothing blocks the merge. CI is green on the rated commit. Two iCloud calendar tests fail only in the cloud session, whose proxy refuses the connection first.
- One small test gap, not a fault: no test makes the safety check raise an error for a single file or subfolder after the private folder has passed. The thorough review suggests adding it with T6.
- Optional, and only possible on the owner's PC: rows 3 and 8 on Windows, and whether `private/systems/active-system.md` is a link (§3.1).

## 6. Docs updated

- `docs/architecture.md`: "Editable documents" now covers the reader, its rules and the key.
- `docs/manual-tests/editable-document-reader.md`: new, with the setup script and the rows above.
- `docs/TESTING_AND_EVALUATION.md`: section 69 and its Contents line.
- `docs/TODO.md`: new "System changes (ML-40)" section with the Windows run and the missing reason.

## 7. Recommendation

Ready to merge. No further changes suggested.

## Cloud handoff
Issue: #419
PR: #444
Branch: feat/issue-419-editable-system-documents
Base: main
Plan: plan/issue-419-editable-system-documents.md
Reviewed: f3ad881eaeeb03b32cf692b7c1f0934d09827863
Needs Verify: none
