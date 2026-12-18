# Least-context selector (issue #95, T10 of epic #17)

## Problem statement

MILES chat must send Claude only the parts of the owner's system document that a question needs (scope §3.7, a safety rule). The loader and splitter (#94) give the parts; nothing chooses among them yet. This task adds that choice as one deterministic, replaceable function with no Claude call, so the conversation service (T13, #98) can call it and the owner can later swap the approach if word matching does badly on the real document (scope §6.7 item 36, §7.2 question 1).

It also settles the `docs/TODO.md` entry addressed to this task: a code fence opened on a list-item line makes the splitter swallow every later heading into one part, which this selector would then skip as oversized.

## Requirements

### Functional

1. A new module `src/miles/ai/selection.py` exposes one public function:

   ```python
   def select_parts(
       message: str,
       previous_message: str | None,
       parts: Sequence[DocumentPart],
       limit: int,
   ) -> tuple[DocumentPart, ...]: ...
   ```

   `limit` is a character limit. The result holds whole parts from `parts`, never copies with cut text.
2. **Words.** Text is case-folded and split into runs of letters and digits (`[^\W_]+`). A token that is a single letter is dropped (a single digit is kept, so "Gear 2" still matches). Tokens in the common-word list are dropped. Then a trailing `s` is removed from tokens longer than three characters that don't end in `ss`, so "gear" matches "Gears". The same steps apply to messages, headings and body text.
3. **Query words** are the set of words from `message` and `previous_message` together (`None` or `""` adds none).
4. **Score** of a part = `HEADING_WEIGHT` × (distinct query words found in any heading of its `heading_path`) + `BODY_WEIGHT` × (distinct query words found in its `text`). A word in both counts for both. Repeats of a word in a part don't add to the score.
5. **Scored selection.** If at least one eligible part scores above zero: go through the parts with a score above zero in order of score, highest first, ties in document order. Take each part whose cost fits in what is left of the limit; skip, whole, each that doesn't, and carry on with the next. Parts that score zero are not taken.
6. **Fallback.** If no eligible part scores above zero: go through the parts in document order with the same take-or-skip rule and the same limit.
7. **Cost** of a part is `len(part.heading) + len(part.text)`. The sum of the costs of the chosen parts never exceeds `limit`.
8. **Eligible** parts are those with non-empty `text`. A part with only a heading is never chosen.
9. **Order out** is the order taken: score order in scored selection, document order in the fallback.
10. An empty `parts`, or a `limit` of zero or less, gives `()`. The function never raises for any strings.
11. The same inputs always give the same output. Two equal parts (repeated headings with the same text) are handled by position, not by equality.
12. **Splitter fix** in `src/miles/ai/documents.py`: a fence run that follows a list marker on the same line opens a fence. Its closing fence may be indented up to the width of the marker and its spaces, plus three.

### Non-functional

- **Pure.** `selection.py` imports only the standard library and `miles.ai.documents`. No file access, no database, no settings, no Claude call, no logging (part text is private, and scope §4.6 item 3 tests that no text is logged).
- **Speed.** Linear in the total length of the inputs. Each part is tokenised once per call. No regular expression that can backtrack badly (the open `_CLOSING_RUN` entry shows the cost of one).
- **Privacy.** Tests use invented documents only. Nothing reads `private/`.
- **Manual steps (hard rule 7).** None. The function has no UI and no setting.
- **Small footprint in shared files.** #91 and #96 are building in `src/miles/ai/` at the same time. This task adds new files and touches `documents.py` only in the fence lines.

## Proposed implementation

### New: `src/miles/ai/selection.py`

- Constants, each with a short docstring saying it is a starting value: `HEADING_WEIGHT = 3`, `BODY_WEIGHT = 1`, and `COMMON_WORDS`, a `frozenset` of about 60 English function words (articles, pronouns, prepositions, forms of be/do/have, question words, modals: for example `a an the and or but if of to in on at for with by from is am are was were be been do does did have has had i me my you your it its this that these those what which who when where why how should would could can will not no so as about`). Words that can carry meaning in a question about the system ("now", "next", "today") stay out of the list.
- A private `_words(text) -> frozenset[str]` doing requirement 2.
- `select_parts` as specified. It works on `enumerate(parts)` so ties and duplicates are settled by index.
- Module docstring states the contract, that it is the one piece to replace if selection does badly (scope §7.2 question 1), and that it never logs.

### Change: `src/miles/ai/documents.py` (fence lines only)

- Add a second pattern beside `_FENCE` for a list-item opener: up to three spaces, a marker (`-`, `*`, `+`, or one to nine digits followed by `.` or `)`), one to four spaces or tabs, then the fence run and the rest of the line. The existing rule that a backtick fence can't have a backtick in its info string applies to it too.
- Track, with the open fence, the largest indent its closer may have: 3 for an ordinary fence (today's rule), prefix width + 3 for a list-item fence. `_closes` gains that one parameter.
- Leave `_HEADING`, `_CLOSING_RUN` and the heading lines alone; #96 is changing `_CLOSING_RUN` in the same file.
- Update the `split_document` docstring by one clause.

### New: `tests/test_ai_selection.py`

Uses a synthetic document built with `split_document` (for example "Example area > Gears", "Example area > Rotation", "Meals", each with invented text). Cases:

- "what gear am I in?" returns the gears part first, and with a limit that fits only one part returns only it.
- A follow-up with no matching words ("and after that?") with a previous message about gears still returns the gears part.
- A message matching nothing gets the parts in document order up to the limit.
- A message of only common words gets the fallback.
- A heading match outranks a body match for the same word; two matching words outrank one.
- Case is ignored; "gear" matches "Gears"; "Gear 2" matches on `2`.
- The total cost never exceeds the limit, across several limits (a parametrised case, checked with requirement 7's formula).
- An oversized part is skipped whole and a smaller, lower-scoring part after it is still taken, in scored selection and in the fallback.
- Ties come out in document order; two equal parts are both returned when both fit.
- A heading-only part is never returned.
- Empty `parts`, `limit` 0 and a negative limit give `()`; `previous_message=None` and `""` give the same result.
- Calling twice gives equal results; the input sequence is not changed.
- The module imports only the standard library and `miles.ai.documents` (read with `ast`, in the style of `tests/test_ai_imports.py`).

### Change: `tests/test_ai_documents.py`

- A list-item fence with an indented closer no longer swallows later headings: `- ` and `1. ` markers, backtick and tilde fences.
- A heading inside a list-item fence still doesn't split.
- A list-item fence closed by an unindented fence line closes.
- An unclosed list-item fence runs to the end.
- `- ` followed by inline code with backticks on the same line is not a fence.
- Regression for the rule being touched: an ordinary fence is still not closed by a fence line indented four spaces.

### Docs

- `docs/architecture.md`: a short "Part selection" subsection after "System document" (contract, scoring, weights as starting values, fallback, cost, that it is the piece to replace). In the "Splitting" bullet, add the list-item fence rule. The "Known gaps" pointer stays, because other entries remain.
- `docs/TODO.md`: remove the "Before the selector is built (T10, #95)" entry only. The `_CLOSING_RUN` entry directly above it is #96's to remove, so the two PRs will conflict on those neighbouring lines; the fix is to keep both removals. The "Test gap" entry below stays: this task adds one of its four cases only because it changes that rule.

### Decisions and rejected alternatives

- **Fix the splitter here, not work around it in the selector.** The fix is about fifteen lines in one place and removes the cause. Rejected: letting the selector cut or re-split an oversized part (the issue says a part is skipped whole, not cut, and it would put Markdown knowledge in two places); leaving it (the swallowed part holds every later heading, so on such a document the selector would silently send nothing useful, and the outline would be missing headings too).
- **Module `selection.py`, not inside a `context` module.** The scope sketch puts selection in `context`, but the issue asks for a new selector module and #96 is creating the context code in parallel. A separate file avoids a clash and keeps the function replaceable.
- **Rejected: a stemming library or fuzzy matching.** A new dependency for a first version whose worth is unproven. The trailing-`s` rule covers the acceptance case.
- **Rejected: counting word repeats (TF-IDF style).** Long parts would win by length, and the result would be harder to predict and test.
- **Rejected: filling the rest of the limit with zero-score parts.** Least context is the safety rule.

## Acceptance criteria

- [ ] `select_parts` exists in `src/miles/ai/selection.py` with the signature above and is the module's only public function.
- [ ] With a synthetic document, "what gear am I in?" selects the gears part ahead of unrelated parts.
- [ ] A follow-up with no matching words still selects through the previous message.
- [ ] A message matching nothing gets the document-order fallback.
- [ ] The limit is never exceeded; an oversized part is skipped whole; the same inputs always give the same output.
- [ ] An empty parts list gives an empty result.
- [ ] `selection.py` imports only the standard library and `miles.ai.documents`, and a test checks it.
- [ ] A fence opened on a list-item line with an indented closer no longer swallows later headings, with tests; existing splitter tests pass unchanged.
- [ ] No change to `_HEADING`, `_CLOSING_RUN`, `src/miles/ai/__init__.py`, the budget service or any route.
- [ ] Tests written and passing (`npm run test`), `npm run lint` clean, CI green.
- [ ] `docs/architecture.md` and `docs/TODO.md` updated as described.
- [ ] No real or private data in tests, fixtures, the PR or docs.

## Design notes

**Flow.**

```text
message, previous_message ──▶ query words
parts ──▶ eligible (non-empty text), each with index, cost, score
any score > 0 ?
  yes ──▶ sort by (-score, index), keep score > 0 ──▶ take-or-skip under limit
  no  ──▶ document order                          ──▶ take-or-skip under limit
```

**Worked example** (weights 3 and 1). Message "what gear am I in?" gives the query word `gear`. Part "Example area > Gears" has `gear` in a heading and in its text: 3 + 1 = 4. Part "Meals", whose text mentions "gear" once: 1. Part "Example area > Rotation": 0, not taken.

**Edge cases.**

- The heading score uses the whole heading path, so a question naming a top heading gives every part under it the same heading score; document order and the limit then decide. Accepted for a first version.
- A single part larger than the limit, alone in the document, gives `()`. T13 and the outline (T11) then tell Claude what exists.
- The cost counts the heading because T11 labels each section with it. T11's wrapper tags and the outline are outside this limit; T13 owns the total.
- List-item fences: only markers indented up to three spaces are recognised. A deeper one has a closer indented four or more, which today's rule already ignores, so it can't swallow headings. A fence inside a block quote has `>` on both lines and is likewise not affected.
- An unindented fence line closes a list-item fence. Strict CommonMark would start a new fence there; closing is chosen because a wrong extra split costs less than a swallowed document.

## Assumptions

- ASSUMED: the module is `src/miles/ai/selection.py` (because the issue asks for a new selector module and #96 is creating the context module in parallel).
- ASSUMED: the splitter fix is part of this task (because `docs/TODO.md` addresses it to T10 and the fix is small and local).
- ASSUMED: an unindented fence line closes a list-item fence (because over-splitting is the safer failure for selection).
- ASSUMED: only parts that score above zero are taken in scored selection (because least context is a safety rule).
- ASSUMED: a part that doesn't fit is skipped and later parts are still tried, in both modes (because the issue says "skipped, not cut" and gives the fallback "the same limit").
- ASSUMED: the result is in the order taken, score order or document order (because that satisfies both readings of "selects the gears part ahead of unrelated parts" and is stable).
- ASSUMED: a part costs its joined heading plus its text (because both are sent, so the limit then bounds everything taken from the document).
- ASSUMED: heading-only parts are never chosen (because they carry no text and T11's outline already lists every heading).
- ASSUMED: the two messages count equally (because the scope names no separate weight for the previous message).
- ASSUMED: plurals are matched by dropping a trailing `s` only (because "gear" must match a "Gears" heading and a stemmer would be a new dependency).
- ASSUMED: `HEADING_WEIGHT = 3`, `BODY_WEIGHT = 1` and an English common-word list of about 60 words (because the issue asks for named starting values and a small constant in code).
- ASSUMED: a `limit` of zero or less returns `()` and doesn't raise (because the caller is T13 with fixed limits, and a pure function that never raises is simpler to replace).

## Open Questions

None blocks the build. For the owner, later (already scope §7.2 question 1): whether word matching is good enough on the real document, which only an owner-run check with the real key can tell.
