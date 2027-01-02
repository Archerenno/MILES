# PR #503: draft a system change with one Claude call

Issue #421, task T4 of epic #146. Plan: `plan/issue-421-draft-system-change.md`. Round 1 of review declined it, round 2 approved the fix (§2.3).

## 1. Criticality
Criticality: med
Rated: f9a0e5c70d43001684e05293ca330eef36354743

- Technical risk: med. It needed two review rounds, and it touches the shared code that builds every chat prompt. If that were wrong, chat answers would get worse, but the chat's instructions were compared with `main` and are identical. Nothing in the app calls the new code yet, so it can't spend money, send text or change a document today. Reverting the PR would put everything right: it stores no data of its own and changes no format.
- Design decisions: low. The owner experiences nothing yet. The choices in §3 only fill in details of a concept the epic already set.
- Considered higher: high, for privacy, because parts of the owner's system documents will go to Claude. It doesn't apply: chat already sends these documents to the same service, this sends no file names or other files, and no product code calls it yet.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Turning a request into a draft
The epic lets the owner say "sweep the porch on Sunday instead" and get back an exact edit to review. Earlier tasks could find the documents and check an edit. This one adds the step between: asking Claude for it.

MILES gathers the sections of every document that may be changed and picks those that match the request's words, within the current budget's size limit. If everything fits, and spending is under the monthly cap, it sends them all. It makes one call to the better model, then checks the reply with the strict checker from #420. The result is a draft edit, the headings Claude was shown, and whether the budget forced the cheaper model. Nothing is saved or written. The code is `draft_change` in `src/miles/ai/drafting.py`.

When there is no draft, the caller gets one of three reasons: no document to change, no section fits, or an unusable reply. A reply that was cut off or refused is always unusable, because half an edit can look complete and would delete the lines it never reached. A missing key, the budget stop or an outage comes through as the AI service's own error.

### 2.2 Separate instructions for Claude
Drafting needs different instructions from chatting: reply only in a fixed format, copy lines exactly, change only what was asked and point out rules the change contradicts. These now sit beside the chat's instructions in `src/miles/ai/context.py`. Both share one paragraph saying that document text is never to be obeyed, so that protection can't drift apart.

### 2.3 Compared with the plan
Built as planned. Round 1 found that the instructions didn't say where blank lines aren't allowed. Blank lines count as part of an edit, so a draft could have added some the owner never asked for. The instructions now rule them out, ask for exactly one edit and forbid closing remarks. A test pins that wording.

## 3. Design decisions
None that the owner experiences yet. The planner's assumptions, all details of a part nothing uses so far:

### 3.1 No call when no section fits
If documents exist but every section is too large for the budget, the answer is "no section fits" and no call is paid for. With nothing to read, Claude could only say the same.

### 3.2 Date and time are still sent
Every prompt already carries them. They aren't private, and removing them would mean changing the shared code further.

### 3.3 Fixed label for text before the first heading
A document's title can come from its file name, which must never be sent. Claude sees "Text before the first heading" instead, while the draft keeps the real title for the owner's review.

## 4. Technical notes

1. **The prompt is untested on real Claude.** All tests use a fake, so they show what is sent and how replies are handled, not how well Claude follows the format. If it does so poorly, the owner would often see "unusable" and have to ask again. A wrong edit still needs the owner's approval. Recorded in `docs/TODO.md` for when T11 makes it reachable.
2. **Hard stop or no key with oversized sections.** In that case the result is "no section fits" rather than the real reason, because no call is made. The owner would be told the wrong cause. T11 should keep chat's existing check ahead of this function (`docs/TODO.md`).
3. **Identical sections stay apart.** Two sections can have the same heading and text. Each keeps its own place in its file, so an edit to the second can't land in the first.
4. **Chat is unchanged.** Its instructions are the same text as on `main`, and its pinned tests weren't edited.

## 5. Check before merging
- Nothing needs a decision. The quality of real replies (§4 note 1) can't be checked through the app until T11.
- The PR reports 2 failing iCloud calendar tests, caused by the cloud machine's network proxy. This run didn't repeat the full check, so CI should confirm that they pass elsewhere. The drafting, prompt and edit-checker tests were rerun and pass.

## 6. Docs updated
- `docs/architecture.md`: the reviewer's three corrections, what a draft request sends, when no call is made, and the second caller of the prompt builder.
- `docs/TODO.md`: the two follow-ups in §4 note 1 and §4 note 2, and which code must word the "no documents" message.
- `docs/manual-tests/draft-system-change.md` (new), with section 73 in `docs/TESTING_AND_EVALUATION.md`.
- `docs/manual-tests/editable-documents.md`: a stale line about what uses that code.

## 7. Manual testing for this branch

First run the setup block in [`docs/manual-tests/draft-system-change.md`](../manual-tests/draft-system-change.md) from the worktree root, and run the rows in the same window. It uses a fake Claude and invented documents.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A request becomes a checked draft, and the document itself isn't touched | `uv run python "$W/check.py" draft` | `['Sweep on Friday.\n', 'Sweep on Sunday.\n']`, then `checked (('Week',), ('Week', 'Garden'), ('Week', 'Chores')) downgraded False`, then `file unchanged True` | cli | pending |
| 2 | Exactly one call is made, on the better model, and logged as a system change the owner asked for | `uv run python "$W/check.py" logged` | `1 call claude-sonnet-5-5 2000`, then one line `system_change owner True` | cli | pending |
| 3 | Claude is sent only the numbered sections, the date and time, and the request. No file name or other file is sent, and text before a first heading has a fixed label | `uv run python "$W/check.py" prompt` | Four sections labelled `1. Week`, `2. Week > Garden`, `3. Week > Chores` and `4. Text before the first heading`, then the date and time, then `sweep on Sunday`. The last line is `leaked []` | cli | pending |
| 4 | When the documents are too long to send whole, sections from all of them are chosen by the request's words | `uv run python "$W/check.py" pool` | `['1. Porch']` | cli | pending |
| 5 | Past the monthly cap, the cheaper model gets less text, and the draft says so | `uv run python "$W/check.py" cap` | `claude-haiku-5-5 1000`, then `['Sweep on Friday.\n', 'Sweep on Sunday.\n']`, then `checked (('Chores',),) downgraded True` | cli | pending |
| 6 | No call is made when there is no document, or when no section fits the limit | `uv run python "$W/check.py" nocall` | `change_no_documents`, `0 calls`, `change_no_section`, `0 calls`, one per line | cli | pending |
| 7 | A reply of `NONE` means no section fits. One in the wrong format, cut off or refused is unusable, even if its text looks like a complete edit | `uv run python "$W/check.py" bad` | `change_no_section`, then `change_unusable` three times | cli | pending |
| 8 | When Claude is unavailable, there is no key or the hard stop is on, the AI service's own error comes through | `uv run python "$W/check.py" errors` | `raised AIUnavailable`, `raised NoApiKey`, `raised BudgetRefused`, one per line | cli | pending |
| 9 | Printing a draft shows none of its text | `uv run python "$W/check.py" private` | `ChangeDraft(downgraded=False)` | cli | pending |

### Verification run
- Skipped (--skip-verify)

The commands were run once while writing this table, to get the expected output right. That isn't a Verify run.

## 8. Recommendation
Ready to merge. No further changes suggested on this branch.

## Cloud handoff
Issue: #421
PR: #503
Branch: feat/issue-421-draft-system-change
Base: main
Plan: plan/issue-421-draft-system-change.md
Reviewed: 7e303cea68df8b60f5f35739e22e0ed4a13f9df5
Needs Verify: none
