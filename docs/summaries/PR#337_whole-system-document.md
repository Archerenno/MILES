# PR #337: Chat sends the whole system document when it fits

Issue: [#324](https://github.com/Archerenno/MILES/issues/324). Plan: `plan/issue-324-whole-system-document.md`. Reviewed commit: 9980a4d, approved in round 1.

## 1. Criticality
Criticality: med

- Technical risk: med. The change spans the budget limits, part selection and the conversation service, which every chat message goes through. If it were wrong, replies could miss a rule or cost slightly more. Reverting the PR would put both right: no stored data, schema, dependency or new outside service is involved.
- Design decisions: med. Chat, a core part, now normally answers from the whole system document instead of a few matching parts (§3.1). The owner will notice better-informed replies but uses chat in the same way.
- Considered higher: high, on both axes. Technical: more personal text goes out per message, and a revert can't recall text already sent, but it goes to the same Claude API that already receives parts of this document, not to a new service. Design: it replaces the chat core's earlier "send the least" rule, but chat's model is unchanged, and the owner's issue asked for exactly this.
- Criteria resting only on testing-table rows: none

The "docs match" criterion has no automated test. The reviewer read the docs, and I searched them for the old limit and wording (§7).

## 2. What was built

### 2.1 The whole document is sent when it fits
MILES used to pick parts of the system document by matching words in the question. A question that didn't use a rule's own words could get an unrelated part, and the reply then couldn't use the right rule.

Now MILES first checks whether every part that has text fits the limit. If so, it sends them all, in document order, whatever the question says. If not, word matching chooses the parts exactly as before. The list of headings (the outline) is still sent either way. The check is `parts_to_send` in `src/miles/ai/selection.py`; the word matching, `select_parts`, is unchanged.

### 2.2 A larger limit, except past the monthly cap
The normal limit rises from 24,000 to 40,000 characters, so a longer document can go whole. Past the monthly cap the limit stays at 8,000 and parts are always selected. A `whole_document` flag on the limits in `src/miles/ai/budget.py` records this, so the conversation service doesn't check the budget state itself.

### 2.3 Planned vs. built
No divergence from the plan.

## 3. Design decisions

### 3.1 Replies draw on the whole document
- **Component:** chat's use of the system document, which is core.
- **Before:** MILES saw the outline and the parts that shared words with the question.
- **After:** below the cap, MILES sees everything in a document of up to 40,000 characters. That count includes headings and 150 characters added per part.
- **Alternatives:** the chat core scope (issue #17) rejected sending the whole document, because it treated sending the least as a safety rule. Issue #324 reverses that because word matching left out rules that mattered.
- **Who chose:** the issue.

### 3.2 Past the cap, parts are always selected
Even a document that would fit in 8,000 characters is selected from once the cap is reached. Replies can then miss a rule, as they could before this PR. The alternative is to send a small document whole there too. The planner chose this as an `ASSUMED:`, reading the issue's "as before" literally, and because it sends the least.

### 3.3 The `from:` line gets long
The line under a reply still lists every heading that was sent. For a whole document, that is every heading with text, so it no longer shows which part an answer came from. A shorter form would be a UI change, which the issue doesn't ask for. The planner chose this as an `ASSUMED:`.

## 4. Technical notes
- **System prompt.** One sentence changed from "You are given only some parts" to "You may be given only some parts", because the old one would be false for a whole document (planner's `ASSUMED:`).
- **One long section can switch selection back on.** The fit is all or nothing. One character over the limit means word matching for every question, so replies could start missing rules after an edit makes the document longer. Nothing in the UI says that this has happened.
- **Cost.** A full 40,000 characters is about 13,300 tokens, or about NZ$0.0025 of input per message on Haiku at the prices in `miles.ai.pricing`. The monthly cap still applies. The largest request the tests build grows from about 52,000 to 67,000 characters.
- **Unknown bills.** When a call times out, the logged estimate can be too low by about 5 US cents on Sonnet or 0.3 on Haiku (previously 4 and 0.2). `docs/architecture.md` is updated.

## 5. What to check before merging
- Whether §3.2 and §3.3 are what you want. Both are recorded in `docs/TODO.md`, so they can also be settled later.
- That your real document fits. I didn't open it. The issue's cost line uses 27,000 characters, which would fit unless it has very many parts.
- Whether replies are better on the real document with real Claude. All tests use invented text and a fake Claude.

## 6. Manual testing for this branch

Rows 1 to 3 use the script in section 24 of `docs/TESTING_AND_EVALUATION.md`, rows 4 to 8 the one in section 31, and rows 9 to 12 the one in section 22. Create each script as its section says, and run from the worktree root in Git Bash.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A document that fits is sent whole, in order, for a question that matches only some parts | `uv run --frozen python "$TEMP/miles-issue95/probe.py" send "what gear am I in?" "" 614` | `['Example area > Gears', 'Example area > Rotation', 'Meals']` | cli | pending |
| 2 | A document that fits is sent whole for a question that matches nothing | `uv run --frozen python "$TEMP/miles-issue95/probe.py" send "zebra quartz" "" 614` | `['Example area > Gears', 'Example area > Rotation', 'Meals']` | cli | pending |
| 3 | One character over the limit, the parts are selected as before | `uv run --frozen python "$TEMP/miles-issue95/probe.py" send "what gear am I in?" "" 613` | `['Example area > Gears', 'Meals']` | cli | pending |
| 4 | A chat question sends the outline and the whole document, and stores every heading sent | `uv run --frozen python "$TEMP/miles-issue98/probe.py" ask` | An outline section, then one `system_document` section holding `Gear 1 is slow.` and one holding `Swap the boxes. I don't mind.`. The `row 2 miles` line ends in `["Example area > Gears", "Example area > Rotation"]` | cli | pending |
| 5 | A retry after a failed call also sends the whole document | `uv run --frozen python "$TEMP/miles-issue98/probe.py" fail` | `send -> failed ai_unreachable`, later `retry -> answered None`, then a `row 2 miles` line ending in `["Example area > Gears", "Example area > Rotation"]`. The last line is `requests: 2` | cli | pending |
| 6 | Caller-supplied text is still sent only as data beside the whole document | `uv run --frozen python "$TEMP/miles-issue98/probe.py" extra` | `in the final turn: 1`, `in the system prompt: False`, three lines ending in `-> ValueError`, and a `row 2 miles` line naming both headings | cli | pending |
| 7 | A document over the limit is cut to 40,000 characters, or 8,000 past the cap | `uv run --frozen python "$TEMP/miles-issue98/probe.py" limits` | `earlier turns 12 outline True parts 85 output 2000 told of the cut: True`, then `earlier turns 4 outline True parts 17 output 1000 told of the cut: True` | cli | pending |
| 8 | Past the cap, parts are selected even though the document fits | `uv run --frozen python "$TEMP/miles-issue98/probe.py" words` | `["Example area > Gears", "Example area > Rotation"]` (nothing matched), then `["Example area > Gears"]` | cli | pending |
| 9 | Just under 80% of the cap, the document limit is 40,000 | `uv run python "$TEMP/miles-issue91/probe.py" status 23999999 off` | `normal 79% spend=23.999999 cap=30`, then `limits 12 6000 40000 2000` | cli | pending |
| 10 | At the 80% warning, the limit is still 40,000 | `uv run python "$TEMP/miles-issue91/probe.py" status 24000000 off` | `warning 80% spend=24.000000 cap=30`, then `limits 12 6000 40000 2000` | cli | pending |
| 11 | Just under the cap with the hard stop on, the limit is still 40,000 | `uv run python "$TEMP/miles-issue91/probe.py" status 29999999 on` | `warning 99% spend=29.999999 cap=30`, then `limits 12 6000 40000 2000` | cli | pending |
| 12 | Past the cap, the limit is still 8,000 | `uv run python "$TEMP/miles-issue91/probe.py" status 45300000 off` | `degraded 151% spend=45.300000 cap=30`, then `limits 4 2000 8000 1000` | cli | pending |
| 13 | On the real document, replies use the right rules | Row O2 in section 51 of `docs/TESTING_AND_EVALUATION.md`, with your own key | The reply fits your system, and `context_headings` names every part with text if the document fits | human | 👤 human |

### Verification run
- Skipped (--skip-verify)

While writing this summary I ran the commands in rows 1 to 12 on Linux, and the output matched. That was not a Verify run, so the rows stay `pending`.

## 7. Docs updated
- `docs/TESTING_AND_EVALUATION.md`, section 24: corrected the intro (the reviewer's fix), and added a `send` mode and three rows for the whole-document rule.
- `docs/TESTING_AND_EVALUATION.md`, section 51: row O2 now says which headings to expect.
- `docs/TODO.md`: the item on judging part selection says when selection still runs, and a new item holds the two choices in §3.2 and §3.3.
- Already updated by the implementation: `README.md`, `docs/architecture.md`, `docs/TODO.md` (size limits), and sections 22 and 31 of the testing doc.

## 8. Ready to merge? / Suggested further changes?
Ready to merge. No changes are needed first. A possible follow-up is a shorter `from:` line when the whole document was sent (§3.3).

## Cloud handoff
Issue: #324
PR: #337
Branch: feat/issue-324-whole-system-document
Base: main
Plan: plan/issue-324-whole-system-document.md
Reviewed: f5ce70d3e9efb5fbdb8270d1ad86dce87847c9d8
Needs Verify: none
