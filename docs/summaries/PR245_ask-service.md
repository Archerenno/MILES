# PR #245: the question table and the ask service (#100)

PR: #245. Plan: `plan/issue-100-ask-service.md`. Task T15 of epic #17.

## 1. Criticality
Criticality: med

- Technical risk: med. This is an additive migration (one new table, no existing row touched) and a new service that nothing calls until #101 and #107. If the service were wrong, a later feature would read back the wrong answer, or a default the owner never agreed to. Reverting would put that right, because no real questions are stored yet. The sharpest risk is in the merge, not the code: two Alembic heads on `main` stop MILES starting (§4.1). A follow-up commit fixes that and no data is lost.
- Design decisions: low. The owner sees no change yet (§3). The rules in §3.1 to §3.4 will be felt once #101 and #107 land.
- Considered higher: high, because this is the first storage for the owner's answers. It didn't apply: the table holds no real data yet, the module logs nothing, and nothing leaves the computer.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Asking now, reading the answer later

Some features need a decision from the owner, such as how long a break should be, but can't stand and wait for it. The owner might answer an hour later, or after MILES has restarted. Until now there was nowhere to keep such a question.

A feature can now store a question, get its id, and read the outcome whenever it likes. The question either offers 2 to 6 choices or takes free text. Every question sits in its own table, `question`, with no link to a chat, so deleting a conversation leaves it alone. The logic is in `src/miles/ai/ask.py` and the table in `src/miles/db/question.py`.

No Claude call is involved and no API key is needed. There is no screen or HTTP route yet: those are #107 and #101.

### 2.2 Understanding the typed answer

The owner can name a choice by its number, its label or its value. Upper or lower case and outer spaces don't matter. Plain code does the matching, so the same text always gives the same result. If the text names no choice, the answer is refused and the question stays open.

### 2.3 Questions that time out

A feature can give a question a timeout, and must then also give a default. Nothing runs in the background. Instead, each time anything reads, lists or answers questions, overdue ones first get their default. The stored time is the moment the question expired, so the result is the same whether MILES looked a second or a day later.

An answer and a timeout can arrive together. Each is a single database update that only works on a question that is still open, and their time tests are exact opposites. Only one can win, and the outcome never changes afterwards.

### 2.4 Compared with the plan

Built as planned, with no material divergence. The review approved it in one round and CI is green on `7e61599`. The only hand edit to the generated revision wraps three long lines. One small gap in the plan was filled by the implementation: see §4.4. One existing testing row was updated wrongly: see §5.2.

## 3. Design decisions

Nothing changes for the owner today. These rules will shape how questions feel once they appear in chat. The planner chose §3.1 to §3.3 as `ASSUMED:` lines, and they are already in `docs/TODO.md` for the owner to confirm.

- **3.1 Choices that could be confused are refused when the question is raised.** If one choice's number, label or value equals another's, the question is never stored. A list "2 / 4 / 6" is refused, because typing `2` could mean the second choice or the label "2". The feature must use labels such as "2 blocks". The alternative was a fixed order of precedence, rejected because it would sometimes pick the wrong choice silently.
- **3.2 An answer exactly at the expiry instant is late.** The default applies from that instant on.
- **3.3 Length limits.** 2,000 characters for a question, 100 for a choice's value or label, and 4,000 for an answer. All are starting values, held as constants.
- **3.4 Matching is strict.** `02`, `2.` and "two" don't name choice 2. A refusal only costs another try, while a loose match could store the wrong answer. The issue asked for exact matching; the planner settled the details.

## 4. Technical notes

### 4.1 Merge hazard: one Alembic head

Revision `e21617475b99` chains on `a9771580536e`. At the time of writing that is still the newest revision on `main`, and this branch has one head. Other sessions add tables too. If two revisions end up chained on the same parent, MILES won't start. The steps before merging are in §5.1.

### 4.2 Invisible characters

Two choice labels that differ only by an invisible character, such as a zero-width space, are accepted. They look identical on screen, so the owner can't tell which is which. Likewise, a question or free-text answer made only of invisible characters counts as non-empty, so a blank-looking one can be stored. Neither can happen until a feature builds questions from outside text. Invisible characters in choices must be refused before #18, #43 or #73 build labels from imported text (§6.2).

### 4.3 What `alembic check` doesn't cover

`alembic check` reports no new operations, but it doesn't compare CHECK constraints. A missing or wrong one would go unnoticed there. The plain SQL inserts in `tests/test_db_question.py` cover them instead, including the cases where a NULL could slip through.

### 4.4 Smaller notes

- **A question that can't be stored** (half an emoji, for example) is refused as `prompt_empty`. The name is slightly misleading, but only MILES code sees it.
- **`read_question(engine, True)` reads question 1,** because Python treats `True` as 1. Minor: no caller passes a boolean.
- **If the clock moves back** before anything has read an overdue question, that question can be answered again. A stored outcome never changes. `docs/architecture.md` records this.
- **Privacy.** The module logs nothing and its errors hold no question or answer text. A database error hides the values in its message but still carries them in `params`, and a `Question` shows its text when printed, so neither may be logged.
- **Lists have no row limit.** #101 decides whether it needs one (already in `docs/TODO.md`).
- **Undoing this PR** on an upgraded database: run `npm run alembic -- downgrade a9771580536e` with this code first, then revert. The downgrade deletes all stored questions.

## 5. What to check before merging

- **5.1 Exactly one Alembic head, just before the merge.** Fetch, bring the branch up to date with `main`, run `npm run alembic -- heads` (it must print one line), then `npm run check`. If another revision has landed, don't merge: point `down_revision` at the new head, update the revision ids and table lists in `docs/TESTING_AND_EVALUATION.md`, and send the PR back for a review. Never use `alembic merge`. After this merges, PR #217 (`eefb818b2246`) must be re-pointed at `e21617475b99`.
- **5.2 One updated testing row is wrong.** In §10 of `docs/TESTING_AND_EVALUATION.md`, "One step down removes only the activity table" still describes the previous revision. One step down now removes `question` and leaves `a9771580536e`. This is documentation only; §6.1 has the corrected row.
- **5.3 The testing section number.** The branch adds section 33. PRs #126 and #244 also add sections, so recheck the number, its heading, the contents entry and the link at merge.
- **5.4 Owner questions, not blocking.** Are §3.1, §3.2 and §3.3 right? Each can be changed later without touching stored data.

## 6. Proposed doc changes

`README.md`, `docs/architecture.md`, `docs/TESTING_AND_EVALUATION.md` and `docs/TODO.md` are already updated on this branch. Still to apply in Finish & Cleanup:

### 6.1 `docs/TESTING_AND_EVALUATION.md`

- In §10, replace the row "One step down removes only the activity table" with:

  | One step down removes only the question table | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/down/miles.db"; npm run alembic -- upgrade head; show \| grep "^CREATE TABLE" \| cut -c1-30; npm run alembic -- downgrade -1; show; npm run alembic -- current` | Thirteen `CREATE TABLE` lines, one of them for `question`. Then SQL with `CREATE TABLE` lines for `active_system`, `activity_entry`, `ai_call`, `alembic_version`, `calendar`, `calendar_event`, `calendar_source`, `conversation`, `ledger_entry`, `message`, `system` and `system_primitive` only (no `question`), the value `a9771580536e` and `DELETE FROM "sqlite_sequence";`. Then `a9771580536e` | cli |

- In the ask service section (33 today, see §5.3), add the setup for `probe2.py` and rows 6 to 11 of §7. Rows 1 to 5 are already there.
- The local verification setup needs no change.

### 6.2 `docs/TODO.md`

Add next to the other #100 entries:

> - **Refuse invisible characters in questions before #18, #43 or #73 build choice labels from imported text.** `raise_question` (`src/miles/ai/ask.py`) accepts labels that differ only by an invisible character, such as a zero-width space, and they look identical on screen. A question or a free-text answer made only of invisible characters also counts as non-empty. (From PR #245's review.)

The three owner questions (§3.1 to §3.3) are already there.

## 7. Manual testing for this branch

Rows 1 to 5 use the script that this branch already adds to section 33 of `docs/TESTING_AND_EVALUATION.md`. The other rows are new. Apart from the §10 row in §6.1, no existing row needs replacing.

Run everything in Git Bash from the worktree root, after `npm run setup`, in the order shown. All text is invented and every database is a temporary one in `$TEMP/miles-issue100`.

1. Run `unset VIRTUAL_ENV`.
2. Run the `bash` block in "33. Manual Ask Service Testing", which creates `probe.py`.
3. Run this block, which creates `probe2.py`:

```bash
cat > "$TEMP/miles-issue100/probe2.py" <<'PROBE'
# More made-up questions on a throwaway database. Usage: probe2.py names|free|lists
import sys
from datetime import timedelta
from pathlib import Path

from miles.ai import ask
from miles.config import Settings
from miles.db import base, create_db_engine
from miles.db.migrate import migrate_to_head

folder = Path(__file__).resolve().parent
(folder / "more.db").unlink(missing_ok=True)
settings = Settings(db_path=folder / "more.db", private_dir=folder / "private")
migrate_to_head(settings)
engine = create_db_engine(settings)


def ask_one(choices=None):
    return ask.raise_question(
        engine, source="made_up", prompt="An invented question?", choices=choices
    ).id


def attempt(number, text):
    try:
        q = ask.answer_question(engine, number, text)
        print(f"[{text}] -> [{q.answer_value}]")
    except Exception as error:
        print(f"[{text}] -> {type(error).__name__} {error}")


if sys.argv[1] == "names":
    choices = [
        ask.Choice("2h", "Two hours"),
        ask.Choice("1h", "One hour"),
        ask.Choice("none", "No break"),
    ]
    for text in ("1", "ONE HOUR", " 2H ", "02", "one"):
        attempt(ask_one(choices), text)
elif sys.argv[1] == "free":
    number = ask_one()
    attempt(number, "   ")
    attempt(number, "  Invented answer  ")
elif sys.argv[1] == "lists":
    since = base.utc_now() - timedelta(minutes=1)
    for _ in range(3):
        ask_one()
    attempt(1, "done")
    print("pending:", [q.id for q in ask.pending_questions(engine)])
    print("all:", [(q.id, q.status) for q in ask.questions_since(engine, since)])
engine.dispose()
PROBE
```

When finished: `rm -rf "$TEMP/miles-issue100"`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A question is answered by number, once | `uv run --frozen python "$TEMP/miles-issue100/probe.py" answer` | Four lines: `pending None None None`, `stored`, `answered 1h 2 owner`, `AnswerRefused question 1: already_resolved` | cli | ✅ auto: four lines as expected, ending `AnswerRefused question 1: already_resolved` |
| 2 | The answer is still there after a restart | Right after row 1: `uv run --frozen python "$TEMP/miles-issue100/probe.py" read` | `answered 1h 2 owner` | cli | ✅ auto: `answered 1h 2 owner` |
| 3 | Text that names no choice leaves the question open | `uv run --frozen python "$TEMP/miles-issue100/probe.py" wrong` | Four lines: `AnswerRefused question 1: no_matching_choice`, `pending None None None`, `stored`, `answered none  NONE  owner` (the typed text keeps its spaces) | cli | ✅ auto: four lines as expected; typed text shown as ` NONE ` with its spaces |
| 4 | After its timeout a question has its default, and a late answer is refused | `uv run --frozen python "$TEMP/miles-issue100/probe.py" timeout` | `pending None None None`, then about a second later `timed_out none None default` and `AnswerRefused question 1: already_resolved` | cli | ✅ auto: `pending None None None`, `timed_out none None default`, `AnswerRefused question 1: already_resolved` |
| 5 | Choices that could be confused are refused, and nothing is stored | `uv run --frozen python "$TEMP/miles-issue100/probe.py" overlap` | `the question is not valid: ambiguous_choices`, `stored questions: 0` | cli | ✅ auto: `the question is not valid: ambiguous_choices`, `stored questions: 0` |
| 6 | A choice can be named by number, label or value in any case, but not loosely | `uv run --frozen python "$TEMP/miles-issue100/probe2.py" names` | Five lines: `[1] -> [2h]`, `[ONE HOUR] -> [1h]`, `[ 2H ] -> [2h]`, `[02] -> AnswerRefused question 4: no_matching_choice`, `[one] -> AnswerRefused question 5: no_matching_choice` | cli | ✅ auto: five lines as expected; `02` and `one` refused with `no_matching_choice` |
| 7 | A free-text question refuses a blank answer, stays open, and trims the next one | `uv run --frozen python "$TEMP/miles-issue100/probe2.py" free` | Two lines: `[   ] -> InvalidAnswer the answer is not valid: empty`, `[  Invented answer  ] -> [Invented answer]` | cli | ✅ auto: blank refused with `InvalidAnswer ... empty`, then `[Invented answer]` |
| 8 | Open questions, and all recent questions, are listed oldest first | `uv run --frozen python "$TEMP/miles-issue100/probe2.py" lists` | Three lines: `[done] -> [done]`, `pending: [2, 3]`, `all: [(1, 'answered'), (2, 'pending'), (3, 'pending')]` | cli | ✅ auto: three lines as expected, `pending: [2, 3]` |
| 9 | There is one Alembic head, and the revision can be undone and reapplied | `export MILES_DB_PATH="$(cygpath -m "$TEMP")/miles-issue100/revision.db"; rm -f "$MILES_DB_PATH"; for c in "heads" "upgrade head" "check" "downgrade -1" "current" "upgrade head" "current"; do npm run --silent alembic -- $c; done; unset MILES_DB_PATH` | `e21617475b99 (head)` (one line only), `No new upgrade operations detected.`, `a9771580536e`, `e21617475b99 (head)` | cli | ✅ auto: one head `e21617475b99`, no new operations, down to `a9771580536e`, back to `e21617475b99 (head)` |
| 10 | A question survives deleting a conversation, and the ask service loads nothing that calls Claude | `uv run --frozen pytest -q tests/test_ai_ask.py -k "survives_deleting or importing_ask"` | The last line contains `2 passed` and no `failed` or `error` | cli | ✅ auto: `2 passed, 137 deselected, 1 warning` |
| 11 | All automated cases pass, including an answer and a timeout at once, no private text in logs or errors, and the database's own checks | `uv run --frozen pytest -q tests/test_ai_ask.py tests/test_db_question.py` | The last line contains `passed` and no `failed` or `error` | cli | ✅ auto: `201 passed, 1 warning` |

### Verification run

- Commit: a491ac5 · Date: 2026-12-19 · Result: PASS
- ✅ 11 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?

Ready to merge once the rows in §7 pass and the check in §5.1 is repeated just before the merge. No product code needs changing on this branch. The invisible-character work (§4.2) can wait for the first feature that builds questions from imported text.
