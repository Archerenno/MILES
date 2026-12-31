# Plan: lossless document model and line-range edit (#418)

## Source

Issue #418, task T1 of epic #146. Scope:
[`scope.md`](epics/issue-146-system-changes-by-request/scope.md) sections 2.3, 3.3,
4 ("Safety of the documents") and risks 2 and 8.

## Acceptance criteria

From the issue:

- From raw bytes, the model gives the bytes, their SHA-256, whether there is a BOM, and the lines with their own endings. Invalid UTF-8 is reported as not editable, never replaced.
- Sections have a heading path, a display title and first and last line numbers in the raw file, heading line included. Repeated headings stay separate sections.
- Heading and fence rules are shared with `split_document`, not copied, and `split_document` behaves exactly as before.
- The edit returns new bytes that differ only in the given range. An empty range inserts; an empty replacement removes.
- New lines take the ending of the line just before the edit, else the file's first ending, else LF. The file's final-newline state is kept.
- Tests cover a BOM, LF, CRLF, mixed endings, no final newline, repeated headings, headings in code fences, and edits at the start and end of the file.

From the issue's constraints:

- Text before the first heading is a section headed with the document's title, which the caller passes in.
- One conversion between a run of lines and the stored text (`before_text`, `after_text`). It tells "no lines" from "one blank line", accepts an edit with or without a final newline, and is recorded in the docstring.
- No `repr` or exception holds document text.
- The module is in `docs/architecture.md`.
- The existing tests pass unchanged.

## Approach

- `src/miles/ai/documents.py`: a public `find_sections(lines, title)` takes over the
  heading, fence and heading-path walk. `split_document` is rebuilt on it, so there is
  one copy of the rules.
- New `src/miles/ai/editable.py`, pure: `read_document(data)`, `sections(document, title)`,
  `replace_lines(data, start_line, line_count, new_lines)`, `lines_to_text` and
  `text_to_lines`.
- A line ends at CRLF, LF or a lone CR, which is what the existing loaders treat as a
  line break, so both sides see the same lines.
- The edit reads its own result back and raises if the lines aren't the ones asked
  for. This catches a lone CR meeting a blank LF line, which would merge two lines.
- `docs/architecture.md`: a short subsection after "System document".

Not here (later tasks): reading files and the size, link and folder checks (T2),
parsing a reply (T3), writing (T6).

## Assumptions

- ASSUMED: a section's display title is the last heading of its path, or the passed title for the text before the first heading (because the path is already there in full, and the scope's message names a section by one title).
- ASSUMED: text before the first heading that is only whitespace gives no section (because `split_document` gives no part for it).
- ASSUMED: in the stored text every line ends with a line feed, so no lines is `""` and one blank line is `"\n"`; one final line feed is optional when reading it back (because it is the simplest form that tells the two apart).
- ASSUMED: a blank last line always keeps its ending, even in a file that had no final newline (because a blank line with no ending doesn't exist in the bytes, so keeping the state would lose a line).
- ASSUMED: removing or adding lines at the end of a file with no final newline also removes or adds the ending of the line just before the range (because the issue requires the final-newline state to be kept).
