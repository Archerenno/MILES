# MILES v0 voice and calendar (ML-35): Tasks

Scope: plan/epics/issue-73-voice-and-calendar/scope.md

Waiting on the owner: T22 is blocked until Q1 (the speech engine) is answered, and no task depends on it. T16 needs the owner at the laptop for about five minutes, and no task depends on it. T14 needs the owner's eye on a screenshot; only T21 comes after it.

## T1: Calendar brief: today's and tomorrow's events as short, safe text, with what MILES can and can't see
- Depends on: none
- Risk: low
- Issue: #468

### Description
The pure calendar logic behind "MILES knows today's calendar". It returns plain values that T3 turns into prompt sections. Nothing calls it yet. Scope 3.4 ("The brief", "Sight", "Sections", "Size").

Delivers, in `miles.calendar`:
- A function that takes an open session, the calendar service and a zone, reads `list_events` for today to today + 2 days and `CalendarService.status`, and returns up to two (label, text) pairs plus the sight: covered days, `incomplete`, `as_of`.
- One line per event, with line breaks and control characters in every field turned into single spaces. A covered day with no events says "No events.".
- Trimming to 6,000 characters, labels included, in the scope's order. It never raises because of size.

Acceptance:
- Today uncovered gives the unseen sight and no sections: nothing configured, never pulled, failed first sign-in, or dates outside the covered range.
- `not_configured` never makes the sight incomplete; any other state but `ok` does. Events from an earlier successful pull still count after a failed one.
- `as_of` is the oldest success among the covering sources.
- Tests cover each trimming step, the "N more events not shown" line, an event spanning both days, all-day, free, tentative and needs-action events, and a description that tries to imitate another event's line.
- `tests/test_calendar_imports.py` still passes.
- `docs/setup/calendar-credentials.md` no longer says iCloud is deferred.

### Start prompt
Plan one PR that adds the calendar brief for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.5, 2.10, 3.4, and hazards 11 to 13.

Key files: `src/miles/calendar/events.py` (`list_events`, `local_today`), `service.py` (`SourceStatus`, `CalendarStatus`), `text.py`, `localtime.py`; `tests/test_calendar_events.py`, `tests/test_calendar_service.py`, `tests/fake_calendar.py`.

Constraints:
- `miles.calendar` can't import `miles.ai`, so return plain values, not `DataSection`.
- `covered_end` may be inclusive or exclusive: check before comparing days.
- Never start a pull. Never log event text. Invented events only in tests.

Not in this task: the system prompt wording and the `calendar` argument (T2); calling the brief from chat (T3).

## T2: Let the chat prompt say whether the calendar can be seen
- Depends on: none
- Risk: med
- Issue: #469

### Description
Makes the fixed "You can't see the owner's calendar" sentence conditional. Nothing passes a seen calendar yet, so the prompt is unchanged in use until T3. Scope 3.4 ("The system prompt").

Delivers:
- A small value type in `miles.ai` for the sight: covered days, when last updated, whether incomplete. Only booleans, day names and a time.
- An optional `calendar` argument, default unseen, on `build_prompt`, `send_message` and `retry_message`.
- Unseen: today's sentence, word for word.
- Seen: the tasks half stays. The calendar half becomes fixed sentences covering what the `calendar_events` sections hold, when they were updated, that free events don't block time, that a day without a section can't be seen, that some calendars may be missing (only when incomplete), and that an earlier reply may have said the calendar couldn't be seen.

Acceptance:
- The pinned tests in `tests/test_ai_context.py` and `tests/test_api_chat.py` pass unchanged for the unseen case.
- Tests cover seen with both days, seen with today only, and incomplete.
- No event text can reach the system prompt through the new value.
- `send_message` and `retry_message` pass the value through to the recorded Claude request.
- `docs/architecture.md` "Prompt assembly" and "Conversation service" describe the argument.

### Start prompt
Plan one PR that makes the chat system prompt's calendar wording conditional, for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.2, 2.3, 3.4 ("The system prompt"), and hazards 15, 16 and 35.

Key files: `src/miles/ai/context.py` (`_SYSTEM_PROMPT`, `_STATE_REASONS`, `_system_prompt`, `build_prompt`), `src/miles/ai/conversation.py` (`send_message`, `retry_message`, `_answer`, `_call_and_store`), `tests/test_ai_context.py`, `tests/test_ai_conversation.py`.

Constraints:
- Follow the `_STATE_REASONS` pattern for conditional sentences.
- `miles.ai` can't import `miles.calendar`, so it defines the value's shape itself.
- Don't change the extra-section limits or the `reply_in_progress` refusal.
- Open branches also change these files: keep the diff small.

Not in this task: building the calendar text (T1); the chat turn that passes a real value (T3).

## T3: Answer every chat message with today's and tomorrow's calendar
- Depends on: T1, T2
- Risk: high
- Issue: #470

### Description
The first point where typed chat knows the owner's day, and where real calendar events are first sent to Claude. Delivers "Done when" D3, and the calendar half of D1. Scope 3.3.

Delivers:
- The "chat turn" in `miles.api`: open a session, build the brief (T1), close the session, then call `send_message` or `retry_message` with the sections and the sight. It becomes their only caller.
- Both chat routes use it. Request and response bodies don't change.
- A test app with the fake Claude and the fake calendar together, since no fixture has both.

Acceptance:
- With events today, the recorded Claude request holds the system document and the day's events as marked `calendar_events` sections, and the stored reply is advisory.
- With no calendar configured, MILES still answers, no calendar section is sent, and the prompt says it can't see the calendar (D3).
- A calendar full of long descriptions never causes a 500 (hazard 12).
- A retry sends the calendar as it is at retry time.
- No session is open while Claude answers, and a message never starts a calendar pull.
- An event whose text holds an instruction appears only inside its marked section.
- By-hand rows in `docs/manual-tests/` for `npm run real-claude`: no calendar (D3), and invented events with one holding an instruction.
- The two `docs/TODO.md` items on the calendar sentence and the section limits are removed. `docs/architecture.md` covers the chat turn and that events go to Claude.

### Start prompt
Plan one PR that sends the calendar with every chat message, for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 1.3, 2.2, 2.4, 2.12, 3.3, 3.4, and hazards 11 to 15 and 35.

Key files: `src/miles/api/chat.py`, `src/miles/api/deps.py`, the brief from T1, `src/miles/ai/conversation.py`, `tests/conftest.py` (`ai_app`, `calendar_app`), `tests/real_claude_server.py`, `tests/test_api_chat.py`.

Constraints:
- The function must be callable without an HTTP request, because voice calls it from a worker thread in T9.
- No exception text or event text in logs.
- Rebase first: open branches change `api/chat.py`.

Not in this task: anything in `miles.voice`; a "from: calendar" line under replies; calendar in `GET /api/chat/status`; deciding per question whether to send events.

## T4: Record questions asked, answered and timed out in the activity history
- Depends on: none
- Risk: med
- Issue: #471

### Description
Gives the owner a record of what MILES asked and how it was answered. Scope 3.12. It works for typed answers straight away; voice uses it from T12.

Delivers:
- Three new kinds in `KINDS`: `question_asked`, `question_answered`, `question_timed_out`.
- `miles.ai.ask` records them after its own commit, so every caller is covered. The item is `("question", <id>)`.
- `note` in the scope's fixed format: source, kind, and for answers `via` and choice, other or free_text. Never the prompt, a label or an answer.
- `answer_question(..., via="text")`, which also accepts `"voice"`.
- `_resolve_overdue` reports which rows it resolved, so each timeout gets one entry, dated when it expired.

Acceptance:
- Each kind is tested as stored with its exact note, including "Other", free-text and default outcomes.
- A refused or repeated answer records nothing. Two reads after a timeout record it once.
- A failed history write never fails or undoes the question or the answer.
- Any other value for `via` is refused before anything is stored.
- `tests/test_activity_entries.py` and `docs/architecture.md` ("Ask service") are updated.

### Start prompt
Plan one PR that records question history, for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.6, 2.7, 3.12, hazard 31, and the 7.1 lines on history.

Key files: `src/miles/ai/ask.py` (`raise_question`, `answer_question`, `_resolve_overdue`, `_writing`), `src/miles/activity/entries.py`, `src/miles/activity/recorder.py` (`record`), `tests/test_ai_ask.py`, `tests/test_activity_entries.py`.

Constraints:
- `record` is called after the caller's commit and never raises. No migration is needed.
- The set of rows resolved must come from the guarded update itself, so that two readers at once can't both record one timeout.
- Question text is private: it never goes in a note, a log line or an error.

Not in this task: a dismissed state, or whether an answer was acted on (out of scope); the `announced_at` column (T5), which also changes `ask.py` but is independent; voice answers (T12).

## T5: Remember which questions have been announced
- Depends on: none
- Risk: med
- Issue: #472

### Description
The stored mark that lets MILES announce each question exactly once, even across a restart. T11 uses it. Scope 3.6 ("Announced once").

Delivers:
- A nullable `announced_at` on the `question` table, with a migration that sets it to `created_at` on rows that already exist.
- Two functions in `miles.ai.ask`: list pending questions with no `announced_at`, oldest first; and set it for one question.

Acceptance:
- The migration is tested upgrading a database with existing questions, and leaves a single head.
- The list applies overdue timeouts first, as the other reads do, so a question that has expired is never listed.
- Setting the mark twice keeps the first time. Setting it on an unknown id raises `QuestionNotFound`. Setting it changes neither status nor answer.
- The question routes return the same fields as before.
- `docs/architecture.md` ("Ask service") describes the mark.

### Start prompt
Plan one PR that adds `question.announced_at` and its two functions, for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.6, 3.6 ("Noticing", "Announced once"), and hazards 6, 30 and 34.

Key files: `src/miles/db/question.py`, `src/miles/ai/ask.py` (`pending_questions`, `_resolve_overdue`, `_writing`), `src/miles/migrations/versions/`, `tests/test_db_question.py`, `tests/test_ai_ask.py`, `tests/test_api_questions.py`.

Constraints:
- Several open branches add migrations: rebase onto the current head just before merge.
- SQLite: check that the existing CHECK constraints and indexes on `question` survive the migration.
- `raise_question` keeps its signature and signals nobody.

Not in this task: the 2-second poll, notifications and speech (T11); history entries (T4), which also change `ask.py` but are independent.

## T6: The voice package: settings, the five ports and their "absent" versions
- Depends on: none
- Risk: med
- Issue: #473

### Description
The shared contract that lets the voice logic, each Windows piece and the speech engine be built separately. Nothing starts yet. Scope 3.1, 3.2, 3.5 (audio format), 3.9 and 3.10.

Delivers:
- `miles.voice` with five interfaces: `KeyListener`, `Recorder`, `Transcriber`, `Speaker`, `Notifier`, and `TranscriberUnavailable` (`not_installed`, `model_missing`).
- An "absent" version of each. The absent transcriber raises `TranscriberUnavailable`.
- One factory that picks the ports for this platform through the Windows adapter module. Every port is absent for now; T15, T17, T18, T19 and T22 each replace one. A port that fails to start becomes absent with a notice code.
- `MILES_VOICE`, `MILES_VOICE_KEY` and `MILES_VOICE_KEY_MODE`, with defaults false, `copilot` and `hold`. A bad key or mode stops MILES at start with the existing settings message.
- `miles.win32` turned from a module into a package with no change in behaviour, so that T15 and T17 can add to it separately.
- Fake ports for tests.

Acceptance:
- A copied import guard test for `miles.voice`. Only its adapter module may import `miles.win32`, and it's loaded only on Windows with voice on.
- `tests/test_no_toplevel_webview.py` and all the tests that fake `win32` pass.
- Key parsing is tested for `copilot`, modifiers plus a key, and bad values.
- The fake servers have voice off whatever `.env` says.
- `.env.example`, the settings count, and the dependency table and rule in `docs/architecture.md` are updated.

### Start prompt
Plan one PR that lays the foundation of `miles.voice`, for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.8 to 2.10, 2.12, 3.1, 3.2, 3.5, 3.9, 3.10, and hazards 9, 10 and 29.

Key files: `src/miles/config.py`, `.env.example`, `src/miles/win32.py`, `tests/test_config.py`, `tests/test_calendar_imports.py` (guard to copy), `tests/fake_claude_server.py` (`fake_settings`).

Constraints:
- `miles.config` can't import `miles.voice`, so the key parser must be usable from config. `miles.win32` imports neither.
- Each port needs a start and a bounded stop. The listener delivers "down" and "up"; the recorder returns 16 kHz mono 16-bit PCM; the speaker can be cut off at once; the transcriber reports ready, not_installed or model_missing.
- No new Python package.

Not in this task: the state machine (T8), starting voice in the app (T9), and any real Windows piece or engine.

## T7: Decide by rule whether spoken words answer a question or are a chat message
- Depends on: T6
- Risk: low
- Issue: #474

### Description
The pure function that keeps a spoken answer from reaching the wrong question, or Claude. T12 connects it. Scope 3.7.

Delivers `interpret(transcript, current_question | None)` in `miles.voice`, which gives one of: message, answer (text, other), or unmatched (hint). It takes a plain question shape defined in `miles.voice`.

Acceptance, with tests for every rule in 3.7:
- No pending question: always a message, even "two" or "answer yes".
- The "answer" prefix, for free-text and choice questions, including an unmatched choice.
- For a choice question: digits, "one" to "seven", "first" to "seventh", one leading filler word, and a whole label ignoring punctuation.
- A number always means the position, even when a label is a number. Positions outside the choices plus "Other" don't match.
- "Other" with words gives `other=True`. "Other" alone, or by its position, is unmatched with its own hint.
- A label matching two choices once punctuation is removed isn't an answer.
- Anything else is a message, including "to", "for" and "the second one, I think".
- For every matched choice, the text passed on is accepted by `answer_question` as that same position. A test proves this against the real ask service.

### Start prompt
Plan one PR that adds the utterance rules for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.6, 3.7, and hazards 8, 17 and 36.

Key files: the `miles.voice` package from T6; `src/miles/ai/ask.py` (`_match`, `_picks_other`, `_key`, `OTHER_LABEL`) to read, not change.

Constraints:
- `miles.voice` can't import `miles.ai`. The test that compares with the real ask service lives in `tests/`.
- Deterministic: never call Claude, and no fuzzy matching.
- Keep the owner's own wording for free text and "other" answers: normalise only for matching, not for what is stored.
- If the scope's rules leave a case open (for example, "answer" with nothing after it), choose unmatched and record it as `ASSUMED:`.

Not in this task: tracking the current question and speaking the hints (T11, T12); any change to `answer_question`.

## T8: The voice turn: key, record, transcribe, send, speak
- Depends on: T6
- Risk: med
- Issue: #475

### Description
The state machine at the centre of voice, built and tested against fake ports. T9 starts it in the app. Scope 3.5.

Delivers `VoiceService` in `miles.voice`:
- States `idle`, `listening`, `transcribing`, `thinking` and `speaking`, on its own worker thread. `waiting` comes in T10.
- Hold and toggle modes. A key press stops speech at once. In any other busy state it is ignored with a busy tone.
- Under 300 ms is dropped; recording stops by itself at 60 seconds.
- An empty transcript, a missing engine and every failure or refusal code gets a fixed spoken sentence. Words that couldn't be sent are kept as `unsent_text` until the next utterance, including when a reply is in progress.
- The chat turn is a callable with a plain result type, and each message gets a new `client_token`.
- A snapshot of the 3.8 status fields, including `chat_rev` and `questions_rev`.
- Start, stop and busy tones through `winsound`, imported inside the function.
- `stop()`, which ends recording and speech within a bounded time.

Acceptance:
- With fakes, a hold gives one chat call and its reply is spoken. The same in toggle mode.
- A press during speech stops it before recording starts, so MILES never records itself.
- The audio buffer is released after transcription succeeds or fails.
- An error in any port returns to `idle` with a notice, and the next turn works.
- No log line, error or `repr` holds the transcript or the reply.
- Tests use no real waiting beyond a fraction of a second.

### Start prompt
Plan one PR that builds the voice state machine for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 3.1, 3.5, 3.8 (status fields), section 4 items 1 to 3 and 9, and hazards 4, 9, 18, 20 and 21.

Key files: the ports, absent versions and fakes from T6; `src/miles/instance.py` (the thread pattern); `src/miles/ai/conversation.py` for the failure and refusal codes, to read only.

Constraints:
- `miles.voice` can't import `miles.ai` or `miles.api`: take callables.
- Leave a place for other speech to be queued behind a recording or a reply (T11), and for a transcript to be routed elsewhere before chat (T12), but don't build either.
- Inject the clock and the tones so that tests stay fast and silent.

Not in this task: waiting and retrying while a reply is in progress (T10); the lifespan, chat wiring and status route (T9); questions (T11, T12).

## T9: Run voice inside MILES and report its state at `GET /api/voice/status`
- Depends on: T3, T8
- Risk: high
- Issue: #476

### Description
Makes voice a second way into the same conversation, end to end with fake ports. This is the automated proof of D1. Scope 3.1, 3.3, 3.8 and 3.9 ("Stopping").

Delivers:
- `create_app` builds one `VoiceService` when voice is on, gives it the chat turn from T3, and starts and stops it in the lifespan. Fake ports come in as keyword arguments, like `claude_client`.
- `GET /api/voice/status` on every platform, with exactly the fields in 3.8: `off` with voice off, `unsupported` with voice on outside Windows.
- A test app with the fake Claude, fake calendar and fake voice ports together.

Acceptance:
- D1: a fake key press with the scripted words "what should I be doing right now?" gives a recorded Claude request holding the system document and the day's events, a stored advisory reply, and the same reply given to the fake speaker.
- The spoken message is stored exactly like a typed one, and `chat_rev` rises when it is stored or answered.
- With voice off, no port is built, no thread starts and the app behaves as before.
- Shutdown with a turn in progress ends inside the server's 2-second limit, and voice stops before the engine is disposed.
- A port that fails to start never stops MILES starting.
- Status text is never logged, and the route follows the chat routes' no-exception-text rule.
- `tests/test_api_imports.py` allows `miles.voice`. The components, routes and lifecycle in `docs/architecture.md` are updated.

### Start prompt
Plan one PR that wires `miles.voice` into the app for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 1.3, 2.9, 2.10, 3.1 to 3.3, 3.8, 3.9 ("Stopping"), section 4, and hazards 9, 10, 29 and 35.

Key files: `src/miles/api/app.py`, `deps.py`, `router.py`, `chat.py` (the chat turn), `src/miles/server.py` (`SHUTDOWN_TIMEOUT`), `tests/conftest.py`, `tests/test_api_imports.py`.

Constraints:
- Voice runs on its own thread, never the event loop. A Claude call can outlast shutdown: decide how the worker is abandoned safely, and check that the stored message is left for the existing start-up sweep.
- Opening and closing the app in tests must never install a real hook.
- `miles.desktop` doesn't change.

Not in this task: the waiting state (T10), questions (T11, T12), the page (T13, T14), real Windows pieces (T15, T17 to T19) and the by-hand server (T20).

## T10: Keep spoken words and send them once the earlier reply arrives
- Depends on: T8
- Risk: low
- Issue: #477

### Description
Speaking while MILES is still answering no longer fails: the words wait their turn. Until this lands, they are shown as unsent. Scope 3.5, step 5.

Delivers, in `VoiceService`:
- On a `reply_in_progress` refusal, the state becomes `waiting` and the message is tried again every second with the same `client_token`. Once accepted, it carries on as a normal turn.
- While waiting, the snapshot's `text` holds the owner's words.
- After 150 seconds it stops trying, says a fixed sentence, keeps the words as `unsent_text` until the next utterance, and returns to `idle`.

Acceptance:
- Refused twice and then accepted gives one stored message and one spoken reply.
- A key press while waiting gets the busy tone and records nothing.
- Any other refusal during the wait, such as the budget stop, ends it with that refusal's sentence, and the words are kept.
- `stop()` during a wait returns promptly.
- Tests use the injected clock, not real seconds.
- Nothing is queued in the database, and `send_message`'s refusal doesn't change.

### Start prompt
Plan one PR that adds the waiting state to voice, for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.1 (the third note), 3.5 step 5, 3.8 (`text`, `unsent_text`), and hazard 4.

Key files: the `VoiceService` from T8 and its tests; `src/miles/ai/conversation.py` (`SendRefused`, `_claim_new`, `client_token`) to read, not change.

Constraints:
- A repeated token returns the stored result with no second Claude call, so reuse the same one on every try.
- The words are private: never in a log line or an error.
- If T9 has merged, add one test through the real chat turn with a pending typed message. If it hasn't, the fake chat callable is enough.

Not in this task: showing the waiting text on screen (T14); a queue of several utterances (out of scope).

## T11: Announce MILES's questions: notify once, and read the current one aloud
- Depends on: T5, T9
- Risk: med
- Issue: #478

### Description
MILES's questions reach the owner whatever is on screen. They can be answered by typing at once; spoken answers come in T12. Scope 3.6.

Delivers, in `miles.voice` and wired by `miles.api`:
- A check every 2 seconds for pending questions that haven't been announced.
- For each: mark it announced, send one notification (title "MILES asks", the prompt cut to 200 characters, then the numbered choices with "Other" last), and raise `questions_rev`.
- The current question is the oldest pending one. It is read out in full once per run when it becomes current, including at start and after the one before it resolves by any means. A later question gets only "Another question is waiting."
- Question speech waits for a recording or a spoken reply to finish, and a key press stops it.

Acceptance:
- With the fake clock, a question raised by a test caller is notified within 3 seconds, and spoken.
- Two questions give two notifications and one full reading. Answering the first in text leads to the second being read.
- A restart doesn't notify again, but reads the current question once.
- The mark is set before speaking, so a crash can't announce twice.
- A failing notifier or speaker never stops the check, and the other one still works.
- With voice off, nothing is checked or marked.
- No question text in logs. `docs/architecture.md` is updated.

### Start prompt
Plan one PR that announces questions for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.6, 3.1, 3.6, 3.8, and hazards 6 to 8, 33 and 37.

Key files: `VoiceService` (T8) and its wiring (T9), the two functions from T5, `src/miles/ai/ask.py` (`pending_questions`, `OTHER_LABEL`), the fake speaker and notifier.

Constraints:
- `miles.voice` can't import `miles.ai`: pass the ask functions in as callables, and use the plain question shape from T7 if it has merged.
- Speech happens one item at a time, in one place, shared with replies.
- The announcer's thread stops within the shutdown limit.
- The spoken text may say how to answer by voice, as in 3.6; T12 makes that work.

Not in this task: voice answers (T12); the real speaker and notifier (T18, T19); showing questions outside Chat (out of scope).

## T12: Answer MILES's questions by voice
- Depends on: T4, T7, T11
- Risk: med
- Issue: #479

### Description
Completes "Done when" D2: a question from a test caller is spoken, shown and notified, and an answer by voice or text is returned to the caller. Scope 3.6 ("Answering") and 3.7.

Delivers:
- Each transcript goes through `interpret` (T7) with the current question before it can reach chat.
- An answer is stored through `answer_question` with `via="voice"`, raises `questions_rev`, and is confirmed aloud: "Answered: <label>", or "Answered." for the owner's own words. The next current question is then read out.
- An unmatched answer speaks its hint. Nothing goes to Claude and the question stays open.
- A question resolved meanwhile gives "That question was already answered."

Acceptance:
- D2, automated: the caller reads the same row whether the answer was typed or spoken, for a choice, "Other" (through `own_words`) and free text.
- An ordinary sentence while a question waits goes to chat, and the question stays open.
- The question an answer goes to is the one that was current when the key was pressed. If it was resolved while the owner spoke, the words never reach the next question or chat.
- The history entry says `via=voice`.
- The `docs/TODO.md` note on "Other" answers no longer names #73. `docs/architecture.md` describes the path.

### Start prompt
Plan one PR that connects spoken answers, for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 1.3 (D2), 2.6, 3.6, 3.7, and hazards 7, 8, 17 and 36.

Key files: `interpret` (T7), the announcer and current question (T11), `VoiceService` (T8), the app wiring (T9), `src/miles/ai/ask.py` (`answer_question`, `InvalidAnswer`, `AnswerRefused`, `own_words`).

Constraints:
- `answer_question`'s matching doesn't change, and Claude never interprets an answer.
- A timeout can land between the key press and the answer: cover it with a test.
- Map every refusal from `answer_question` to a fixed sentence. No question or answer text in logs.

Not in this task: the matching rules themselves (T7); question history storage (T4); the page (T13, T14); real speech recognition (T22).

## T13: Show voice messages and questions in an open Chat straight away
- Depends on: T9
- Risk: med
- Issue: #480

### Description
Today an open Chat doesn't notice messages added by anything else. This adds the page's one voice status poll and makes Chat follow it. Scope 3.8.

Delivers:
- Hand-written types and a client for `GET /api/voice/status`.
- One poll in the shell, every second while the window is visible. It stops for good after a first answer of `off` or `unsupported`. Its latest value is available to Chat and, later, to the readout (T14).
- When `chat_rev` changes, a mounted Chat reads the conversation again. When `questions_rev` changes, it reads the pending questions again. Both use the existing read paths and merge by id.

Acceptance:
- A spoken message and its reply appear in an open Chat without leaving it, and without a duplicate.
- A question announced or answered by voice updates Chat at once, not after 15 seconds.
- Text in the box, and which question it is for, never changes because of a re-read.
- The first status read causes no extra re-read, and a restart of MILES (counters back at 0) is treated as a change.
- With voice off, there is one status request and then none.
- A failed status read shows nothing and is tried again.
- Frontend tests cover each of these, and the existing Chat tests pass.

### Start prompt
Plan one PR that lets the page follow voice, for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.11, 2.12, 3.8, and hazards 5, 30 and 33.

Key files: `frontend/src/shell/Shell.tsx`, `frontend/src/timer/useTimer.ts` (the polling pattern), `frontend/src/sections/Chat.tsx`, `useQuestions.ts`, `questionSet.ts`, `frontend/src/api/chat.ts` (type style).

Constraints:
- Chat's own 3-second and 15-second polls, and the 409 handling for typed messages, don't change.
- Open branches also change `Chat.tsx` and `Shell.tsx`: keep the diff small and rebase first.
- Shell tests use `stubFetchBesideTimer`, which needs to answer the new route.

Not in this task: anything visible (T14); the counters themselves (T9, T11, T12); showing questions outside Chat (out of scope).

## T14: The voice readout on every screen
- Depends on: T13
- Risk: med
- Issue: #481

### Description
Shows the owner what voice is doing, or why it couldn't. Scope 3.8 ("Shell") and 1.2, item 4.

Delivers:
- A small readout beside `TimerReadout`, fed by the poll from T13.
- It shows the state in words: listening, transcribing, waiting for the earlier reply (with the owner's words), thinking, speaking.
- It shows words that couldn't be sent, and a plain sentence for each notice code, until the next utterance.
- Nothing at all when idle with no notice, or when voice is off or unsupported.
- A section in `docs/design.md` for it.

Acceptance:
- Frontend tests cover each state, each notice code, and an unknown code.
- It takes no focus, has no controls, and doesn't move the timer readout or the command line when it appears.
- Long words are cut neatly and never push the layout.
- It uses tokens only, with the attention colour only for a problem.
- Screenshots of each state, in the window's usual and narrow sizes, are in the PR for the owner (Q7 in scope 7.2). **The owner approves the look before merge.**

### Start prompt
Plan one PR that adds the voice readout for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.11, 3.5, 3.8, section 4 item 10, and Q7 in 7.2. Read `docs/design.md` in full.

Key files: `frontend/src/shell/Shell.tsx`, `frontend/src/timer/TimerReadout.tsx`, `frontend/src/timer/WarningPopup.tsx`, `frontend/src/chat/failures.ts` (wording per code), the poll from T13, and the notice codes in `miles.voice`.

Constraints:
- The look matters to the owner: keep it calm and consistent with the timer readout.
- No accessibility work (rule 10 in `CLAUDE.md`).
- Wording lives in the frontend, one sentence per code, and says what to do next where there is something to do.
- Make the states with stubbed status answers for the screenshots. Use invented words only.

Not in this task: the poll and Chat's re-reads (T13); a mute control, or the push-to-talk key in the action registry (both out of scope).

## T15: The push-to-talk key: a Windows keyboard hook
- Depends on: T6
- Risk: high
- Issue: #482

### Description
Lets the owner hold a key anywhere in Windows. It is its own task because it sits between the owner's keyboard and every other program. Scope 3.2 and 3.9 (`KeyListener`).

Delivers:
- A low-level keyboard hook in `miles.win32`, on a daemon thread with its own message loop, and the real `KeyListener` in the adapter's factory.
- It reports "down" and "up" for the configured key, and ignores held-key repeats.
- For `copilot` (Left Shift + Windows + F23) it swallows F23 and stops Windows reacting to the presses that came first. For a custom key it swallows only that combination.
- A clean stop that removes the hook within a bounded time.

Acceptance:
- Tests on Linux, with faked Windows functions, cover: press, repeats, release, the modifiers released in any order, a custom combination, and every other key passed on untouched.
- Shift and Windows are never left stuck down, including when the hook stops during a hold.
- The callback only compares codes and posts to a queue. Nothing about any other key is stored or logged, and a test checks this.
- An error in the callback passes the key on. A hook that can't be installed gives a notice, and MILES carries on.
- No Windows library is loaded on import.
- Short by-hand rows in `docs/manual-tests/` for a custom key and for normal typing. They need the owner at the laptop.

### Start prompt
Plan one PR that adds the push-to-talk hook for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.8, 3.2, 3.9, section 4 items 1, 3 and 8, and hazards 2, 3, 9, 27 and 29.

Key files: the `miles.win32` package and `KeyListener` port from T6, `src/miles/instance.py` (the listener thread pattern), `tests/test_one_click.py` (how `win32` is faked).

Constraints:
- **Never install the real hook from an agent session or an automated test:** it would affect the owner's keyboard.
- All `ctypes` stays in `miles.win32`, with argument and return types set for 64-bit handles.
- Keep the key logic in a pure function, separate from the Windows calls, so that it can be tested fully.
- T16's stand-alone script must be able to use this same code without starting MILES.

Not in this task: the Copilot key check (T16); what a press does, hold or toggle (T8); the microphone (T17).

## T16: The Copilot key check on the owner's laptop
- Depends on: T15
- Risk: med
- Issue: #483

### Description
Finds out whether holding the Copilot key works on the owner's laptop, and sets the default mode from the result. Scope 3.11 and Q2 in 7.2. Nothing waits for it, because both modes are built anyway.

Delivers:
- A stand-alone script that uses the hook code from T15. It asks the owner to hold and release the key a few times and type normally, then prints pass or fail for each of:
  - Copilot and the Start menu stay closed;
  - press and release are both seen, with the hold time;
  - held-key repeats are ignored;
  - ordinary typing and other Shift and Windows shortcuts still work;
  - the keyboard is normal after it exits.
- A page in `docs/manual-tests/` with the one command to run and a place for the result.
- The default of `MILES_VOICE_KEY_MODE` set from the result: `hold` if the release is seen, else `toggle`.

Acceptance:
- **The owner runs it from the PR's branch before merge** (about five minutes), and the result is written on the page in the same PR.
- It prints and stores no other key.
- It always removes the hook: at the end, on Ctrl+C, on an error, and after a time limit.
- The pass and fail logic is tested with invented key events. No test installs a hook.
- If Windows' own reaction can't be stopped at all, the PR says so and asks the owner for another default key.

### Start prompt
Plan one PR that adds the Copilot key check for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 3.2, 3.11, hazards 2, 3 and 29, and Q2 in 7.2.

Key files: the hook in `miles.win32` (T15), `src/miles/config.py` and `.env.example` (the default), `tests/test_config.py`, `docs/manual-tests/one-click-launch.md` (page style).

Constraints:
- **Only the owner runs the script.** An agent must never run it.
- Make it quick: one command, clear steps, a yes or no only where the script can't see the answer (such as whether Copilot opened).
- It runs without starting MILES, and tells the owner to close MILES first if voice is on.

Not in this task: changes to the hook beyond a fault the check finds; the full by-hand run of voice (T21).

## T17: Record the microphone in memory with Windows' own functions
- Depends on: T6
- Risk: med
- Issue: #484

### Description
The real `Recorder`: sound from the default microphone, held only in memory. Scope 3.5 (audio format) and 3.9.

Delivers:
- `winmm` wave-in calls in `miles.win32`, and the real `Recorder` in the adapter's factory.
- 16 kHz, mono, 16-bit audio, returned as bytes when recording stops. At most 60 seconds.
- Notice codes for no microphone, and for one that is blocked or in use.

Acceptance:
- Tests on Linux, with faked `winmm` functions, cover: a normal recording over several buffers, an immediate stop, the 60-second limit, each failure, and the device closed every time.
- No file is ever written, and the recorder keeps no reference to the audio after handing it over.
- The microphone is open only between start and stop, so Windows' microphone sign shows only then.
- Stopping MILES during a recording closes the device within a bounded time.
- No Windows library is loaded on import, and no new package is added.
- By-hand rows in `docs/manual-tests/`: recording starts within 100 ms, the first word isn't cut off, and the failure with the microphone blocked in Windows settings. They are run by the owner, with a small command that reports only the length and loudness of a recording.

### Start prompt
Plan one PR that adds the microphone recorder for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.8, 3.5, 3.9, section 4 items 1, 3, 8 and 9, and hazards 9, 20, 27 and 32.

Key files: the `miles.win32` package, the `Recorder` port and the factory from T6; `src/miles/instance.py` (the thread pattern); `tests/test_one_click.py` (how `win32` is faked).

Constraints:
- All `ctypes` stays in `miles.win32`, with argument and return types set for 64-bit handles.
- Buffers given to Windows must stay alive until it returns them: plan how, since a mistake here crashes the process.
- Automated tests never open a microphone.
- Ask Windows for 16 kHz directly. If the by-hand row shows it is refused, report it rather than adding a resampling package.

Not in this task: when to record, the 300 ms rule and the tones (T8); speech recognition (T22); the key (T15).

## T18: Speak with Windows' built-in voice
- Depends on: T6
- Risk: med
- Issue: #485

### Description
The real `Speaker`, using the `System.Speech` voice that comes with Windows. Scope 3.9.

Delivers:
- A small helper that runs a hidden `powershell.exe` child and talks to it over standard input. T19 uses the same helper.
- The real `Speaker` in the adapter's factory: a long-lived child that speaks one text at a time and reports when it has finished. Stopping speech ends the child, and the next one is made ready.
- A notice code for when speech can't start.

Acceptance:
- Text goes only over standard input: never on a command line, in a file or in a log. A test checks the command line.
- Quotes, line breaks, `$(...)`, backticks and non-English letters are spoken as text and can never run as a command.
- Tests with a fake child process cover: speaking, finishing, stopping part way, a child that dies, one that never answers, and a missing `powershell.exe`.
- No window flashes up, and no child is left after MILES stops or is killed.
- No new package. Importing on Linux still works.
- By-hand rows in `docs/manual-tests/`: speech starts within 1.5 seconds, stops at once, and sounds clear enough. The PR notes that the owner reviews this choice of voice (Q3 in scope 7.2).

### Start prompt
Plan one PR that adds the speaker for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.8, 3.9, section 4 items 1, 3, 8 and 9, and hazards 9, 22, 26, 32 and 38.

Key files: the `Speaker` port and factory from T6; `src/miles/shortcuts.py` and `src/miles/update.py` (how MILES runs PowerShell today); `src/miles/windowed.py` (running with no terminal).

Constraints:
- Use an agreed text encoding on standard input, such as base64 lines, so that the text is always data.
- MILES may run under `pythonw` with no console: check the child's handles and window flags.
- If MILES is killed, the child must notice that its input has closed and exit.
- Automated tests never make a sound.

Not in this task: what is spoken and when (T8, T11); notifications (T19); a choice of voice or a mute setting (out of scope).

## T19: Show MILES's questions as Windows notifications
- Depends on: T18
- Risk: med
- Issue: #486

### Description
The real `Notifier`, so a question is seen even when MILES is minimised. It depends on T18 for the PowerShell helper. Scope 3.6 ("Notified") and 3.9.

Delivers:
- The real `Notifier` in the adapter's factory: a Windows toast under the app ID `MILES`, with a title and a body, sent through the helper from T18. Clicking it does nothing.
- A notice code for when it can't be shown.

Acceptance:
- The title and body travel over standard input, and are escaped for the toast's XML. Tests cover `<`, `&`, quotes, line breaks and emoji.
- A failure or a hang in the child never blocks the caller for longer than a bounded time.
- No notification text in logs, on a command line or in a file.
- Tests use a fake child process. No automated test shows a notification.
- By-hand rows in `docs/manual-tests/`: a toast appears within 3 seconds, carries the name MILES, and is silent or hidden under Focus Assist as expected. The owner runs these before merge.
- If the rows show that toasts don't appear or carry the wrong name, this PR uses the scope's fallback instead: a notification-area balloon through `ctypes` in `miles.win32`.

### Start prompt
Plan one PR that adds Windows notifications for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 2.8 (app ID and shortcuts), 3.6, 3.9, hazards 22, 24 and 32, and Q3 and Q4 in 7.2.

Key files: the PowerShell helper from T18, the `Notifier` port and factory from T6, `set_app_id` in `miles.win32`, `src/miles/shortcuts.py`.

Constraints:
- The process sets the app ID `MILES`, but the shortcuts don't carry it. Find out early whether a toast shows at all, because that decides between the toast and the balloon.
- Don't build both. Ship the one that works.
- No new package, and no tray icon unless the balloon needs one.

Not in this task: which questions are announced and the wording (T11); a click action, a mute setting or shorter text (out of scope unless the owner asks, Q4).

## T20: A by-hand voice server with scripted speech
- Depends on: T9
- Risk: low
- Issue: #487

### Description
Lets the owner try everything but speech recognition before the engine is settled. Scope 3.11 ("By-hand harness").

Delivers:
- A dev server in `tests/`, started by an npm script such as `npm run fake-voice`. It has the fake Claude, invented calendar events (some with descriptions, one holding an instruction) and a scripted transcriber that returns fixed phrases in turn.
- On Windows it uses the real key, microphone, speaker and notifier from the factory, whichever have merged. The rest are absent, with their notices.
- A way to raise the three invented questions, as `npm run fake-claude -- --questions` does. That command keeps working as now, and gets an explicit voice flag so the D2 row in scope 1.3 can be run.
- The scripted phrases include "what should I be doing right now?", a choice by number, a label, an "other" answer and an ordinary sentence.

Acceptance:
- It starts on Linux in a test, with voice reported as unsupported, and uses a temporary database and private folder.
- It makes no outside connection and uses no real key or calendar.
- On Windows it says clearly, when it starts, that it takes over the push-to-talk key until it is closed.
- The other fake servers never turn voice on unless told to by the flag.
- `docs/TESTING_AND_EVALUATION.md` describes it.

### Start prompt
Plan one PR that adds the by-hand voice server for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 1.3, 2.12, 3.11, and hazards 27 and 29.

Key files: `tests/fake_claude_server.py` (`fake_settings`, `--questions`), `tests/fake_calendar_server.py`, `tests/fake_calendar.py`, `tests/test_fake_claude_server.py`, `package.json`, the voice keyword arguments of `create_app` (T9).

Constraints:
- **Agents must not run it on the owner's Windows laptop,** because it installs the real key hook. Say so in the script and in the docs.
- Share code with the existing fake servers rather than copying it.
- The transcriber ignores the audio and is the only scripted port on Windows.

Not in this task: the full by-hand checklist and its run (T21); a real engine (T22); the Windows pieces themselves (T15, T17 to T19).

## T21: Turning voice on: the setup guide, the full by-hand run and the last docs
- Depends on: T10, T12, T14, T15, T17, T19, T20
- Risk: low
- Issue: #488

### Description
Proves the pieces work together on the owner's laptop, and tells the owner how to use them. Scope 1.3, 3.13 and section 4. It doesn't wait for the speech engine: speech is scripted here.

Delivers:
- `docs/setup/` page for voice: the one line that turns it on, the key and how to change it, hold or toggle, how to answer a question by voice, a quick tap to silence MILES, and that recognition needs the engine (Q1), which isn't installed yet.
- `docs/manual-tests/` file for voice, with rows for: a turn from a minimised window, speaking while a reply is pending, a question notified and spoken, a typed answer, a scripted spoken answer, a tap during speech, closing the window during a recording and during speech, and the time targets in section 4, item 3.
- `README.md`'s feature table, `docs/TESTING_AND_EVALUATION.md`, and any part of 3.13 that an earlier task left out.
- The remaining `docs/TODO.md` items that name #73 corrected: invisible characters in choice labels (still open for #18 and #43), and waiting questions outside Chat (Q5, still the owner's).

Acceptance:
- The owner runs the rows with the by-hand server, and the results are recorded.
- Any fault is fixed here if it is small. Otherwise it gets its own issue, named in the PR.
- No doc claims that real speech recognition works.
- D2's spoken answer and D1 are marked as proved with scripted speech only.

### Start prompt
Plan one PR that finishes the docs and the by-hand proof of voice, for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 1.2, 1.3, 2.13, 3.11, 3.13, section 4, and Q3 to Q6 in 7.2.

Key files: `docs/setup/start-with-windows.md` (guide style), `docs/manual-tests/one-click-launch.md` (row style), `docs/architecture.md`, `README.md`, `docs/TODO.md`, the by-hand server (T20).

Constraints:
- **Only the owner runs the rows**, because they use the real keyboard hook and microphone. Keep the run short: group the rows so that one start of the server covers most of them.
- Check `docs/architecture.md` against the merged code instead of assuming that earlier tasks updated it.
- Put Q3 to Q6 to the owner in the PR as short questions with the scope's assumed answers.

Not in this task: the Copilot key check (T16); the engine and its guide (T22); new features.

## T22: Real speech recognition with faster-whisper
- Depends on: T9, T15, T17, T18
- Owner decision: status:blocked
- Risk: high
- Issue: #489

### Description
**Blocked: the owner hasn't decided Q1 in scope 7.2.** The open question: faster-whisper needs `onnxruntime`, which has no Python 3.15 wheel (checked 2026-12-31). Which way forward?
- a: wait for the wheel.
- b: keep faster-whisper and Python 3.15, and tell `uv` to leave `onnxruntime` out. **Recommended, if a short trial shows that it imports and transcribes on 3.15; otherwise a.**
- c: run the engine in a Python 3.14 side environment, as a child process.
- d: use a different local engine.
- e: move all of MILES to Python 3.14.

Nothing depends on this task. Once decided, it makes voice input work for real and proves D1 by hand.

Delivers (for a or b; c, d or e needs this brief rewritten first):
- The dependency, and the real `Transcriber` in the T6 factory. The engine is imported only inside a function.
- The model loaded once, on a background thread, from the private folder. Never downloaded at run time.
- An owner-run `miles` mode that fetches the model once. The new outbound call is recorded in `docs/architecture.md`.

Acceptance:
- Importing every `miles` module still works on Linux, and CI stays within its 10 minutes.
- A missing package or model gives `not_installed` or `model_missing`; typing and announcements still work.
- No audio file is written, and the engine's own logging is silent.
- By-hand rows for accuracy, delay, CPU and memory, and for D1 and D2's spoken answer with real speech.

### Start prompt
**Don't start until the owner's answer to Q1 is recorded on this issue.** Then plan one PR for the real speech engine for #73. Read `plan/epics/issue-73-voice-and-calendar/scope.md` 1.3, 3.5, 3.10, hazards 1, 18 to 20, 23, 27, 28 and 39, and Q1 in 7.2.

Key files: the `Transcriber` port and factory (T6), `pyproject.toml`, `uv.lock`, `src/miles/cli.py`, `tests/test_no_toplevel_webview.py`, `docs/architecture.md` ("Python 3.15 is new").

Constraints:
- Check again whether the wheel exists. For option b, do the trial first, and stop and report if it fails.
- Audio and transcripts never reach a file, a log or a service.
- Choose the model size from measurements on the laptop, and record it as `ASSUMED:`.

Not in this task: the voice turn, the key, the microphone, speech or any UI, which are all built.
