# PR #431: lossless document model and line-range edit

Issue #418, task T1 of epic #146 (system changes by request). Plan: `plan/issue-418-lossless-document-model.md`. Approved in the first review round.

## 1. Criticality
Criticality: low
Rated: 916cf2b74b488bdb9bcfadd685201470fa67f583

- Technical risk: low. The new code isn't called by anything and never touches a file, so it can't harm a document yet. The one live effect is that the code splitting the system document for chat was rearranged (§4.1). If that were wrong, MILES could answer from the wrong part of the document. Its existing tests pass unchanged, and reverting the PR would put it right, because nothing is stored.
- Design decisions: low. The owner sees no difference (§3).
- Considered higher: med on the technical axis, because chat depends on the rearranged splitting code. It didn't apply: the behaviour is unchanged and tested, both modules are in the same package, the plan was followed, every criterion has an automated test, and one review round was enough.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Reading a document without losing anything
MILES will later let the owner change a system document by asking in chat. The code that reads those documents today is made for answering questions: it throws away details such as the kind of line endings, an invisible marker some Windows programs put at the start of a file (the BOM), and the heading lines. Writing its output back would quietly alter the whole file. The new reader (`read_document` in `src/miles/ai/editable.py`) keeps every byte, a fingerprint of the file (its SHA-256, so later tasks can tell if it changed), and each line with its own ending. A file that isn't valid UTF-8 is marked as not editable, because guessing at its damaged characters could destroy them.

### 2.2 Finding the sections
A change has to point at a place in the document. `sections` lists each section with its headings, a title to show and its first and last line numbers. Two sections with the same heading stay separate, so a change can't land in the wrong one unnoticed. What counts as a heading, and that a `#` line inside a code block doesn't, is decided by one function (`find_sections` in `src/miles/ai/documents.py`), which chat's splitting now uses too. So chat and the editor can't disagree about where a section starts.

### 2.3 Changing one range of lines
`replace_lines` takes a file's bytes, a range of lines and the new lines, and returns the new bytes. It can also insert or remove lines. New lines take the ending of the line before them, so a Windows file stays a Windows file. Before returning, it reads its own result back and refuses the edit if the lines aren't exactly the ones asked for. The one case where bytes outside the range change is in §4.2.

### 2.4 The text to store and show
Later tasks store and show the text before and after a change. `lines_to_text` and `text_to_lines` are the only conversion for it, so "nothing here" and "one blank line" can't be confused, and the owner can end an edit with or without a final newline.

### 2.5 Compared with the plan
Built as planned, with no divergence. Reading files (T2), Claude's reply (T3) and writing (T6) are later tasks.

## 3. Design decisions
None: nothing uses the new code yet, and chat behaves as before. The epic's later tasks bring the change the owner will notice.

The planner made five assumptions about details the issue left open. They only matter once later tasks use this code:

- A section's display title is its own heading, or the document's title for the text before the first heading.
- Blank text before the first heading isn't a section.
- In the stored text every line ends with a line feed. No lines is empty text, one blank line is a single line feed, and the last line feed is optional when read back.
- A blank last line keeps its ending, even in a file that had no final newline, because without one the line wouldn't exist.
- Adding or removing lines at the end of a file with no final newline also adds or removes the ending of the line before them (§4.2).

## 4. Technical notes

### 4.1 Chat's splitting was rebuilt on the shared rules
`split_document` keeps its behaviour but no longer has its own copy of the heading rules. While writing this summary, a comparison with the old code on 50,000 invented documents found no difference (row 8).

### 4.2 One byte change outside the range
If a file has no final newline, adding a line at its end must first end the old last line, and removing the last line must remove the ending before it. The issue asks for the final-newline state to be kept, so this can't be avoided.

### 4.3 For later tasks
- **A valid range can still be refused (T6).** Very rarely, removing lines would bring together a line ending in an old-style lone CR and a blank line ending in LF, which would merge into one. `replace_lines` raises `EditError`, and the caller must handle it. Otherwise the owner would see a failure with no explanation when approving a change.
- **Undo must use the saved copy.** In a file with mixed line endings, reversing an edit with `replace_lines` may not give the original bytes. The scope already plans to restore a saved copy.

### 4.4 No document text in errors
Printing these objects or an error from them never shows the document's words, so private text can't reach a log that way. Tests check this.

## 5. Check before merging
Nothing needs the owner. CI passes. Locally, two iCloud calendar tests fail, and they fail on unchanged `main` too, because the cloud session's network blocks Apple's calendar server.

## 6. Docs updated
- `docs/architecture.md`: added the two notes in §4.3 to "Editable documents", which the branch had already added.
- `docs/manual-tests/editable-documents.md`: new, with the rows in §7 and the script they use.
- `docs/TESTING_AND_EVALUATION.md`: new section 68, which links to them.

## 7. Manual testing for this branch
Run the setup block at the top of [`manual-tests/editable-documents.md`](../manual-tests/editable-documents.md) first. It makes the script and sets `$W`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A document is read with its byte order mark and each line's own ending, and printing it shows no text | `uv run python "$W/check.py" read` | `True 64 True`, then `[('Intro', '\r\n'), ('# Work', '\r\n'), ('one', '\n'), ('two', '\r\n')]`, then a line starting `RawDocument(sha256=` with `has_bom=True, editable=True` and none of the words above | cli | ✅ auto: `True 64 True`, the four expected line/ending pairs, `RawDocument(sha256=...)` with `has_bom=True, editable=True` and no document words |
| 2 | A file that isn't valid UTF-8 can't be edited, and its bytes are kept | `uv run python "$W/check.py" invalid` | `False () b'# A\nbad \xff\n'`, then `EditError: the document isn't valid UTF-8` | cli | ✅ auto: `False () b'# A\nbad \xff\n'` then `EditError: the document isn't valid UTF-8` |
| 3 | Sections have the right line numbers. A repeated heading is a separate section, and a heading inside a code block isn't one | `uv run python "$W/check.py" headings` | Three lines: `('Sample',) Sample 1 1`, `('Work',) Work 2 7`, `('Work',) Work 8 9` | cli | ✅ auto: the three section lines as expected |
| 4 | Replacing, inserting and removing a line leave the other bytes alone, and a new line takes the ending of the line before it | `uv run python "$W/check.py" change` | `b'\xef\xbb\xbfa\r\nX\r\nc\r\n'`, `b'\xef\xbb\xbfa\r\nb\nX\nc\r\n'`, `b'\xef\xbb\xbfa\r\nc\r\n'` | cli | ✅ auto: the three byte strings as expected |
| 5 | A file with no final newline still has none after its end is changed, and one with a final newline keeps it | `uv run python "$W/check.py" end` | `b'a\r\nX'`, `b'a\r\nb\r\nX'`, `b'a'`, `b'a\r\nb\r\nX\r\n'` | cli | ✅ auto: the four byte strings as expected |
| 6 | An edit that can't be made exactly is refused, without showing the document's text | `uv run python "$W/check.py" refused` | `EditError: the line range is outside the document`, then `EditError: the lines can't be written as given` twice. The word `secret` doesn't appear | cli | ✅ auto: range error then the unwritable-lines error twice, `secret` not printed |
| 7 | The stored text tells no lines from one blank line, and a final newline is optional when it is read back | `uv run python "$W/check.py" text` | `['', '\n', 'a\nb\n']`, then `[(), ('',), ('a', 'b'), ('a', 'b'), ('a', '')]` | cli | ✅ auto: both lists as expected |
| 8 | Chat's splitting of the system document is the same as before this change | `uv run python "$W/check.py" same` | `different: 0`. It compares 50,000 invented documents with the code from before PR #431 | cli | ✅ auto: `different: 0` |

### Verification run
- Commit: 54a745c · Date: 2026-12-31 · Result: PASS
- ✅ 8 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?
Yes. No further changes suggested.

## Cloud handoff
Issue: #418
PR: #431
Branch: feat/issue-418-lossless-document-model
Base: main
Plan: plan/issue-418-lossless-document-model.md
Reviewed: 916cf2b74b488bdb9bcfadd685201470fa67f583
Needs Verify: none
