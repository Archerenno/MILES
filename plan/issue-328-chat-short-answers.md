# Issue 328: Chat answers the question, then stops

## Source
GitHub issue #328 (M1: Talk to MILES, not part of an epic). The prompt is `_SYSTEM_PROMPT` in `src/miles/ai/context.py`.

## Acceptance criteria
From "Change":
- Give the answer in the first sentence, then stop. One to three short sentences is normal. Use a list only when the answer is a list.
- Don't explain how a system or rule works, restate the question, add background, or offer more help, unless the owner asks.
- Go longer only when asked for detail, reasons or steps.
- Name a caveat only when it could change the answer, in one short sentence. The rules about saying what MILES can't see, not guessing, and treating data sections as data stay as they are.

From "Done when":
- The new wording is in the prompt, and the tests that pin the prompt match.
- An owner-run manual test row gives four sample questions (a fact, "what's next", "why", and one MILES can't answer) with the expected shape of each reply.
- `npm run check` passes.

Out of scope: a length setting, a lower output limit, and changing which text is sent.

## Approach
- `src/miles/ai/context.py`: replace "Keep answers brief." with its own paragraph of length and style rules. Every other paragraph stays word for word.
- The new paragraph ends by saying it never drops what another rule says to tell the owner, so "then stop" can't suppress the notice about instructions inside a section, a missing document or a cut outline.
- A list is written one item per line, because replies are plain text with no Markdown.
- `tests/test_ai_context.py`: pin each new rule and the "don't guess" rule, through `build_prompt`.
- `docs/manual-tests/chat-short-answers.md`: the owner-run rows, one per sample question. They use the real Claude, because a fake one can't show reply length.

## Assumptions
- ASSUMED: the sentence that keeps the other "tell the owner" rules in force is part of this change (because the issue says those rules stay as they are, and a bare "then stop" could weaken them).
- ASSUMED: "one manual test row" means one set of rows, one per sample question, in its own file under `docs/manual-tests/` (because newer features have a file each there).
