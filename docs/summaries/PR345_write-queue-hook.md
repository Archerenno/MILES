# PR #345: write queue hook

Issue #195, task T17 of the Tasks epic (#6). Plan: `plan/issue-195-write-queue-hook.md`. Approved in one round at bc4d8d5, with no declines. `main` was then merged in (9a67461), which changed none of this PR's code, and a fresh review approved the result with no required changes.

## 1. Criticality
Criticality: med

- Technical risk: med. One acceptance criterion, that the conventions describe the hook, has no automated test (row 4). The code itself is small, well tested and not used by any screen yet. If it were wrong, a later Tasks screen could save changes in the wrong order, lose one, or not say that a save failed. Reverting the PR would put things right: nothing is stored and nothing the owner uses changes.
- Design decisions: low. The owner sees no change until the first Tasks screen (#198) uses these parts (§3).
- Considered higher: high, because the owner's task changes will go through this queue. It didn't apply: no real data passes through it yet, so a revert leaves no damage behind.
- Criteria resting only on testing-table rows: 4

## 2. What was built

### 2.1 Saving changes in order
On the coming Tasks screens you can make several changes quickly, such as ticking off three tasks in a row. If each were sent at once, the answers could arrive in a different order and the screen could settle on the wrong state. The write queue prevents that: it sends a view's changes one at a time, in the order they were made.

When the last change is saved, it tells the view once, which is the moment to reload from the server. If a change fails, it drops the changes still waiting and reports the failure once, so the view can reload the true state and show why. Later changes work as normal. This is `useWriteQueue` in `frontend/src/ui/useWriteQueue.ts`.

### 2.2 Saying what went wrong
When the server refuses a change, it may name the form field at fault. A view needs to know which messages belong under which field and which belong in its status line. The helper `showError` (`frontend/src/ui/showError.ts`) sorts them:

- A message that names a known field goes under that field. Two messages for one field are both kept.
- Any other message goes in the status line, after the server's own sentence, so none is lost.
- If there is no readable reason, such as when the backend isn't running, the status line says "Something went wrong. Try again."

### 2.3 Compared with the plan
Built as planned. The issue asks for the description in the README's "Frontend conventions"; that section now lives in `docs/conventions/frontend.md`, so the text is there.

## 3. Design decisions
None that changes how MILES works today. The planner settled four details that will show once a screen uses these parts:

1. **Changes still waiting when you leave a view are sent anyway** (`ASSUMED:`). Dropping them would silently lose changes the screen had already shown. The cost is that a failure after you leave is shown to nobody.
2. **Every kind of failure is reported**, including a lost connection (`ASSUMED:`), so the view always reloads.
3. **A message that matches no field appears in the status line** (`ASSUMED:`).
4. **The fixed sentence is "Something went wrong. Try again."** (`ASSUMED:`). It has to fit a lost connection too.

## 4. Technical notes
- **Leaving and reopening a view at once** gives it a new queue, so for a moment the old and the new one could each have a change in flight. Holding the queue above the view switcher avoids this when switching views; #198 has to do that.
- **No time limit.** If the backend takes a request and never answers, later changes in that view wait without any message. A backend that isn't running fails at once and is reported.
- **Errors in the view's own reaction aren't caught.** If the view's reload or error code throws, the browser console logs an unhandled rejection. The queue still works afterwards.
- The queue keeps no React state, so it never causes a redraw, also not after the view has closed.
- **MILES now has two write queues.** While this PR was open, `main` gained the checklist editor on the Hours page (`frontend/src/timer/ChecklistEditor.tsx`), which has a small queue of its own. It also sends changes one at a time, in order. But there a failed change doesn't drop the ones after it: each change handles its own failure, mostly beside the item concerned. It also has no "all saved" signal. Moving it to `useWriteQueue` as it stands would make one failed item cancel the others' changes. Nothing is broken today; the cost is two pieces of similar code to maintain.
- No new package, setting, route or stored data.

## 5. Check before merging
- Whether you agree with §3 item 1, the only assumption that could hide a failed save.
- Row 4: Verify was skipped, so the table records no result for it. Its command printed both expected lines on the merged branch when this summary was regenerated.

## 6. Docs updated
- `docs/conventions/frontend.md`: how to use both parts (written with the code, unchanged here).
- `docs/architecture.md`: the shared UI row names the new parts.
- `docs/manual-tests/shared-ui-pieces.md`: the rows below, and the new test count.
- `docs/TODO.md`: the first three limits in §4 and the wording in §3 item 4, for #198 and the owner, and the second write queue in §4.

## 7. Manual testing for this branch
Run in Git Bash (or any Bash) from the worktree root, after `npm run setup`. No server is needed. There is nothing to try on screen until #198.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | All shared UI pieces still pass their tests | `npm --prefix frontend run test -- src/ui; echo "exit $?"` | Every test in 5 files passes (101 at the time of writing) and the last line is `exit 0` | cli | pending |
| 2 | The write queue keeps its promises: one write at a time in order, one "empty" after the last, a failure drops the rest, nothing is reported after the view closes | `npm --prefix frontend run test -- src/ui/useWriteQueue.test.tsx --reporter=verbose; echo "exit $?"` | 12 passed tests, no failed or skipped ones and no `Unhandled` error. They include `starts each write only after the one before it settles, in queued order`, `says it is empty once, after the last write`, `reports a failed write once, with its details, and drops the rest` and `handles a write that fails after an unmount, and drops the rest`. The last line is `exit 0` | cli | pending |
| 3 | A failed call is turned into the right messages: under a field, in the status line, or the fixed sentence | `npm --prefix frontend run test -- src/ui/showError.test.ts --reporter=verbose; echo "exit $?"` | 15 passed tests and no failed or skipped ones. They include `puts each entry under the field with the same loc, and nothing in the status` and `shows the fixed sentence for a network failure`. The last line is `exit 0` | cli | pending |
| 4 | The frontend conventions describe the write queue and the error helper | `grep -oE -e 'useWriteQueue\(\{' -e 'showError\(error, fieldLocs\)' docs/conventions/frontend.md` | Two lines: `useWriteQueue({`, then `showError(error, fieldLocs)` | cli | pending |

### Verification run
- Skipped (--skip-verify)

## 8. Ready to merge?
Yes. No further changes are suggested on this branch. The limits in §4 are best settled with #198, the first screen to use the queue.

## Cloud handoff
Issue: #195
PR: #345
Branch: feat/issue-195-write-queue-hook
Base: main
Plan: plan/issue-195-write-queue-hook.md
Reviewed: c5009e959204f078b3afbeff56017507d0780b9a
Needs Verify: none
