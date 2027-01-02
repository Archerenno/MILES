# Draft a system change with one Claude call (#421)

## Source

Issue #421, epic #146 (T4). [Scope](epics/issue-146-system-changes-by-request/scope.md)
sections 2.5, 3.4 and 4 (privacy, cost), risks 9 to 13, 32 and 33.

## Acceptance criteria

- Sections of all editable documents form one pool, chosen by the request's words
  within the budget state's `document_chars`.
- The prompt holds only the request and those sections, each labelled with a number
  and heading path. No file name, chat history or other file is sent.
- One `AIRequest` with `request_type="system_change"`, `origin="owner"`,
  `essential=True`, `quality="high"` and the state's `max_output_tokens`.
- Returns the draft with the heading paths sent and `downgraded`, or fails with
  `change_no_documents` (no call made), `change_no_section` or `change_unusable`. A
  `truncated` or `refused` reply is always `change_unusable`.
- The service's own errors (no key, budget, unavailable) pass through unchanged.
- The ordinary chat prompt is unchanged, and its pinned tests pass as they are.

## Approach

- `ai/context.py`: `build_prompt` takes `instructions` (default: the chat prompt) and
  the data rules move to `_DATA_RULES`, the same shape as PR #410. The drafting
  instructions sit there too, so the system prompt is still written in one module.
- `ai/drafting.py` (new): `draft_change(settings, engine, ai, request)` returns a
  `ChangeDraft` or a `DraftFailure`. It doesn't import `ai.conversation`.
- `DraftFailure` (in `ai/drafted_edit.py`) gains `change_no_documents`.
- A part's text is the section's raw lines, heading line included, so Claude can copy
  any line, a heading-only section can be chosen and the budget counts what is sent.
- Chosen parts are tied back to their raw sections by object identity, because
  selection returns the objects it was given and equal parts can repeat.
- Text before the first heading is labelled with fixed words, because its document
  title can come from the file name.
- Selection follows chat: `parts_to_send` when the state sends whole documents, else
  `select_parts`.
- No change to selection, limits, the client or `AIService`.

## Assumptions

- ASSUMED: when documents exist but no section fits the budget, the result is
  `change_no_section` and no call is made (because a call with no section can only
  answer `NONE`).
- ASSUMED: the drafting prompt keeps the date and time line that `build_prompt` adds
  to every request (because it holds nothing private and leaving it out would change
  the shared builder further).
- ASSUMED: text before a document's first heading is labelled "Text before the first
  heading" in the prompt, while the draft and the checked headings keep the document's
  title (because a title can be a tidied file name, which must not be sent).
