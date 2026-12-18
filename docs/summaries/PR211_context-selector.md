# PR #211 summary: choose only the document parts a question needs

Issue #95, task T10 of epic #17 (MILES chat core). Plan: `plan/issue-95-context-selector.md`. Review: 3 rounds plus a thorough review.

- Round 1 declined: no test failed when the common-word filter was removed. Tests and a `docs/TODO.md` entry were added (5a729a0), and round 2 approved.
- The thorough review declined: the rules on plurals, words ending in "ss" and single letters had no effective test. Tests were added (ceb9a93), and round 3 approved with no required changes.
- No review found a bug in the source, and `src/` hasn't changed since round 2. An earlier Verify run passed all 9 rows on 42a66e1.

## 1. Criticality
Criticality: med

- Technical risk: med. If the selector is wrong, chat would answer from the wrong parts of the owner's system document, or send Claude more of it than needed. Nothing calls it yet, it stores and sends nothing, and reverting the PR would put everything right. It is med because more than one review round was needed, and because the PR also changes the shared document splitter (§3.2). The gaps the reviews found were in the tests, and they are closed (§3.4).
- Design decisions: low. Nothing the owner uses changes in this PR. §2.1 and §2.2 describe rules the owner will feel once chat calls the selector (T13, #98).
- Considered higher: high on the design axis, because what MILES reads before it answers is central to chat. Not taken: the approach was set in the epic scope, the planner only filled in details, and the task where chat first works end to end is the one for a high review. High on the technical axis doesn't apply, because no damage would remain after a revert.
- Criteria resting only on testing-table rows: none

## 2. Design decisions

No behaviour the owner can reach changes yet. These two rules take effect when chat is connected.

### 2.1 MILES sends only the parts that share words with the question

Component: the step of chat that decides what Claude sees of the owner's system. It will be core; today it is unused.

Before, nothing chose between parts of the document. Now MILES compares the words of the owner's message and their previous message with each part. A word found in a part's headings counts three times as much as one found in its text. The best matches are taken first until a size limit is reached. Parts with no match are left out, even when there is room.

- "What gear am I in?" picks the part headed "Gears" first.
- "And after that?" has no useful words of its own, so the previous message decides.
- The previous message counts as much as the new one, so after a change of subject, parts about the old subject can still be picked.

The issue asked for word matching, heavier headings and use of the previous message. The planner chose the weights (3 and 1), equal weight for both messages, and leaving out parts with no match (all `ASSUMED:`). Filling the spare room with unmatched parts was rejected, because sending the least is a safety rule of the epic.

### 2.2 When nothing matches, or a part is too long

If no part matches, parts are taken from the top of the document until the limit is reached, so the order of the owner's document matters for vague questions. The issue asked for this.

A part that doesn't fit is skipped whole, never cut, and later parts are still tried. One very long section could therefore be left out of an answer it was needed for. Short sections under their own headings avoid this. A heading with no text under it is never picked (planner's choice), because a later task (T11, #96) lists all the headings separately.

## 3. Technical notes

### 3.1 The selector

The choice had to be predictable, free and easy to replace, because nobody knows yet how well word matching suits the real document. It is therefore one function, `select_parts` in the new `src/miles/ai/selection.py`, which takes the two messages, the parts and a character limit, and returns the chosen parts. It opens no files, calls no AI and logs nothing, because the text is private. The same inputs always give the same result.

Words are compared without regard to case. Common words such as "what" and "should", single letters and a final "s" are ignored, so "gear" matches "Gears". A part's size counts its full heading as well as its text, because both will be sent.

### 3.2 The splitter fix

The document is split at its headings, except inside code blocks. A code block that began on the same line as a list bullet wasn't recognised, so its end marker was read as the start of a new block. Every later heading then disappeared into one oversized part, which the selector would skip. `split_document` in `src/miles/ai/documents.py` now recognises that form, and the end marker may be indented to match the list item.

### 3.3 What differs from the plan

The plan didn't say how to measure an end marker indented with a tab. The build measures indents in columns, with a tab stop every four. The reviewer accepted this and compared the old and new splitters on 400,000 random documents without code blocks on list items: all split the same way. Everything else was built as planned.

### 3.4 How well the tests guard the rules

Two reviews found rules that could have been broken without any test failing, so a later edit could have quietly changed what chat sends. The last revision adds 16 test functions (103 cases) for the selector and the list-item code blocks. The builder then made 184 single changes to the rules, one at a time: the tests catch 178, and the other 6 make no observable difference.

The cost is that tuning takes two edits. `test_each_common_word_is_ignored` repeats the whole common-word list, and `test_heading_match_weighs_as_much_as_three_body_matches` fixes the 3 to 1 weighting, so changing either starting value means changing its test too.

### 3.5 Gotchas and risks

- **An unclosed code block on a list item now hides every later heading.** Before this PR, the document still split there. The plan asks for the new behaviour, and an ordinary unclosed code block already did the same. The owner would see MILES miss everything after that point until the block is closed.
- **Contractions leave fragments.** "I don't know" gives the word "don", which selects any part containing "don't" instead of starting from the top of the document. Recorded in `docs/TODO.md`. Settle it before or with T13 (#98), the task that connects chat.
- **Plurals are handled only by dropping a final "s".** "Boxes" doesn't match "box". A fuller word library was rejected as a new dependency.
- **The limit covers the document parts only.** Labels and the outline added around them by T11 are extra, so T13 must allow for them.

## 4. Before deciding to merge

- Nothing needs a decision from the owner now. Whether word matching is good enough can only be judged on the real document once chat works (scope §7.2 question 1).
- Settle the contraction fragments (§3.5) before or with T13 (#98). They don't block this merge, because nothing calls the selector yet.
- Merge order: PR #210 (#91) has merged, and this branch merges into the current `origin/main` (4455071) without conflicts. PR #212 (#96) merges after this one. It conflicts with this branch in `docs/TODO.md`, `docs/architecture.md` and `src/miles/ai/documents.py`, and resolves that on its own branch.

## 5. Proposed doc changes

### 5.1 `docs/architecture.md`

The PR already adds "Part selection" and the list-item rule. In the "Splitting" bullet, after "may then be indented up to the item's text plus three spaces.", add:

```markdown
An unclosed fence of either kind runs to the end of the document, so no later heading splits.
```

### 5.2 `docs/TODO.md`

The PR already removes the list-item fence entry and adds the one on contractions. Two further edits:

- At the end of the contractions entry, before "(From PR #211's review.)", add: `Settle it before or with T13 (#98), which connects the selector to chat.`
- The "Test gap: four rules in `miles.ai.documents`" entry is now mostly done: this PR's tests cover the three fence rules, two of them through list-item fences, which share the code. Replace it with:

```markdown
- **Test gap: the bounded read in `miles.ai.documents` is correct but untested.** The read is limited to the size limit plus one byte. Add a case to `tests/test_ai_documents.py`. (From PR #150's review.)
```

### 5.3 `docs/TESTING_AND_EVALUATION.md`

Add a section "Manual Part Selection Testing (dev/test-only)" with the next free number (23 on `origin/main` at 4455071; check again at the merge, because other PRs are open), and list it under "Contents". Copy in the setup script and all the rows from §6. No existing row covers this behaviour, so none is replaced.

## 6. Manual testing for this branch

Run everything in Git Bash from the worktree root. No row needs the app, an account or a key. First create the test script once:

```bash
mkdir -p "$TEMP/miles-issue95" && cat > "$TEMP/miles-issue95/probe.py" <<'EOF'
# Prints the headings of the chosen parts, or of all the parts after a split.
# Usage: python probe.py select <message> <previous message> <limit>
#        python probe.py split <document, with \n for line breaks>
import sys

from miles.ai.documents import split_document
from miles.ai.selection import select_parts

DOC = """# Example area
## Gears
Gear 1 is slow. Gear 2 is quick.
## Rotation
Swap the blue box for the red box.
# Meals
Soup on the first day. Change gear before cooking.
# Empty heading
"""
if sys.argv[1] == "select":
    _, _, message, previous, limit = sys.argv
    parts = select_parts(message, previous, split_document(DOC), int(limit))
else:
    parts = split_document(sys.argv[2].replace("\\n", "\n"))
print([part.heading for part in parts])
EOF
```

A `VIRTUAL_ENV` warning from `uv` can be ignored.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| A question selects the matching part first and leaves out parts with no match | `uv run --frozen python "$TEMP/miles-issue95/probe.py" select "what gear am I in?" "" 10000` | `['Example area > Gears', 'Meals']` | cli | ✅ auto: printed `['Example area > Gears', 'Meals']` |
| With room for one part, only the best match is taken | `uv run --frozen python "$TEMP/miles-issue95/probe.py" select "what gear am I in?" "" 52` | `['Example area > Gears']` | cli | ✅ auto: printed `['Example area > Gears']` |
| A part one character too large is left out, not cut | `uv run --frozen python "$TEMP/miles-issue95/probe.py" select "what gear am I in?" "" 51` | `[]` | cli | ✅ auto: printed `[]` |
| A better match that doesn't fit is skipped and a smaller one is still taken | `uv run --frozen python "$TEMP/miles-issue95/probe.py" select "rotation soup" "" 56` | `['Meals']` | cli | ✅ auto: printed `['Meals']` |
| A follow-up selects through the previous message | `uv run --frozen python "$TEMP/miles-issue95/probe.py" select "and after that?" "what gear am I in?" 10000` | `['Example area > Gears', 'Meals']` | cli | ✅ auto: printed `['Example area > Gears', 'Meals']` |
| A message that matches nothing gets the parts in document order, without the heading that has no text | `uv run --frozen python "$TEMP/miles-issue95/probe.py" select "zebra quartz" "" 10000` | `['Example area > Gears', 'Example area > Rotation', 'Meals']` | cli | ✅ auto: printed `['Example area > Gears', 'Example area > Rotation', 'Meals']` |
| A code block on a list item no longer hides later headings | `uv run --frozen python "$TEMP/miles-issue95/probe.py" split '# A\n- ~~~\n# Inside\n  ~~~\n# B\n# C'` | `['A', 'B', 'C']` | cli | ✅ auto: printed `['A', 'B', 'C']` |
| An unclosed code block on a list item runs to the end | `uv run --frozen python "$TEMP/miles-issue95/probe.py" split '# A\n- ~~~\n# Inside\n# B'` | `['A']` | cli | ✅ auto: printed `['A']` |
| Regression: an ordinary code block isn't closed by a marker indented four spaces | `uv run --frozen python "$TEMP/miles-issue95/probe.py" split '# A\n~~~\n    ~~~\n# Inside\n~~~\n# B'` | `['A', 'B']` | cli | ✅ auto: printed `['A', 'B']` |

### Verification run
- Commit: 7ddd04a · Date: 2026-12-18 · Result: PASS
- ✅ 9 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 7. Ready to merge?

Yes, once Verify passes the rows in §6 on the current commit. No further code changes are suggested. The contraction fragments (§3.5) should be settled before or with T13 (#98).
