# PR #445: parse and check Claude's drafted edit

Issue [#420](https://github.com/Archerenno/MILES/issues/420), a task of epic #146 (system changes by request). [Plan](../../plan/issue-420-parse-drafted-edit.md).

## 1. Criticality
Criticality: med
Rated: b3b5ceefdd8029d9d84e0b725ff290fd8e935ca8
Raised from low by the pipeline: §5.1 is a question about the owner's private documents that no agent could check.

- Technical risk: low. One new module that nothing calls, with tests for every acceptance criterion. It reads and writes no files, makes no paid call and stores nothing. If it were wrong, a later task could show the owner a wrong draft, but no document can change through it today. Reverting the PR puts everything right.
- Design decisions: low. Nothing the owner experiences changes yet (§3).
- Considered higher: med, because this check will later stand between Claude and the owner's system documents. It didn't apply: the change is one isolated module, and the tasks that call it and write files are rated on their own.
- Criteria resting only on testing-table rows: none

## 2. What was built

Later in this epic, the owner will ask MILES in chat to change one of their systems, and Claude will answer with an edit in plain text. Free text can be wrong in many ways: a rule quoted from memory, a line that appears twice, a chatty preamble. This PR adds the code that decides whether such a reply is a certain edit. Claude proposes; code checks.

The function `parse_drafted_edit` in `src/miles/ai/drafted_edit.py` takes the reply and the numbered sections that were sent. It gives one of three answers:

- **A draft.** The lines Claude wants to replace were found, word for word, in exactly one place in the section it named. The draft keeps only the lines that really differ, so the owner will review the change and not the unchanged lines around it. It also records the file's fingerprint (a hash), so a later step can tell if the file changed in the meantime.
- **No section fits.** Claude answered `NONE`.
- **Unusable.** Anything else. There is no partial draft and no best guess.

Claude can also name existing rules that the change contradicts. Each is kept with its document and section, and with whether the quoted line is really there, so a misquote can be shown as one. A conflict that names a section that wasn't sent is dropped.

**Against the plan:** no divergence. It was approved in the first review round.

## 3. Design decisions

None take effect yet, because nothing calls this code. The planner's assumptions below will shape the feature once it works, so they are listed for the owner to object to early. The strict matching itself was set by the issue.

- **3.1 Some sections can't be changed by request.** ASSUMED: a section holding a line that reads as `SECTION:`, `FIND:`, `REPLACE:` or `CONFLICT:` at its start is always refused, because a reply about it can't be told apart from a malformed one. The owner would have to edit such a section by hand.
- **3.2 One flaw rejects the whole reply.** ASSUMED: anything outside the format makes it unusable. Spaces after a keyword or section number, and blank lines around `NONE` or between conflicts, are accepted. The cost is an occasional retry, which is another paid call. The alternative, reading what can be read, could write the wrong thing.
- **3.3 Headings can be changed.** ASSUMED: the lines to replace may include the section's heading.
- **3.4 Blank lines are real lines.** ASSUMED: they count inside both blocks, including one before the first `CONFLICT`. Dropping them could remove a blank line the owner wants.
- **3.5 A change that couldn't be written is refused at once.** ASSUMED: the owner never sees a draft that approval would then reject.

## 4. Technical notes

- **4.1 Stray text can end up in a draft.** Closing remarks or a code fence after the replacement text look the same as replacement text. The owner would see them in the draft, and if they approved without noticing, the words would go into their document. Code can't detect this, so the prompt (#421) has to discourage it. It is recorded in `docs/TODO.md`.
- **4.2 A cut-off reply can look complete.** The caller must reject truncated and refused replies before using this function. Otherwise the owner could be offered half a change. #421 already requires that.
- **4.3 Privacy.** Printing a draft, a conflict or a sent section shows no document text, so none can reach a log that way.
- **4.4 Dependencies.** No new library, table, setting or route. It builds on the lossless document reader from PR #431.

## 5. To check before merging

- **5.1** Whether §3.1 is acceptable for your real documents. MILES's agents can't check this, because those documents are private.
- **5.2** Tests: CI (frontend and backend) is green on `b3b5cee`. In the cloud container, 2 of 5261 backend tests fail, both for the iCloud calendar. The same 2 fail there on unmodified `main`, because the container's proxy blocks `caldav.icloud.com`.

## 6. Docs updated

- `docs/architecture.md`: a new "Drafted edits" section with the rules for callers, and the correction to "Editable documents" that the review asked for.
- `docs/manual-tests/drafted-edit.md`: new, with the setup script and the rows of §7.
- `docs/TESTING_AND_EVALUATION.md`: section 69, which links to it.
- `docs/manual-tests/editable-documents.md`: no longer says that nothing uses that module.
- `docs/TODO.md`: a new "System changes" section with the prompt advice for #421 and the question in §3.1.

## 7. Manual testing for this branch

First run the setup block in [`manual-tests/drafted-edit.md`](../manual-tests/drafted-edit.md), in the same window. It writes the script to a temporary folder and prints `ready`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Changing one line gives only the line that differs, with its line number in the file, and applying it leaves every other byte alone | `uv run python "$W/check.py" change` | `('Study',) 2 1`, `['Read ten pages.\n', 'Read two pages.\n']`, then the whole file as bytes, with `Read two pages.` as the only difference and every `\r\n` kept | cli | ✅ auto: `('Study',) 2 1`, the two expected lines, whole file with only `Read two pages.` changed and `\r\n` kept |
| 2 | An added line has an empty "before" and the position it goes in | `uv run python "$W/check.py" add` | `('Sleep',) 8 0`, `['', 'No phone.\n']`, then bytes ending `Lights out at ten.\r\nNo phone.'` | cli | ✅ auto: `('Sleep',) 8 0`, `['', 'No phone.\n']`, bytes end `Lights out at ten.\r\nNo phone.'` |
| 3 | An empty `REPLACE` removes the line | `uv run python "$W/check.py" remove` | `('Study',) 3 1`, `['Write notes.\n', '']`, then bytes without `Write notes.` | cli | ✅ auto: `('Study',) 3 1`, `['Write notes.\n', '']`, bytes without `Write notes.` |
| 4 | `NONE` means no section fits | `uv run python "$W/check.py" none` | `change_no_section` | cli | ✅ auto: `change_no_section` |
| 5 | Text that isn't in the section exactly once is refused: reworded, with an extra space, from another section, or there twice | `uv run python "$W/check.py" nomatch` | `change_unusable` four times, and nothing else | cli | ✅ auto: `change_unusable` four times, nothing else |
| 6 | A reply that changes nothing is refused | `uv run python "$W/check.py" same` | `change_unusable` | cli | ✅ auto: `change_unusable` |
| 7 | A malformed reply is refused without an error: empty, text before it, an unknown section, no `REPLACE`, a second edit, an incomplete conflict, text after a conflict | `uv run python "$W/check.py" malformed` | `change_unusable` seven times, with no traceback | cli | ✅ auto: `change_unusable` seven times, no traceback |
| 8 | Each conflict shows its document, section and line, and whether that line really is there. One that names an unknown section is dropped | `uv run python "$W/check.py" conflicts` | After the first two lines, exactly two conflict lines: `Sample ('Sleep',) Lights out at ten. True` and `Sample ('Sleep',) Lights out late. False` | cli | ✅ auto: exactly the two expected conflict lines, `True` then `False` |
| 9 | A section holding a line that looks like the reply format can't be edited | `uv run python "$W/check.py" keyword` | `change_unusable` | cli | ✅ auto: `change_unusable` |
| 10 | Printing a draft shows none of its text | `uv run python "$W/check.py" private` | The last line is `DraftedEdit(base_sha256='...', start_line=3, before_line_count=1)`, with a 64-character hash and no title, heading or document text | cli | ✅ auto: last line `DraftedEdit(base_sha256='...', start_line=3, before_line_count=1)`, 64-character hash, no document text |

### Verification run

- Commit: 7fd21a8 · Date: 2027-01-02 · Result: PASS
- ✅ 10 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

The expected outputs come from running the script once while writing this table. That isn't an independent check.

## 8. Ready to merge? / Suggested further changes?

**Ready to merge.** No changes suggested on this branch. The follow-ups belong to #421.

## Cloud handoff
Issue: #420
PR: #445
Branch: feat/issue-420-parse-drafted-edit
Base: main
Plan: plan/issue-420-parse-drafted-edit.md
Reviewed: 7e7a6a33f8248656306218704810b0ad75c71a56
Needs Verify: none
