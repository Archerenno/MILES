# Let the chat prompt say whether the calendar can be seen

## Source

Issue #469 (ML-35 T2, epic #73). Scope `plan/epics/issue-73-voice-and-calendar/scope.md` 2.2, 2.3, 3.4 ("The system prompt") and hazards 15, 16, 35.

## Acceptance criteria

- The pinned tests in `tests/test_ai_context.py` and `tests/test_api_chat.py` pass unchanged for the unseen case.
- Tests cover seen with both days, seen with today only, and incomplete.
- No event text can reach the system prompt through the new value.
- `send_message` and `retry_message` pass the value through to the recorded Claude request.
- `docs/architecture.md` "Prompt assembly" and "Conversation service" describe the argument.

## Approach

- `src/miles/ai/context.py`: add `CalendarSight` (`tomorrow`, `as_of`, `incomplete`) and `KIND_CALENDAR_EVENTS`. `build_prompt` takes `calendar: CalendarSight | None = None`; `None` is unseen. Today is always covered when there is a value, because the scope makes an uncovered today unseen, so that state can't be built.
- Unseen leaves `_SYSTEM_PROMPT` untouched. Seen swaps "calendar or their tasks" for "tasks" in that one sentence and appends one paragraph of fixed sentences, as the `_STATE_REASONS` and outline notes are appended.
- The paragraph is built only from fixed text, the two booleans and the numbers of `as_of`, formatted like the date line.
- `src/miles/ai/conversation.py`: pass the value from `send_message` and `retry_message` through to `build_prompt`.
- The `docs/architecture.md` wording is drafted at Summarize and committed at Finish, as the pipeline requires for permanent docs.

## Assumptions

- ASSUMED: unseen is `calendar=None`, and a `CalendarSight` has no `today` field (because a seen calendar always covers today, per scope 3.4).
- ASSUMED: `as_of` is given in local time, like `now`, and the prompt shows its date and time to the minute (because the update may be from an earlier day).
- ASSUMED: "free events don't block time" is worded as "An event marked free doesn't block time" (because scope 3.4 marks those events "free").
