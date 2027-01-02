# PR #500: remember which questions have been announced

Issue #472, task T5 of epic #73 (voice and calendar). Plan: `plan/issue-472-question-announced-at.md`. Approved in the first review round.

## 1. Criticality
Criticality: med
Rated: d111e271a7e1f923f94f42f918b825f26a40a7da

- Technical risk: med. MILES upgrades the owner's real database at the next start, and this upgrade adds a column to the stored questions and fills it in on existing rows (§4.1). If it failed, MILES wouldn't start, but the upgrade is undone as a whole and a copy of the database is made first. It changes no existing value. Reverting the PR alone isn't enough, because older code refuses a newer database: one downgrade command comes first (§4.2). All that loses is the record of what was announced.
- Design decisions: low. The owner sees no difference yet (§3).
- Considered higher: high, because the migration writes to existing rows of the real database. It didn't apply: it only fills the new column, overwrites nothing, no MILES feature has raised a question yet, and no damage would remain after the downgrade.
- Criteria resting only on testing-table rows: 11 (the docs criterion; the other criteria have automated tests)

## 2. What was built

### 2.1 A mark for "already announced"
MILES will later announce its questions with a notification and speech. Without a record of what it has announced, a restart could make it repeat a question or never announce one. Each stored question now has room for the time it was announced (`announced_at` in `src/miles/db/question.py`), empty until then.

### 2.2 Finding and marking questions
The later announcer needs to ask "what is still to be announced?" and say "this one is done". `unannounced_questions` in `src/miles/ai/ask.py` gives the open questions without a mark, oldest first. It first gives every timed-out question its default, so MILES never announces one that can no longer be answered. `mark_announced` records the time. A second call keeps the first time, and an unknown question is an error, so a mistake in the caller isn't hidden. Marking never answers or closes a question.

### 2.3 Questions that already exist
The upgrade (revision `7ea6b1815d48`) marks every existing question as announced at the moment it was raised. Otherwise MILES would announce all old open questions at once when voice is first turned on.

### 2.4 Compared with the plan
Built as planned, with no divergence. The notification, speech and regular check are T11.

## 3. Design decisions
None that the owner notices: nothing calls the new functions, and Chat and the question routes behave as before. That questions are announced once, and that existing ones count as announced, was decided in the epic's scope (3.6).

The planner filled in three details that only matter to later code:

- The functions are named `unannounced_questions` and `mark_announced`.
- A question that already has an outcome can still be marked, because it may be answered between the list and the mark.
- Marking returns nothing, and updates the question's `updated_at`, as every change to a row does.

## 4. Technical notes

### 4.1 The migration
The column is added in place instead of rebuilding the table, so the table's checks and its rule against reusing ids aren't re-created and can't be lost. A test upgrades a database with a question in each state and compares every value.

### 4.2 Undoing it
Run `npm run alembic -- downgrade c67db60c36c0` with the new code, then revert. Upgrading again afterwards marks every question as announced, so one still waiting would never be announced.

### 4.3 Other branches add migrations too
PRs #342, #406, #438 and #493 each add a revision on an older parent. Two newest revisions stop MILES from starting, so whichever merges later must point its revision at the newest one. `main` has moved since this branch began, but has gained no migration, so this PR has no clash now.

### 4.4 For the announcer (T11)
Like every other operation of the ask service, both functions need the database's write lock. If another program holds it for 5 seconds they raise an error and store nothing, so the announcer must not announce a question whose mark failed.

## 5. Check before merging
- If one of the PRs in §4.3 merges first, this branch's revision has to be moved onto the new head. `npm run alembic -- heads` must show one line.
- `npm run check` exits 1 in the cloud session: 5542 backend tests passed, 7 were skipped and 2 iCloud tests failed. The builder reports that the session's network blocks Apple's calendar server and that both also fail without this change. The 1251 frontend tests and the build passed when run separately, and the reviewer reports that CI passes.

## 6. Docs updated
- `docs/architecture.md`: "Ask service" describes the mark and names the two functions.
- `docs/TESTING_AND_EVALUATION.md`: rows 1 to 7 are in section 34 with their script, row 8 in section 38. Rows 9 and 10 already existed in sections 10 and 34 and are updated. Every row that names the newest revision has the new id. Row 11 checks only this PR's docs, so it isn't copied.
- `docs/manual-tests/focus-timer-tables.md`: the newest revision's id.
- `docs/TODO.md`: how to undo this revision, the PRs that clash with it, and the note for T11 in §4.4.

## 7. Manual testing for this branch
Run in Git Bash from the worktree root. First run the setup blocks in [`docs/TESTING_AND_EVALUATION.md`](../TESTING_AND_EVALUATION.md): section 34 for rows 1 to 7 and 10, section 38 for row 8, and section 10 for row 9. Ignore `warning:` lines from uv and lines starting with `>`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Only pending questions without the mark are listed, oldest first, and a marked one is still pending | `uv run --frozen python "$TEMP/miles-issue100/probe3.py" list` | Three lines: `unannounced: [1, 2, 3, 4]`, `unannounced: [1, 4]`, `pending: [1, 2, 4]` | cli | pending |
| 2 | Marking a question twice keeps the first time | `uv run --frozen python "$TEMP/miles-issue100/probe3.py" twice` | `unchanged: True`, `unannounced: [2]` | cli | pending |
| 3 | The mark is still there after a restart | Right after the `twice` row: `uv run --frozen python "$TEMP/miles-issue100/probe3.py" restart` | `unannounced: [2]` | cli | pending |
| 4 | A question that has timed out is never listed, and gets its default | `uv run --frozen python "$TEMP/miles-issue100/probe3.py" expired` | `unannounced: []`, `('timed_out', 'b', 0)` | cli | pending |
| 5 | Marking an overdue question changes neither its status nor its answer; the next read gives it its default | `uv run --frozen python "$TEMP/miles-issue100/probe3.py" late` | `('pending', None, 1)`, then `('timed_out', 'b', 1)` | cli | pending |
| 6 | Marking an unknown question is refused and marks nothing | `uv run --frozen python "$TEMP/miles-issue100/probe3.py" unknown` | `QuestionNotFound`, `unannounced: [1]` | cli | pending |
| 7 | Upgrading a database with questions in it marks them as announced when they were raised, and a later question starts unannounced | `uv run --frozen python "$TEMP/miles-issue100/probe3.py" upgrade` | Three lines: `[('pending', 1, '2031-01-02 09:00:00'), ('answered', 1, '2031-01-04 09:00:00')]`, `unannounced: []`, `unannounced: [3]` | cli | pending |
| 8 | The announced mark isn't part of a question as the routes give it | `. "$TEMP/miles-issue101/env.sh"; start mark; py -c "from miles.ai.ask import mark_announced; from miles.config import load_settings; from miles.db import create_db_engine; mark_announced(create_db_engine(load_settings()), 1)"; curl -s "$URL/1" \| py -c "import json, sys; print(*json.load(sys.stdin))"; stop` | One line: `id source prompt kind choices default_value expires_at status answer_value answer_text answered_by resolved_at created_at matched_choice`. No `announced_at` | cli | pending |
| 9 | One step down removes only the `question.announced_at` column | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/down/miles.db"; npm run alembic -- upgrade head; show \| grep "^CREATE TABLE" \| wc -l; show \| grep -c announced_at; npm run alembic -- downgrade -1; show \| grep "^CREATE TABLE" \| wc -l; show \| grep -c announced_at; npm run alembic -- current` | `29`, `1`, then `29`, `0`, then `c67db60c36c0` | cli | pending |
| 10 | There is one Alembic head, and the revision can be undone and reapplied | `export MILES_DB_PATH="$(cygpath -m "$TEMP")/miles-issue100/revision.db"; rm -f "$MILES_DB_PATH"; for c in "heads" "upgrade head" "check" "downgrade a9771580536e" "current" "upgrade head" "current"; do npm run --silent alembic -- $c; done; unset MILES_DB_PATH` | `7ea6b1815d48 (head)` (one line only; update the ids when a revision is added), `No new upgrade operations detected.`, `a9771580536e`, `7ea6b1815d48 (head)` | cli | pending |
| 11 | `docs/architecture.md` describes the mark | `grep -cE 'The announced mark\|mark_announced. records' docs/architecture.md` | `2` | cli | pending |

### Verification run
- Skipped (--skip-verify)

The Verify stage didn't run. All eleven commands were run once in the Linux cloud session while this summary was written, with stand-ins for the Windows-only paths, and gave the expected output.

## 8. Ready to merge?
Yes, once `npm run alembic -- heads` shows one line on the merged branch. No further changes suggested.

## Cloud handoff
Issue: #472
PR: #500
Branch: feat/issue-472-question-announced-at
Base: main
Plan: plan/issue-472-question-announced-at.md
Reviewed: db75f23b0e791585c3ca2796a382043bdcdc8535
Needs Verify: none
