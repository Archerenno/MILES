# Parse and check Claude's drafted edit (#420)

## Source

Issue #420 (epic #146, T3). [Scope](epics/issue-146-system-changes-by-request/scope.md) section 3.4 (reply format, checks 2 to 5), the columns in 3.5, risks 8, 11 and 31.

## Acceptance criteria

- Parses `SECTION`, `FIND`, `REPLACE` and zero or more `CONFLICT` lines, or the single line `NONE`.
- `SECTION` must name a sent section. `FIND` must match a run of whole lines in that section exactly once, ignoring line endings only. Zero or several matches is unusable.
- Lines equal at the start and end of `FIND` and `REPLACE` are trimmed, so the draft holds the smallest differing range. An addition has an empty "before" and a position. No difference is unusable.
- Each conflict keeps the document title and heading path of the section it names, its line, and whether that line was found exactly there. A conflict naming an unknown section is dropped.
- A malformed reply never raises past the module and never yields a partial draft.
- Tests cover duplicate lines, repeated headings, paraphrased lines, additions, removals, edits at section edges and each malformed shape.

Added from the issue's constraints:

- Line numbers refer to the raw file: draft, apply with `replace_lines`, compare bytes.
- A document line that looks like a format keyword leads to a failure, never a wrong edit.
- No exception or `repr` holds reply or document text.

## Approach

- New pure module `src/miles/ai/drafted_edit.py`: `parse_drafted_edit(reply, sent)` returns a `DraftedEdit` or a `DraftFailure` (`change_no_section`, `change_unusable`).
- `sent` maps each number to a `SentSection` (document key and title, the T1 `RawDocument`, one of its `Section`s), so lines, hash and line numbers can't disagree. It doesn't depend on the T2 reader.
- Reply lines are split with `text_to_lines`, the same line rule as the documents.
- Keyword lines: a named section that holds one is refused, and so is a `FIND` or `REPLACE` block that holds one. Refusing the section also covers a reply that left out its own `REPLACE:` and would be split at the document's.
- A draft is returned only if `replace_lines` accepts it.
- Tests in `tests/test_ai_drafted_edit.py`.

## Assumptions

- ASSUMED: a section holding a line that reads as `SECTION:`, `FIND:`, `REPLACE:` or `CONFLICT:` at its start can't be edited by request (because a reply about it can't be told apart from a malformed one).
- ASSUMED: blank lines inside `FIND` and `REPLACE` count as lines, including one before the first `CONFLICT` (because dropping it could remove a blank line of the document; the review shows what would be written).
- ASSUMED: anything outside the format (a preamble, a code fence before `SECTION`, a second edit, text after a `CONFLICT`, a `CONFLICT` without number and line) makes the whole reply unusable (because a partial reading could write the wrong thing). Spaces after a keyword or a section number, and blank lines around `NONE` or between conflicts, are accepted.
- ASSUMED: `FIND` may include the section's heading line, so a heading can be changed (because the section's lines include it).
- ASSUMED: a change `replace_lines` would refuse to write is unusable now (because a draft that can't be approved is no use).
