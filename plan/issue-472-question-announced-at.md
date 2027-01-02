# Remember which questions have been announced (#472)

## Source

Issue #472 (ML-35 T5, epic #73). Scope: 2.6, 3.6 ("Noticing", "Announced once") and hazards 6, 30 and 34 of [`plan/epics/issue-73-voice-and-calendar/scope.md`](epics/issue-73-voice-and-calendar/scope.md).

## Acceptance criteria

From the issue, word for word. "Delivers":

1. A nullable `announced_at` on the `question` table, with a migration that sets it to `created_at` on rows that already exist.
2. Two functions in `miles.ai.ask`: list pending questions with no `announced_at`, oldest first; and set it for one question.

"Acceptance":

3. The migration is tested upgrading a database with existing questions, and leaves a single head.
4. The list applies overdue timeouts first, as the other reads do, so a question that has expired is never listed.
5. Setting the mark twice keeps the first time. Setting it on an unknown id raises `QuestionNotFound`. Setting it changes neither status nor answer.
6. The question routes return the same fields as before.
7. `docs/architecture.md` ("Ask service") describes the mark.

## Approach

- `miles.db.question`: add `announced_at` (`UTCDateTime`, nullable).
- New revision on the current head. It uses `ALTER TABLE ... ADD COLUMN` and `DROP COLUMN` with no batch rebuild, so the CHECK constraints and `AUTOINCREMENT` are never re-created. The backfill covers every status and leaves `updated_at` alone.
- `miles.ai.ask`: `unannounced_questions(engine)` and `mark_announced(engine, question_id)`. The mark is one `UPDATE` guarded by `announced_at IS NULL` inside `_writing`, so the first time stays, also with two callers, and a failed commit leaves nothing behind.
- `mark_announced` does not apply overdue timeouts, because it must change neither status nor answer.
- `raise_question` and the routes don't change: `QuestionOut` lists its fields by name.
- `docs/architecture.md` is drafted at Summarize, as the pipeline requires, so criterion 7 is met there.

## Assumptions

- ASSUMED: The functions are named `unannounced_questions` and `mark_announced` (because the issue names none).
- ASSUMED: A question that already has an outcome can still be marked (because it may be answered between the list and the mark, and that isn't an error).
- ASSUMED: `mark_announced` returns nothing and setting the mark updates `updated_at` (because no return value is asked for, and `updated_at` follows every change to a row).
