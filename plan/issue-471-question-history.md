# Issue #471: record questions asked, answered and timed out

## Source

GitHub issue #471 (ML-35 T4, epic #73). [Scope](epics/issue-73-voice-and-calendar/scope.md) 2.6, 2.7, 3.12, hazard 31 and the 7.1 lines on history.

## Acceptance criteria

- Each kind is tested as stored with its exact note, including "Other", free-text and default outcomes.
- A refused or repeated answer records nothing. Two reads after a timeout record it once.
- A failed history write never fails or undoes the question or the answer.
- Any other value for `via` is refused before anything is stored.
- `tests/test_activity_entries.py` and `docs/architecture.md` ("Ask service") are updated.

## Approach

- `miles.activity.entries`: add `question_asked`, `question_answered`, `question_timed_out` to `KINDS`. No migration.
- `miles.ai.ask`: call `record` after each of its own commits, with item `("question", <id>)` and the scope's note. Only ids, `source`, the kind and fixed words go in.
- `answer_question(..., via="text")`: any value but `text` or `voice` raises `ValueError` first, before even overdue questions are resolved.
- The answer is recorded as soon as its update is stored, so a failing read-back can't lose the entry.
- `_resolve_overdue` takes the resolved rows from the guarded update's `RETURNING`, so only the reader that resolved a row records it. It records them itself, which covers every caller, in id order, dated at `resolved_at`.

## Assumptions

- ASSUMED: A bad `via` raises a plain `ValueError` (because it is a caller's programming error, not something the owner typed, so it needs no HTTP mapping).
- ASSUMED: `question_asked` is dated at the question's `created_at` and `question_answered` at its `resolved_at` (because the entry should say when it happened).
- ASSUMED: Questions raised before this change get no `question_asked` entry (because only new events are recorded).
