# PR #502: approve a system change, with a copy and crash recovery

Issue #423, task T6 of epic #146. Plan: [`plan/issue-423-approve-draft-recovery.md`](../../plan/issue-423-approve-draft-recovery.md).

## 1. Criticality
Criticality: med
Rated: 8c5c49b5c947e80770e59a1f923211f149edbdb2

- Technical risk: med. This is the code that will overwrite the owner's system documents, where a mistake could lose rules that exist nowhere else. In this PR nothing can trigger that write: no route or screen calls it, and nothing in the app creates a draft, so no real document can change. What does run is a start-up check that finds no half-done change and does nothing. Reverting the PR would therefore put everything right. It is med and not low because it also splits up the shared atomic file write that other features use, and adds a step to start-up.
- Design decisions: low. The owner experiences nothing yet. §3 lists how approval will behave once a screen reaches it.
- Considered higher: high for technical risk (overwriting the user's real data), as the PR description claims. It doesn't apply because no damage that would remain after a revert can be named while the write is unreachable. It should apply to the task that first lets a real draft be approved (T8 or T11), and `docs/TODO.md` now says so.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Approving a draft
An approved change has to reach the document without damaging anything else in it, even if the computer stops halfway or the owner has the file open elsewhere. So approval works in a fixed order. It checks that the document is still exactly the one the draft was made from, notes in the database what it is about to write, saves a full copy of the old document, writes the new one in a single step, then marks the change as applied and adds an activity entry. Only the approved lines change; every other byte, unusual line endings included, stays the same. This is `approve` in `src/miles/ai/approval.py`.

If the document has changed or gone, nothing is written and the draft stays open. If the copy or the write fails, for example because Windows has the file locked, the draft also stays open and can be approved again.

### 2.2 Recovering from a crash
A file and a database can't be saved in one step, so a crash between the two leaves a change half done. MILES settles it from the document itself. If the document is the new version, the change is applied. If it is the old version, the change is a draft again. If it is neither, MILES touches nothing and marks the change as needing a check. This runs at start-up, before an approval and before changes are read, and a problem in it never stops MILES from starting. One lock covers approval and recovery, so recovery can't mistake a write in progress for a crash.

### 2.3 Supporting pieces
The copy uses a new helper that can only create a file, never replace one (`create_bytes_atomic`). The draft store gained a way to read one change and a guarded status change. The activity history accepts the new kind `system_change_applied`.

### 2.4 Compared with the plan
Built as planned, with no divergence. Undo is T7 and the routes are T8. The reviewer approved it in the first round and declined nothing.

## 3. Design decisions

None can be noticed yet. Once a screen uses approval, the owner will see these, the largest first:

1. **A change MILES can't confirm is left for the owner (issue).** After a crash, if the document matches neither version, the change is marked `needs_check` for good. MILES doesn't guess.
2. **A draft isn't fitted to a changed document (scope).** Any edit to the document after the draft was made, even in another section, means asking again.
3. **The document is checked again just before the write (planner, `ASSUMED:`).** An edit saved from another program during approval is kept and the approval is refused. The scope asked for only the first check.
4. **Some edited text is refused (planner, `ASSUMED:`).** That is text that changes nothing, holds a character no text file holds, can't be written as given, or makes the document larger than 1 MiB. MILES couldn't read or check such a document afterwards.
5. **"Edited by the owner" ignores line endings and stays set after a failed approval (planner, `ASSUMED:`).** The bytes written are the same, and the first draft is no longer stored to compare with.
6. **Copies are never deleted (issue and scope).** One from a failed approval stays too, although the change no longer names it (planner, `ASSUMED:`).

The other assumptions in the plan are technical: a linked or unsafe history folder counts as a failed copy, `needs_check` sets the decision time, and routes will read changes through the two functions that recover first.

## 4. Technical notes and risks

1. **A very small window remains.** If another program saves the document between the second check and the write, that save is lost and the copy doesn't hold it. The owner would have to make that edit again.
2. **A briefly unreadable document can end as `needs_check`.** If this happens during recovery, the owner can neither approve nor undo that change, although the document may be fine.
3. **The last status change isn't checked.** If it ever failed to match, the owner would see a change that isn't marked applied although the document changed. Nothing can cause that within one MILES process. T7 should check it when it adds undo.
4. **The lock covers one process.** A second copy of MILES starting during an approval could misread the write. MILES is meant to run as one process.
5. **The activity entry can be missing** if MILES stops between the last save and the entry. The change itself is still recorded.
6. **Windows is untested so far.** CI runs on Linux, and the automated tests imitate a locked file. Rows 9 and 10 check the real thing.
7. **The copies folder only grows,** and every backup includes it.
8. **PR #410 adds the same file helper.** Whichever merges later keeps one.

There is no new dependency, setting, table or migration.

## 5. Check before deciding to merge

1. The PR description still says `Criticality: high`. This summary rates it med (§1), so the description and label need to match whichever is used.
2. Rows 9 and 10 need Windows. They don't have to pass before this merge, because nothing can reach the write, but they should before T8.
3. CI passes both jobs. In the cloud session two iCloud tests failed locally, because its network refuses `caldav.icloud.com`. They fail the same way on `main` there.

## 6. Docs updated

- `docs/architecture.md`: who uses the store and the editable documents now, and a new "Approving a change" section.
- `docs/conventions/backend.md`: the start-up list includes recovery. The builder added the rule for overwriting private documents.
- `docs/TESTING_AND_EVALUATION.md`: new section 73, and the activity kinds row now lists four.
- `docs/manual-tests/system-change-approval.md`: new, with the rows below and their script.
- `docs/manual-tests/editable-documents.md`, `editable-document-reader.md` and `system-change-store.md`: they no longer say nothing uses this code.
- `docs/TODO.md`: follow-ups for T7, T8 and T11, one point for the owner to confirm, the Windows check, and the overlap with #410.

## 7. Manual testing for this branch

Run the setup block in [`manual-tests/system-change-approval.md`](../manual-tests/system-change-approval.md) once first. It makes `$W/check.py`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Approving writes only the approved line, keeps the exact old bytes in a copy and records one activity entry. A second approval is refused | `uv run python "$W/check.py" approve` | `applied`, `document new \| row applied \| edited False \| copies 1 \| [('system_change_applied', '1')]`, `copy is the old bytes: True`, `copy name fits: True`, `stale_write` | cli | pending |
| 2 | The owner's own wording is written in place of the draft's, and the row says so | `uv run python "$W/check.py" edited` | `applied`, `document other \| row applied \| edited True \| copies 1 \| [('system_change_applied', '1')]`, `True` | cli | pending |
| 3 | A document that was edited or removed after the draft was made isn't written, and the draft stays | `uv run python "$W/check.py" changed` | `document_changed`, `document other \| row draft \| edited False \| copies 0 \| []`, `document_changed`, `document gone \| row draft \| edited False \| copies 0 \| []` | cli | pending |
| 4 | New text that changes nothing, holds a NUL or makes the document too large is refused before anything changes | `uv run python "$W/check.py" invalid` | `validation_failed` three times, then `document old \| row draft \| edited False \| copies 0 \| []` | cli | pending |
| 5 | When the copy can't be made, the document isn't touched and the draft can be approved again | `uv run python "$W/check.py" busy` | `document_busy`, `document old \| row draft \| edited False \| copies 0 \| []`, `applied`, `document new \| row applied \| edited False \| copies 1 \| [('system_change_applied', '1')]` | cli | pending |
| 6 | After a crash before the write, starting MILES makes the change a draft again. A second start changes nothing | `uv run python "$W/check.py" crash before` | `stopped`, `document old \| row applying \| edited False \| copies 0 \| []`, then `document old \| row draft \| edited False \| copies 0 \| []` twice | cli | pending |
| 7 | After a crash just after the write, starting MILES marks the change applied and adds its activity entry, once only | `uv run python "$W/check.py" crash after` | `stopped`, `document new \| row applying \| edited False \| copies 1 \| []`, then `document new \| row applied \| edited False \| copies 1 \| [('system_change_applied', '1')]` twice | cli | pending |
| 8 | After a crash, a document that matches neither version is left alone and the change is marked for a check | `uv run python "$W/check.py" crash unknown` | `stopped`, `document old \| row applying \| edited False \| copies 0 \| []`, then `document other \| row needs_check \| edited False \| copies 0 \| []` twice | cli | pending |
| 9 | On Windows, a document another program holds open isn't damaged, and can be approved once it is closed | On Windows only: `uv run python "$W/check.py" locked` | `document_busy`, `document old \| row draft \| edited False \| copies 1 \| []`, `applied`, `document new \| row applied \| edited False \| copies 2 \| [('system_change_applied', '1')]`. The copy from the failed try stays | cli | pending |
| 10 | The automated tests pass on Windows | On Windows, `uv run pytest -q tests/test_ai_approval.py tests/test_privatefiles.py` | The last line contains `passed` and no `failed` or `error`. Skips are normal, because file links need extra rights | cli | pending |

### Verification run
- Skipped (this is a cloud run; `/autoship-land` runs Verify on the laptop)

## 8. Ready to merge?

Yes. Every acceptance criterion has an automated test, and nothing in the app can reach the write yet. No further changes are suggested on this branch. The follow-ups for later tasks are in `docs/TODO.md`.

## Cloud handoff
Issue: #423
PR: #502
Branch: feat/issue-423-approve-draft-recovery
Base: main
Plan: plan/issue-423-approve-draft-recovery.md
Reviewed: 481191060f906ea5944d0214910a25dcb6b66492
Needs Verify: none
