# PR #251: Prove the recording contract and document how later features record

Issue #234, task T12 of epic #68 (activity history).

## 1. Criticality
Criticality: LOW

- Technical risk: low. Only tests and docs change, so nothing the owner runs is different. The one risk is a guide that misleads a later feature into losing entries (§4.1). Reverting the PR would undo everything it does.
- Design decisions: low. Nothing changes for the owner (§3).
- Considered higher: med, because no automated test checks the guide's wording. It didn't apply because that criterion is about documentation, not behaviour, and row 3 checks it.
- Criteria resting only on testing-table rows: 3

## 2. What was built, compared with the plan

### 2.1 A worked example that proves recording is safe
Later features (tasks, routines and so on) will each note what the owner did in the activity history. Two parts already existed: `record`, which stores an entry, and `GET /api/activity`, which reads entries back. Nothing had shown them working together from a feature's point of view.

`tests/test_activity_contract.py` adds an invented feature to the real app, for the tests only. It saves its own action, then records it. The tests show that:

- Entries with and without a reason are stored, and can be found by kind and by day.
- The action is still saved, and answers promptly, when recording fails. The three failures tried are a missing history table, a database locked by something else, and a kind the app doesn't know.
- Recording too early, after the feature's write is sent but before it is committed, loses the entry after a short wait. The action itself still succeeds.

### 2.2 A guide for later features
The "Activity history" section of `docs/architecture.md` now has short "How to record" and "When to record" lists. The README's backend conventions carry the same rule in brief. The guide also asks each feature to test that its entries were stored, because a forgotten kind is dropped with only a log line.

### 2.3 Divergence
None. As planned, no production code changed.

## 3. Design decisions
None. The rules in the guide come from the epic's scope, and the owner sees no difference.

## 4. Technical notes

### 4.1 Risks
- **A feature that records too early loses history silently.** The owner would see gaps, with no error on screen. The guide's order rule and its "test that it was stored" rule guard against this, but nothing enforces them on future code.
- **The timing tests depend on the machine's speed.** Each allows three attempts, so one slow moment doesn't fail the check.

### 4.2 Planner assumptions
- `ASSUMED:` the guide says the reason prompt and the write routes aren't built yet, because #227 to #229 and the prompt (#232) hadn't merged. The final text names only the prompt and the route that stores its answer. It needs updating when they land.
- `ASSUMED:` each request must finish within 1.5 s. This matches the recorder's own lock test and is far below the 5 s an unbounded wait takes.

### 4.3 The test-only kind
The list of allowed kinds is imported separately by three modules, so the test replaces it in all three. A new module that imports the list needs adding there too; a comment in the test explains why.

## 5. Check before merging
Nothing beyond the table in §7. The reviewer approved in round 1.

## 6. Docs updated
- `docs/TESTING_AND_EVALUATION.md`: new section 37 with the rows below.
- `docs/TODO.md`: a reminder for #228 and #232 to update the guide.
- `docs/architecture.md` and `README.md`: already updated by the implementation; no further change.

## 7. Manual testing for this branch

Run in Git Bash from the worktree root, after `npm run setup`. The app doesn't need to be running.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The synthetic feature passes: entries are read back by kind and day, the action survives each failure, and the wrong order loses the entry | `uv run pytest -q tests/test_activity_contract.py` | `5 passed`; none fail. A warning is fine | cli | ✅ auto: `5 passed, 1 warning` |
| 2 | The app still ships only the two kinds | `uv run python -c "from miles.activity.entries import KINDS; print(KINDS)"` | `('section_opened', 'lapse')` | cli | ✅ auto: printed `('section_opened', 'lapse')` |
| 3 | The guide states the four rules later features must follow | `for s in 'commit it' 'Put free text' 'return the entry id' 'Never open the lapse log'; do grep -F "$s" docs/architecture.md; done` | Four lines, in this order: commit the action before calling `record`; free text only in `note`; return the entry id if the UI should offer the reason prompt; never open the lapse log for the owner | cli | ✅ auto: four matching lines, in the expected order |

### Verification run
- Commit: 1030756 · Date: 2026-12-22 · Result: PASS
- ✅ 3 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation
Ready to merge once Verify has run the table. No further changes suggested.
