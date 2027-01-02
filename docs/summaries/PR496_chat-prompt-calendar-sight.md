# PR #496: Let the chat prompt say whether the calendar can be seen

Issue #469 (ML-35 T2, epic #73). Plan: `plan/issue-469-chat-prompt-calendar-sight.md`. Reviewed in one round, approved at 1f3937f.

## 1. Criticality
Criticality: med
Rated: 1f3937fd3a296d501a171b993db6c6baac226ea7

- Technical risk: med. It changes the instructions every chat message is sent with and the two functions behind every send and retry. One acceptance criterion, the architecture guide, has no automated test. If the wording were wrong, MILES could claim to know the calendar when it doesn't, or the reverse. Nothing passes a calendar yet, so chat behaves as before (§4.1). It stores nothing, and reverting the PR would put everything right.
- Design decisions: low. Nothing the owner sees changes (§3).
- Considered higher: no. Nothing would remain broken after a revert, and MILES answering from the calendar first works end to end in the next task (T3), not here.
- Criteria resting only on testing-table rows: row 7 (the architecture guide describes the argument)

## 2. What was built

**The problem.** MILES's standing instructions say flatly that it can't see the owner's calendar. The next task of epic #73 will send it today's and tomorrow's events, and that sentence would then be false: MILES might deny having what is in front of it. The sentence therefore has to depend on whether the calendar was really sent.

**When the calendar can't be seen.** This is the default and the only case in use today. The instructions are word for word what they were.

**When it can be seen.** "You can't see the owner's calendar or their tasks" becomes "You can't see the owner's tasks", and one paragraph is added. It tells MILES:

- which days the events cover (today, or today and tomorrow), and when the calendar was last updated, so it can judge how fresh they are
- that an event marked free doesn't block time
- that it can't see any day without a section, so a missing day isn't taken for an empty one
- that an earlier reply may say the calendar couldn't be seen, so it isn't confused by its own past answer
- only when a source had a problem: that some calendars may be missing, and to say so when an answer depends on it

**How it is passed in.** A small value, `CalendarSight` in `src/miles/ai/context.py`, holds two yes/no facts and a time. Sending a message and retrying one (`send_message` and `retry_message` in `src/miles/ai/conversation.py`) both accept it and hand it to `build_prompt`, which writes the wording.

**Compared with the plan.** No divergence. The issue listed "covered days" in the value; it holds only "is tomorrow covered too", as the plan assumed (§4.2).

## 3. Design decisions

None that the owner can notice yet. The rule that free events don't block time is the owner's own, from the scope. The new wording takes effect with T3.

## 4. Technical notes

### 4.1 Nothing uses it yet

The chat routes don't pass a calendar. Until T3 does, MILES keeps saying it can't see it.

### 4.2 Assumptions made by the planner

- Unseen is "no value", and a value always means today is covered, because the scope treats a calendar without today as unseen. An impossible state can't be built, but the caller must pass nothing when today isn't covered.
- The update time is in local time, like the current time in the prompt, and is shown with its date, because the update may be from an earlier day. If T3 passed UTC, MILES would state the wrong update time. Nothing checks this.
- "Free events don't block time" is worded "An event marked free doesn't block time", to match how the events will be marked.

### 4.3 Event text can't become an instruction through this

An invite can contain anything, including text written as an order. The value holds no text, and the paragraph is fixed wording plus the date and time, so nothing from an event gets into MILES's instructions this way. The events travel separately, as marked data. A test checks both the value's types and the result.

### 4.4 Risks for T3

- The wording and the events are passed separately, and nothing checks that they agree. If T3 passed one without the other, MILES would describe events it wasn't sent, or deny ones it was.
- The value isn't stored with the message. A retry that leaves it out tells MILES the calendar can't be seen (row 6).
- The tests prove what MILES is told, not that Claude follows it.

## 5. For the human to check

- Nothing needs checking before merging. Once T3 is in, ask about today in the real chat and see whether the answers respect the new wording.
- CI passed for backend and frontend at 1f3937f. In the cloud session, two iCloud tests fail because its proxy refuses iCloud's address. The builder reports the same failures without this change, and `docs/TODO.md` already records the cause.

## 6. Docs updated

- `docs/architecture.md`: "Prompt assembly" and "Conversation service" describe the new argument (an acceptance criterion).
- `docs/TODO.md`: the item on the calendar wording now covers only what is left, which is passing the value from the chat routes.
- `docs/manual-tests/chat-calendar-wording.md` (new): the rows below, with their setup script.
- `docs/TESTING_AND_EVALUATION.md`: section 72 and its Contents line, pointing to that file.

## 7. Manual testing for this branch

First run the setup block in [`docs/manual-tests/chat-calendar-wording.md`](../manual-tests/chat-calendar-wording.md) from the worktree root, and run the rows in the same window. A `warning:` line from uv can be ignored.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The default is unseen, with the wording as before | `uv run --frozen python "$W/probe.py" unseen` | Two lines. First: `You can't see the owner's calendar or their tasks, apart from any notes, reminders, lists and copied work tickets in the data sections.` Then `mentions calendar_events: False` | cli | pending |
| 2 | Today and tomorrow seen | `uv run --frozen python "$W/probe.py" both` | The first line starts `You can't see the owner's tasks, apart from` and doesn't mention the calendar. The second starts `The data sections of kind "calendar_events" hold the events in the owner's calendar for today and tomorrow, one section per day. The calendar was last updated on Thursday 17 December 2026, 09:07. An event marked free doesn't block time. You can't see the calendar for a day that has no such section.` It ends `which was true when it was written.` | cli | pending |
| 3 | Only today seen | `uv run --frozen python "$W/probe.py" today` | As row 2, but the second line says `the owner's calendar for today, one section per day`, and `tomorrow` appears nowhere | cli | pending |
| 4 | Some calendars may be missing | `uv run --frozen python "$W/probe.py" incomplete` | As row 2, but the second line ends `Some calendars may be missing from these sections, so say that when an answer depends on it.` | cli | pending |
| 5 | Event text stays out of the system prompt | `uv run --frozen python "$W/probe.py" inject` | `in the system prompt: False`, then `in the final turn: True` | cli | pending |
| 6 | Sending and retrying both pass the value to Claude's request, and leaving it out on a retry means unseen | `uv run --frozen python "$W/probe.py" service` | Exactly `send: seen`, `failed send: seen`, `retry with it: seen`, `failed send: seen`, `retry without it: unseen` | cli | pending |
| 7 | The architecture guide describes the argument in both sections | `grep -nE '^### (Prompt assembly\|Conversation service)\|^- \*\*Calendar( wording)?\.\*\*' docs/architecture.md \| cut -c1-60` | Four lines, in this order: the heading `### Prompt assembly`, a line starting `- **Calendar wording.**`, the heading `### Conversation service`, a line starting `- **Calendar.**` | cli | pending |

### Verification run

- Skipped (--skip-verify: this is a cloud run; /autoship-land can still run Verify on the laptop)

## 8. Ready to merge?

Yes. The change does what the issue asks, chat behaves as before until T3, and a revert is clean. No further changes suggested.

## Cloud handoff
Issue: #469
PR: #496
Branch: feat/issue-469-chat-prompt-calendar-sight
Base: main
Plan: plan/issue-469-chat-prompt-calendar-sight.md
Reviewed: fac6eafb854f6f492c5ac3a984fcfdef2c9aca2b
Needs Verify: none
