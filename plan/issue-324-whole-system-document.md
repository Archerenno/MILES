# Issue #324: Chat sends the whole system document when it fits

## Source
Issue #324. Scope: the "Part selection" and "Conversation service" sections of
[`docs/architecture.md`](../docs/architecture.md#part-selection), and the size
limits in [`miles.ai.budget`](../src/miles/ai/budget.py).

## Acceptance criteria
From the issue:
- A synthetic document under the limit is sent whole, in document order, for a question that matches only one part, and for one that matches nothing.
- A document over the limit still goes through selection, unchanged.
- Past the monthly cap, the smaller limit and selection apply as before.
- `docs/architecture.md`, the README's line about sending only the relevant parts, and any manual test that states the old limit match.
- `npm run check` passes.

Also from the issue's "Change" section: the normal `document_chars` limit is
40,000 characters, the degraded one stays 8,000, and the outline is still sent.

## Approach
- `selection.py`: add `parts_to_send`, which returns every part with text, in
  document order, if their total cost fits the limit, and otherwise returns
  `select_parts`. The cost is the one `select_parts` already charges (heading,
  text and `PART_OVERHEAD_CHARS`), so "fits" means the same in both.
  `select_parts` is unchanged.
- `budget.py`: normal `document_chars` becomes 40,000. A `Limits.whole_document`
  flag is true below the cap and false past it, so the conversation service
  doesn't have to test the budget state itself.
- `conversation.py`: pick `parts_to_send` or `select_parts` by that flag.
- `context.py`: the system prompt says "You may be given only some parts",
  because "You are given only some parts" is no longer always true.
- Docs: the issue asks for them in this change.

## Assumptions
- ASSUMED: past the cap, selection always applies, even to a document that would fit in 8,000 characters (because the issue says the cap behaviour stays "as before", and this sends the least).
- ASSUMED: the one-sentence system prompt wording change is in scope (because the old sentence would tell Claude something false).
- ASSUMED: the `from:` line under a reply keeps listing every heading sent, so it gets long for a whole document (because it records what was sent, and the issue asks for no UI change).
