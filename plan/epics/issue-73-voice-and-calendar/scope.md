# MILES v0 voice and calendar (ML-35, #73): Scope

Sections 2 and 6 were written against `origin/main` at `763dca8` (2026-12-31). The other sections, and hazards 32 to 39, were added by the define-done pass on the same day.

## 1. Problem and outcome

### 1.1 Problem

MILES can only be typed to, inside its Chat section, and it knows nothing about the owner's day. Its questions reach nobody unless Chat is open. The owner wants to hold a key from anywhere in Windows, ask "what should I be doing right now?", and hear an answer that knows today's calendar, without opening or looking at the window.

### 1.2 What the owner can do afterwards

1. **Talk to MILES.** Hold the push-to-talk key anywhere in Windows, speak, and let go. The words go into the same conversation as typed chat, and the reply is both stored in Chat and spoken. Typing still works exactly as before.
2. **Get calendar-aware answers,** typed or spoken. Every chat message carries today's and tomorrow's stored events as marked data. With no calendar visible, MILES still answers and says it can't see the calendar.
3. **Hear and see MILES's questions.** A question raised through the ask service gets a Windows notification and is spoken, whether the window is open, minimised or on another section. The owner answers by voice or by typing in Chat; the asking code gets the same answer either way.
4. **See what voice is doing.** Every screen shows a small voice readout while voice is busy: listening, transcribing, waiting for an earlier reply, thinking, speaking, or why it couldn't.
5. **Find question history.** The activity history records each question asked, answered (by voice or text) and timed out.

### 1.3 The issue's "Done when", and what proves each

| # | Done when (issue #73) | Proved by | Blocked on an owner decision? |
|---|---|---|---|
| D1 | Holding the hotkey and asking "what should I be doing right now?" gives a spoken and written answer grounded in the system document and today's calendar, labelled advisory | Automated: a fake key press, fake recorder, mocked transcriber, fake calendar and fake Claude; the recorded Claude request holds the document and the day's events, the reply is stored `advisory` and handed to a fake speaker. By hand on the laptop: the real key, microphone and speakers | **Yes, for the by-hand proof.** Real speech-to-text needs the engine (Q1 in 7.2), and the real key needs the laptop check (Q2). Until both are settled, D1 is proved only with a scripted transcriber (3.11) |
| D2 | A multiple-choice question from a test caller is spoken, shown and notified, and an answer by voice or by text is returned to the caller | Automated, with fakes as above. By hand: `npm run fake-claude -- --questions` with voice on shows the notification and speaks; the typed answer is by hand too | **Partly.** Spoken, shown, notified and the typed answer need nothing from the owner. The by-hand proof of a *spoken* answer needs the engine (Q1) |
| D3 | With no calendar credentials, MILES still answers and says it can't see the calendar | Automated: the prompt keeps today's "can't see" wording when no source covers today. By hand: `npm run real-claude` with no calendar | No |

Nothing else in the issue waits on the owner. All the code, including the transcriber boundary and its tests, can merge before Q1 and Q2 are answered.

## 2. Codebase context and integration points

Describes what exists. Open branches are named as such; nothing in them is on `main`.

### 2.1 State of the dependencies and of the issue's notes

| Dependency | On `main` |
|---|---|
| #17 chat core | Conversation service, ask service, AI service and budget, and the Chat section |
| #27 desktop mode | pywebview window over the local server, one instance, shortcuts, start with Windows |
| #68 activity history | `record`, `KINDS`, `GET /api/activity` |
| #169 iCloud calendar | Provider, stored events, status, automatic pulls. Google sign-in (#170) isn't on `main` |

The issue's "Pre-launch notes" (2026-12-24), checked against the code:

| Note | Now |
|---|---|
| `send_message` takes `extra_sections`, at most 20 and 8,000 characters together; `POST /api/chat/messages` passes none | **Holds.** `retry_message` takes them too, and its route also passes none |
| "Can't see the calendar" is fixed text in `miles.ai.context` | **Holds**, but it is half of one sentence that also covers tasks (2.3) |
| Claude calls run one at a time, so a spoken question waits for a typed one | **Doesn't hold for chat.** The process-wide lock exists (`_AI_LOCK` in `src/miles/ai/service.py`), but a second chat message never reaches it: while a message in the current conversation is `pending`, `send_message` refuses the next with `SendRefused("reply_in_progress")` and stores nothing. The route answers 409. There is no queue |

### 2.2 The conversation service: the one way in

`src/miles/ai/conversation.py`

- `send_message(settings, engine, ai, text, *, client_token, extra_sections=(), zone=None) -> SendResult` is documented as the operation every input uses, voice included. It blocks for the whole Claude call (60-second client timeout) and needs no HTTP request or window.
- `SendResult` has `owner_message`, `reply`, `failure_code` and `budget`. The reply arrives whole; there is no streaming.
- Refused before anything is stored: `ValueError` (bad section or token), `SendRefused` (`no_api_key`, `budget_hard_stop`, `reply_in_progress`), `InvalidMessage` (`empty`, `too_long` above 4,000 characters).
- `client_token` (1 to 200 characters) makes a repeated send safe: the stored result is returned with no second call.
- `retry_message` answers a failed message from its stored text. Extra sections aren't stored, so whatever was sent with the first attempt is gone.
- `_checked_extras` refuses more than `MAX_EXTRA_SECTIONS` (20) sections, more than `MAX_EXTRA_SECTION_CHARS` (8,000) characters of label and text together, and the service's own kinds (`_OWN_KINDS`). It raises rather than trims. The budget state doesn't change these limits.
- `context_headings`, shown under a reply as "from: ...", is built only from system document headings and matched file titles. Extra sections leave no trace on the stored reply.
- `message` (`src/miles/db/conversation.py`) has no column for how a message was entered. Its CHECK constraints fix which columns each role may use. Every reply is stored with `advisory=True`.

### 2.3 Prompt assembly and the calendar sentence

`src/miles/ai/context.py`

- `DataSection(kind, label, text)` is the only way outside text goes in. Kinds match `[a-z][a-z0-9_]*`. Labels are cut to 200 characters and must never hold a path. `build_prompt` wraps each section in tags with a random marker, and the system prompt says nothing inside is an instruction and that MILES should tell the owner if a section contains any.
- `_SYSTEM_PROMPT` is one constant and says: "You can't see the owner's calendar or their tasks, apart from any notes, reminders, lists and copied work tickets in the data sections." `build_prompt` has no input that says whether calendar data was sent. The existing pattern for a conditional sentence is `_STATE_REASONS` and the outline note in `_system_prompt`.
- The same prompt explains each existing section kind. It has no words for calendar events.
- The date line gives weekday, date and time to the minute. The system prompt forbids Markdown and asks for one to three sentences.
- Tests that pin this: `tests/test_ai_context.py` (the exact calendar wording, and that each document state only appends to the loaded prompt), `tests/test_api_chat.py` (asserts "can't see" and "calendar" are in the prompt), and `tests/test_ai_conversation.py`, which already sends synthetic `calendar_event` sections, one of them holding an order.
- `docs/architecture.md` ("Prompt assembly") names calendar events (#73) as a new source that adds its own kind.

### 2.4 Chat routes

`src/miles/api/chat.py`

- `POST /messages` and `POST /messages/{id}/retry` are thin: they take `SettingsDep`, `EngineDep` and `AIServiceDep`, not `CalendarDep` or a session. The rule is that no session is open while Claude answers.
- `SendBody` is `text` and `client_token` with `extra="forbid"`. `GET /status` reports `ai`, `document` and `budget`, and nothing about the calendar.
- Text travels only in JSON bodies, and every route has `_answers_failures`, so no exception text reaches the server log. There are no upload, audio, WebSocket or server-sent-event routes anywhere.
- `src/miles/api/deps.py` holds the shared dependencies and `src/miles/api/router.py` is the one place routers are registered.

### 2.5 Calendar

- `list_events(session, start, end, *, zone) -> EventRange` and `local_today(*, zone)` in `src/miles/calendar/events.py`. `end` is exclusive, so today and tomorrow is `today` to `today + 2 days`. Order: start, all-day first, title, id.
- An `Event` has `source`, `workspace` (`work` or `personal`), `calendar_name`, `title`, `location`, `description`, `all_day`, `start`, `end` (local, aware; dates with an exclusive end when all-day), `shows_as` (`busy` or `free`) and `response` (`none`, `accepted`, `tentative`, `needs_action`). Declined events, attendees and organisers aren't stored.
- Stored text limits (`src/miles/calendar/text.py`): title and location 300 characters, **description 4,000**. Line breaks are kept. Two long descriptions alone reach the 8,000-character limit in 2.2.
- `CalendarService` (`src/miles/calendar/service.py`, at `app.state.calendar`, `CalendarDep`): `status(session, zone=None)` gives each source's `state` (`not_configured`, `needs_sign_in`, `never_pulled`, `ok`, `partial`, `auth_failed`, `unreachable`, `rejected`, `storage_failed`), `last_success_at` and the covered dates; `has_configured_source` says only that settings are present. No single "calendar is available" value exists. Events from an earlier pull stay stored when a later pull fails.
- Configured sources are pulled when they last succeeded an hour or more ago (`due.py`, `scheduler.py`), so stored events can be about an hour old in normal use.
- Over HTTP: `GET /api/calendar/events`, `GET /api/calendar/status`, `POST /api/calendar/refresh` (`src/miles/api/calendar.py`).
- Owner's rule (`plan/MASTER_PLAN.md`, 2026-12-18): events marked "free" are shown, but MILES plans over them.

### 2.6 Ask service and questions

`src/miles/ai/ask.py`, `src/miles/db/question.py`, `src/miles/api/questions.py`

- `raise_question(engine, *, source, prompt, choices=None, timeout=None, default=None)` stores a row and returns it. **It tells nobody:** no callback, event or push. No feature raises a question yet, and no route can. `npm run fake-claude -- --questions` raises three invented ones.
- `answer_question(engine, id, text, *, other=False)` takes text, so the answer path is the same for any input. Matching is exact, by position number, label or value, ignoring case, NFKC form and outer spaces: "2" matches, while "two", "2." and "option two" don't. "Other" needs a second step with `other=True` and the owner's words. Refusals leave the question open.
- **A typed number always means the position** (owner's decision, 2026-12-22), even if a label is a number.
- `pending_questions`, `read_question` and `questions_since` read them. Several can wait at once. A prompt is at most 2,000 characters; a label at most 100; up to 6 choices plus "Other".
- Statuses are `pending`, `answered` and `timed_out`. **There is no dismissed state or dismiss action.** `source` (`[a-z_]+`) names the asking feature and is the only "kind of question" stored besides `choice` or `free_text`.
- Timeouts are applied in bulk on the next read (`_resolve_overdue`), which returns nothing about which questions it resolved.
- Callers must handle an "Other" answer (`own_words`), as `docs/TODO.md` notes for #73.

### 2.7 Activity history

- `record(engine, kind, *, occurred_at, item=(type, id), reason, note, ...)` in `src/miles/activity/recorder.py`, called after the caller's commit. It returns an id or `None` and never raises.
- `KINDS` in `src/miles/activity/entries.py` is `section_opened`, `lapse`, `work_run`. No question kind exists. A new kind goes in that tuple with a test that it is stored; `tests/test_activity_entries.py` pins the exact tuple. No migration is needed.
- There is no free-form details column. `REASONS` are skip reasons, and `note` (500 characters) is the only place for free text.
- `miles.ai` may import `miles.activity`; `miles.calendar` may not.

### 2.8 Desktop window and Windows code

- `src/miles/desktop.py`: `run` starts uvicorn on a daemon thread, waits for `/api/health`, then `open_window` blocks the main thread in `webview.start` until the window closes. It is handed the server, socket and paths by `src/miles/cli.py`, and doesn't receive `Settings`, the engine or the app. It never prints or exits, and core code never imports it.
- The one hook into the live window is `window.events.shown`, used to pass the native handle to `claim.on_ask` so a second start can raise the window. The page can't call Python and Python doesn't call the page.
- `src/miles/win32.py` holds **every** `ctypes` call and loads no Windows library on import. It has message boxes, named events, `raise_window` and `set_app_id` (`APP_ID = "MILES"`). It has no keyboard hook, hotkey, message loop, audio or notification code.
- `src/miles/instance.py` is the pattern for a background Windows listener: a daemon thread, a fake `Events` in tests, and a `close` with a timeout.
- `src/miles/shortcuts.py` creates the Start menu and Startup shortcuts through `WScript.Shell`. It sets no AppUserModelID on them.
- Ways MILES runs: the window (`uv run miles`), from a shortcut with no terminal (`src/miles/windowed.py`, `pythonw`), minimised at sign-in (`--minimised`), and `miles serve` with only a browser tab. When the window closes, everything stops.
- **There is no global hotkey, audio, speech or notification code anywhere.** `docs/architecture.md` lists "a tray icon, global hotkeys" as things only an epic that needs them adds.
- pywebview 6.2.1's WebView2 code (`platforms/edgechromium.py`) has no microphone-permission or autoplay handling.

### 2.9 App lifecycle, settings and dependencies

- `create_app` (`src/miles/api/app.py`) builds the per-app services in its lifespan and keeps them on `app.state`; the calendar scheduler is the example of a background task started and stopped there. Test-only fakes come in as keyword arguments (`claude_client`, `calendar_providers`).
- The server gives connections 2 seconds to finish at shutdown (`SHUTDOWN_TIMEOUT` in `src/miles/server.py`).
- Settings: a field on `Settings` in `src/miles/config.py` plus a line in `.env.example` (`tests/test_config.py` fails if they drift), and `fake_settings` in `tests/fake_claude_server.py` for one that must not come from the environment. Settings are read once at start; there is no settings screen.
- `CLAUDE.md` approves local faster-whisper and a push-to-talk hotkey. It approves no text-to-speech, audio capture or notification package. Anything else needs an `ASSUMED:` line and the owner's review.
- `pyproject.toml` requires Python 3.15 and has no audio, speech or numeric package. `pythonnet` is installed on Windows through pywebview. `uv.lock` is shared by Windows and the Linux CI.

### 2.10 Import rules

- A service package may import only `miles.config`, `miles.privatefiles`, `miles.db`, `miles.activity` and itself. So **`miles.ai` can't import `miles.calendar`, nor the reverse** (`tests/test_ai_imports.py`, `tests/test_calendar_imports.py`). `miles.api` may import both.
- `miles.api` may import only the packages listed in `tests/test_api_imports.py`. A new service package needs its own copied guard test and an entry there and in the table in `docs/architecture.md`.
- `miles.desktop` imports only `miles.instance` and `miles.win32`.
- `webview` is imported only inside `open_window` (`tests/test_no_toplevel_webview.py`). That test imports every `miles` module on Linux, so a module that loads a Windows-only or audio library at import time fails it.

### 2.11 Frontend

- `frontend/src/sections/Chat.tsx` (897 lines) owns the conversation. It reads it once on opening, then every 3 seconds **only while a message it knows about is `pending`**, and after some failures. A message added by anything else, such as a voice turn, doesn't appear until Chat is reopened or another event causes a read.
- "MILES is thinking…" shows while a send or a stored `pending` message is under way. On a 409 `reply_in_progress` the text returns to the box with "Couldn't send the message."
- `useQuestions.ts` reads pending questions every 15 seconds while the window is visible, and only while Chat is mounted. **Questions show nowhere outside Chat.** `docs/TODO.md` has an open question to the owner about that.
- A question answered elsewhere is picked up by the next read as resolved, and `questionSet.ts` handles one that goes while words for it are in the box. `docs/architecture.md` ("The Chat section") says one box serves messages and answers, and that nothing arriving may move text between them.
- `frontend/src/shell/Shell.tsx` mounts what every screen shows: the lapse log, the reason prompt, and `TimerReadout` beside the command line. `timer/useTimer.ts` is the pattern for shell polling, and `timer/WarningPopup.tsx` for a pop-up that takes no focus.
- `frontend/src/actions/registry.ts` is the one place for in-window shortcuts. A `Shortcut` is a key with optional Ctrl or Alt: no Shift, Windows key or key-release support, and it works only while the window has focus. Taken globally: `L`, `?`, `Ctrl K`, and `Alt` with `S`, `N`, `O`, `X`, `W`, `H`. Calendar and the reason prompt take plain keys.
- Types are written by hand in `frontend/src/api/chat.ts`, `questions.ts` and `calendar.ts`. Failure wording is in `frontend/src/chat/failures.ts`; an unknown code gets none.
- `docs/design.md` has no rules for a listening or speaking state, or for a notification. New looks need a mockup or screenshot for the owner, use tokens only, and never use the attention colour for decoration.

### 2.12 Tests and by-hand checks

- `tests/conftest.py`: temporary database and private folder, cleared `MILES_*` variables, `webview` import blocked, outside connections refused. Fixtures: `ai_app`/`ai_client`/`fake_claude`, and `calendar_app`/`calendar_client`/`calendar_providers`. **No fixture gives an app with both fakes.**
- `tests/fake_claude.py` records requests, so what was sent can be checked. `tests/fake_calendar.py` queues invented events.
- `npm run fake-claude` has no calendar and always gives one canned reply. `npm run fake-calendar` has no Claude client, and its invented events have no descriptions. `npm run real-claude` uses the real key on invented data, capped per run and per month.
- Windows code is tested on Linux by faking `win32` functions and `sys.platform` (`tests/test_one_click.py`, `tests/test_app_icon.py`, `tests/test_desktop.py`). CI is Linux only, with a 10-minute limit. No test plays or records sound.
- Frontend tests that render `App` use `stubFetchBesideTimer`. jsdom has no audio, layout or notifications.
- By-hand rows go in `docs/manual-tests/`, one file per feature.

### 2.13 Docs that describe this area

- `docs/architecture.md`: components, dependency rule and table, "Where code goes", routes, settings count, Prompt assembly, Conversation service, Ask service, "Why chat is built this way", "Design decisions" (outbound calls; the "not part of the core platform" list) and Hazards.
- `docs/conventions/backend.md`, `docs/conventions/frontend.md`, `docs/design.md`, `docs/TESTING_AND_EVALUATION.md`, `docs/setup/`, and the feature table in `README.md`, which lists voice as planned.
- `docs/setup/calendar-credentials.md` still says "Status: deferred" for both sources, although iCloud works.
- `docs/TODO.md` items naming #73: the calendar sentence, the extra-section limits, "Other" answers, invisible characters in choice labels built from imported text, and waiting questions outside Chat.
- `plan/MASTER_PLAN.md`: text must always work beside voice (2026-12-05); the Copilot key is used if holding it can be detected (2026-12-22); MILES replies only in chat, apart from its own questions, until voice is built (2026-12-23). #72, #12, #45, #84 and the "one-key show/hide" idea build on this epic.

### 2.14 Open branches that overlap

| Branch | Touches |
|---|---|
| `feat/issue-219-older-messages` | `conversation.py`, `context.py`, `budget.py`, `api/chat.py`, `db/conversation.py`, `Chat.tsx`, `api/chat.ts`, a migration |
| `feat/design-system-chat` (#220) | `context.py`, `budget.py`, `service.py`, `router.py`, `Chat.tsx` |
| `feat/issue-329-feedback-notes` | `api/app.py`, `deps.py`, `router.py`, `Shell.tsx`, both frontend registries, `tests/fake_claude_server.py`, a migration |
| `feat/issue-436-park-task-flow-block` | `KINDS`, `config.py`, `.env.example`, `router.py`, `Shell.tsx`, action registry (`Alt P`, `Alt B`), a migration |
| `feat/issue-170-google-sign-in` (on hold) | `api/app.py`, `api/calendar.py`, `calendar/service.py` |

#146 (system changes by request) is also being built on the same chat path; its scope is in `plan/epics/issue-146-system-changes-by-request/`.

## 3. Technical concept

Conceptual only. Names of new modules, functions and fields are proposals that fix the contract; a task may rename them, but not change what crosses each boundary.

### 3.1 The parts

```
Windows key ─► KeyListener ─┐
microphone ─► Recorder ─────┤                       ┌─► Speaker (text-to-speech)
                            ▼                       │
                    VoiceService (miles.voice) ─────┼─► Notifier (Windows notification)
                     state machine, interpret       │
                            │  ports, wired by miles.api
            ┌───────────────┼────────────────┐
            ▼               ▼                ▼
      Transcriber      chat turn         ask service
   (real engine or   (miles.api: calendar   (miles.ai.ask)
     unavailable)     + send_message)
```

- **`miles.voice`** is a new service package. It holds the state machine, the rules for what an utterance means (3.7), the announcer (3.6), the fixed spoken sentences, and five small interfaces ("ports"): `KeyListener`, `Recorder`, `Transcriber`, `Speaker`, `Notifier`. It never imports `miles.ai`, `miles.calendar`, `miles.api`, `fastapi` or `webview`. It gets its own copied import guard test and a row in the dependency table of `docs/architecture.md`.
- **`miles.api` wires it.** The app's lifespan (`create_app`) builds one `VoiceService` per app when voice is on, hands it two sets of callables (the chat turn of 3.3 and the ask functions of 3.6) and starts and stops it, as it does the calendar scheduler. Tests pass fakes for the five ports as keyword arguments to `create_app`, like `claude_client`.
- **Windows code stays under `miles.win32`.** The keyboard hook, microphone capture and anything else that calls `ctypes` goes there, and still loads no Windows library on import. `miles.voice` reaches it through one adapter module that is imported only when the platform is Windows and voice is on. This is a deliberate change to the service-package import rule (`miles.voice` may import `miles.win32`); record it in the table.
- **Voice runs in the server process, not in `miles.desktop` and not in the page.** So it works with the window minimised, with `miles serve` and a browser tab on Windows, and is simply absent on Linux, the always-on box and the phone. `miles.desktop` doesn't change.

Rejected: voice inside `miles.desktop` talking to the server over HTTP (desktop gets no settings or engine, and it would couple a core input to the window); the page's own microphone and speech (pywebview has no microphone-permission handling, and the window is often minimised); letting `miles.voice` import `miles.ai` directly (ports keep it testable with no Claude client and keep the one-way import rule).

### 3.2 Settings

Three new settings, each a `Settings` field with a line in `.env.example`:

| Setting | Values | Default | Meaning |
|---|---|---|---|
| `MILES_VOICE` | true / false | false | Turns on the key, speech, the announcer and notifications together. Off means no hook is installed and nothing is spoken or notified |
| `MILES_VOICE_KEY` | `copilot`, or modifiers and one key such as `ctrl+alt+space` | `copilot` | The push-to-talk key. `copilot` means Left Shift + Windows + F23 |
| `MILES_VOICE_KEY_MODE` | `hold` / `toggle` | `hold` | `hold`: record while the key is down. `toggle`: press once to start and once to stop (the issue's fallback) |

Default off is what keeps a second MILES in another worktree, CI and cloud agents from claiming the owner's key (hazard 29). With `MILES_VOICE=true` on a system that isn't Windows, nothing starts and the status says `unsupported`. A bad key or mode value stops MILES at start with the existing settings message.

### 3.3 One chat turn for every input

Today the chat route calls `send_message` itself. A new function in `miles.api` (the "chat turn") becomes the only caller of `send_message` and `retry_message`:

1. Open a session, build the calendar brief (3.4), close the session. No session is open while Claude answers, as now.
2. Call `send_message(..., extra_sections=<calendar sections>, calendar=<sight>)`, or `retry_message` with the same two arguments.

`POST /api/chat/messages`, `POST /api/chat/messages/{id}/retry` and the voice service all use it, so typed and spoken messages are identical once they are text ("voice is just another way into the chat"). A retry builds the brief again at retry time, which removes hazard 14. `SendBody` and the route responses don't change.

A spoken message is stored like a typed one. No column records how a message was entered.

### 3.4 Calendar in the prompt

**The brief** is pure calendar logic and lives in `miles.calendar` (it returns plain values; `miles.api` turns them into `DataSection`s, because `miles.calendar` can't import `miles.ai`). Input: `list_events` for `local_today` to today + 2 days, and `CalendarService.status`. Output: up to two (label, text) pairs and a *sight* value.

**Sight** says what MILES can see, from each source's status:

- A source *covers* a day when it has a `last_success_at` and the day is inside its covered dates.
- `days`: which of today and tomorrow are covered by at least one source. If today isn't covered, the calendar is **unseen**: no sections are sent, and the prompt keeps today's sentence. (This also covers no credentials, never pulled and a failed first sign-in.)
- `incomplete`: true when any source is in a state other than `ok` or `not_configured`. A source that is `not_configured` is never mentioned.
- `as_of`: the oldest `last_success_at` among the covering sources.

A chat message never starts a calendar pull; the hourly scheduler keeps the stored events fresh.

**Sections.** One `DataSection` per covered day, kind `calendar_events`, label such as "Today, Thursday 31 December" or "Tomorrow, Friday 1 January". The text is one line per event, in `list_events` order: time range or "all day", title, location, calendar name and workspace, "free" when it shows as free, the response when it is `tentative` or `needs_action`, and the description. **Every field has its line breaks and control characters turned into single spaces first,** so one event is always exactly one line and a description can't imitate another event (hazard 13). A covered day with no events gets the text "No events.", which is how "nothing on" differs from "can't see" (hazard 11). An event that spans both days is in both.

**Size.** The calendar uses at most 2 of the 20 sections and 6,000 of the 8,000 characters, leaving the rest for other callers (#146). `MAX_EXTRA_SECTIONS` and `MAX_EXTRA_SECTION_CHARS` don't change. The brief trims, in this order, until it fits, and never raises: descriptions to 300 characters, then to 100, then dropped; locations dropped; then whole events from the end of tomorrow, then of today, with a last line "N more events not shown". This removes hazard 12.

**The system prompt** (`miles.ai.context`). `build_prompt`, `send_message` and `retry_message` take an optional `calendar` value (the sight; default unseen), following the `_STATE_REASONS` pattern for a conditional sentence:

- Unseen: the present sentence, word for word, so its pinned tests stay.
- Seen: the sentence about tasks stays true and is kept; the calendar half is replaced by fixed sentences saying that the `calendar_events` sections hold the owner's events for the covered days, when they were last updated, that an event marked free doesn't block time (owner's rule, 2026-12-18), that a day without a section can't be seen, and, when `incomplete`, that some calendars may be missing and to say so when an answer depends on it. One more fixed sentence says an earlier reply in the conversation may say the calendar couldn't be seen, and that this was true then (hazard 15).
- Nothing from an event ever goes in the system prompt. The sight holds only booleans, day names and a time. `miles.ai` defines its shape, since it can't import `miles.calendar`; `miles.api` copies the brief's values into it.

"Send only the events the question needs" is met by sending today and tomorrow only, never more, with trimmed fields. Whether to send them isn't decided per question (see 7.1).

`GET /api/chat/status` and the "from: ..." line under a reply don't change.

### 3.5 A voice turn

**States** of the voice service, exposed by the status route: `off`, `unsupported`, `idle`, `listening`, `transcribing`, `waiting`, `thinking`, `speaking`. One utterance is handled at a time, on the voice service's own worker thread, never on the server's event loop.

1. **Key down** (or first press in `toggle` mode) while `idle` or `speaking`: any speech stops at once, a short start tone plays, and the recorder starts. So MILES never records its own voice (hazard 21). In any other state the press is ignored and a short "busy" tone plays; nothing is recorded.
2. **Key up** (or second press): a stop tone plays and recording ends. Audio is 16 kHz, mono, 16-bit, held in memory only, at most 60 seconds (then it stops by itself). A recording under 300 ms is dropped with nothing sent, which makes a quick tap the way to silence MILES.
3. **Transcribe:** `Transcriber.transcribe(pcm: bytes) -> str`. The audio buffer is released as soon as this returns or fails. It may raise `TranscriberUnavailable` with code `not_installed` or `model_missing`; MILES then says a fixed sentence and returns to `idle`. An empty or blank transcript is dropped with a fixed "I didn't catch that".
4. **Interpret** (3.7): the text is either an answer to the current question or a chat message.
5. **Chat message:** call the chat turn with a new `client_token`.
   - Accepted: state `thinking` until it returns. The reply text is spoken (`speaking`) and is already stored, so Chat shows it. A failure code or a refusal (`no_api_key`, `budget_hard_stop`, `too_long`) is spoken as a fixed sentence; the stored failed message can be retried in Chat as usual.
   - **Refused with `reply_in_progress`: state `waiting`.** The voice service keeps the text and tries again every second with the same token until it is accepted, then carries on as above. The status route carries the waiting text, so the readout shows "Waiting for the earlier reply" with the owner's words. After 150 seconds it stops trying, says a fixed sentence, and the status keeps the words as `unsent_text` until the next utterance, so they can be read and said or typed again. Nothing is queued in the database, and `send_message`'s refusal doesn't change.
6. Back to `idle` when speech ends or is stopped.

There is no confirm step before a spoken message is sent (rule 7); the guards against a wrong one are the 300 ms minimum, the blank check, the engine's own no-speech filtering, and the owner seeing the stored message in Chat (hazard 18).

Only replies to **spoken** messages are spoken. A typed message gets a written reply only, as now. A spoken reply has no added "this is advisory" sentence; the stored reply is `advisory` and Chat labels it.

Tones come from Python's standard `winsound` module, imported inside the function that uses it.

### 3.6 Questions: announced once, spoken, answered either way

**Noticing.** `raise_question` keeps its signature and still signals nobody. The announcer, part of the voice service, asks the ask service every 2 seconds for pending questions that haven't been announced. This needs no callback registry and survives a restart.

**Announced once.** The `question` table gains a nullable `announced_at`. `miles.ai.ask` gains two functions: one lists pending questions with no `announced_at`, oldest first; one sets it. The migration sets `announced_at = created_at` on rows that already exist. The announcer sets it when it hands the question to the notifier, before speaking, so a crash can't announce twice.

**For each newly announced question:**

- **Notified:** one Windows notification. Title "MILES asks"; body is the prompt cut to 200 characters, then the numbered choices (with "Other" last) for a choice question. Clicking it does nothing.
- **Spoken:** the *current question* is always the oldest pending one. When a question becomes current during this run (on being raised, on start, or because the one before it resolved by any means), it is spoken in full once: the prompt, then "One: <label>. Two: <label>..." and "or say other and your answer", or for a free-text question "say answer and then your words". A question raised while another is current gets only "Another question is waiting." Speech waits for a recording or a reply being spoken to finish.
- **Shown:** in Chat, as today, and in the notification. The status route's `questions_rev` (3.8) makes an open Chat read it at once instead of within 15 seconds.

**Answering.** Text: unchanged, in Chat. Voice: 3.7. Both end in `answer_question`, so the caller reads the same row either way, including an "Other" answer through `own_words`. `answer_question` gains `via` (`"text"` by default, or `"voice"`), used only for the history entry.

After a voice answer MILES says "Answered: <label>" (or "Answered." for own words), so a wrong match is heard, and the next current question is then spoken. `already_resolved` (the race with a typed answer or a timeout, hazard 7) is spoken as "That question was already answered." and nothing else happens.

### 3.7 What an utterance means (deterministic, never Claude)

A pure function in `miles.voice`: `interpret(transcript, current_question | None)` gives one of *message*, *answer(text, other)*, or *unmatched(hint)*.

Normalising: NFKC, lower case, outer spaces and punctuation removed, inner runs of spaces collapsed.

1. **No pending question:** always a message.
2. **Starts with the word "answer":** it is for the current question; drop that word and:
   - free-text question: the rest is the answer;
   - choice question: the rest goes through rule 3's matching. No match gives *unmatched*: MILES says "That didn't match a choice. Say a number from one to N." Nothing is sent to Claude and the question stays open.
3. **Choice question, no "answer" prefix:** it is an answer only if the whole utterance, after dropping one leading filler from a fixed list ("option", "number", "choice", "the"), is:
   - a position: a digit, a number word "one" to "seven", or an ordinal "first" to "seventh", within the question's choices plus "Other". It is passed to `answer_question` as the digit, so **a number still always means the position** (owner's decision, 2026-12-22);
   - or equal to exactly one choice's label once both have all punctuation removed. It is passed as that choice's position;
   - or "other" followed by more words: `answer_question` is called with `other=True` and those words. "Other" alone (also by its position) gives *unmatched* with "Say other and then your answer."
4. **Anything else is a message** and goes to chat, including while a question waits. A free-text question is only ever answered by the "answer" prefix.

`answer_question`'s own matching doesn't change: the voice layer only turns speech into text it already accepts. Homophones ("to", "for") and phrases ("the second one, I think") aren't matched.

### 3.8 The status route and the page

`GET /api/voice/status` is the only new route. It exists on every platform.

```
{ "state": "off" | "unsupported" | "idle" | "listening" | "transcribing"
           | "waiting" | "thinking" | "speaking",
  "engine": "ready" | "not_installed" | "model_missing",
  "key": "copilot", "mode": "hold",
  "text": string | null,          // the owner's words while waiting or thinking
  "unsent_text": string | null,   // words that could not be sent (3.5)
  "notice": string | null,        // code of the last problem, cleared by the next utterance
  "chat_rev": number,             // rises when voice stores a message or gets a reply
  "questions_rev": number }       // rises when a question is announced or answered by voice
```

The two counters are in memory and start at 0. The words in `text` and `unsent_text` are the owner's private words: the same no-logging rules as chat text apply.

**Shell.** A voice readout sits beside `TimerReadout` on every screen. It polls the status every second while the window is visible, following `timer/useTimer.ts`, and stops for good after a first answer of `off` or `unsupported`. It shows nothing when `idle` with no notice, and otherwise the state in words, the waiting or unsent words, or the notice (wording per code in the frontend, like `chat/failures.ts`). It takes no focus and has no controls. Its look is new: it needs a screenshot for the owner under `docs/design.md`, tokens only, and no attention colour except for a problem.

**Chat.** When mounted, Chat re-reads the conversation when `chat_rev` changes and the pending questions when `questions_rev` changes. Both are merges by id through the existing read paths, so the rule that nothing arriving moves text between the message and a question's words holds unchanged. Chat's own polling, the 409 handling for a typed message and `questionSet.ts` don't change.

The push-to-talk key isn't in `actions/registry.ts`: it is a global Windows key the registry can't express (Shift, Windows key, release). The setup page in `docs/setup/` names it.

### 3.9 The Windows pieces, and what they use

No new Python package is needed for anything but the speech engine.

| Port | Windows implementation | Why this one | Rejected |
|---|---|---|---|
| `KeyListener` | A low-level keyboard hook (`WH_KEYBOARD_LL`) on its own daemon thread with a message loop, in `miles.win32`. The callback only compares key codes and posts "down" or "up" to a queue; it stores and logs nothing. For `copilot` it swallows F23 and stops Windows reacting to the Shift + Windows presses that came first | The only way to block Windows' own reaction and see the release | `RegisterHotKey` (no release, can't block Copilot); a key handler in the page (no focus when minimised) |
| `Recorder` | Windows' `winmm` wave-in functions through `ctypes`, default input device, buffers in memory | Built into Windows; no file is ever written | `sounddevice` or `pyaudio` (new packages that need the PortAudio library, which the Linux CI image doesn't have); MCI recording (writes a file); the page's microphone |
| `Speaker` | Windows' built-in speech synthesiser (`System.Speech`), driven by a hidden, long-lived `powershell.exe` child. Text goes over its standard input, never on a command line or in a file. Stopping speech ends the child | Built in, off-line, no licence question, and a child can be stopped instantly and can't hang the server | `pythonnet` in-process (shares the runtime pywebview uses, not loaded under `miles serve`, can't be cut off cleanly); `pyttsx3` (new package); `piper-tts` (GPL-3.0-or-later, new package and voice model) |
| `Notifier` | A Windows toast through the same kind of `powershell.exe` child, under the app ID `MILES`. If the by-hand row shows toasts don't appear or carry the wrong name, the fallback is a notification-area balloon through `ctypes` | Built in; no package | `winrt-*`, `win10toast`, `plyer` (new packages) |
| `Transcriber` | 3.10 | | |

None of the rejected packages was tried on Python 3.15, because none is proposed.

Each port also has an "absent" implementation used on other platforms and when a piece fails to start: voice then reports the notice and carries on with what works. A missing engine, for example, still leaves questions spoken and notified and answers typed.

**Stopping.** The lifespan stops the voice service before the server's 2-second limit: the hook thread gets a quit message, recording stops, child processes are ended, and every thread is a daemon with a bounded join, following `miles.instance` (hazard 9).

### 3.10 The transcriber boundary and the real engine

The boundary is the `Transcriber` port of 3.5. Three implementations:

- **Unavailable:** the default whenever the real engine can't be imported or has no model. Raises `TranscriberUnavailable`. This is what `main` runs until Q1 is settled.
- **Mocked or scripted:** in tests, and in the by-hand harness of 3.11.
- **Real (faster-whisper):** a separate piece that **can't be built until the owner answers Q1** (7.2). When it is built it adds: the dependency; one module that imports the engine only inside a function (so `tests/test_no_toplevel_webview.py` still passes on Linux); the model loaded once on a background thread when voice starts, from a folder under the private directory, with no download at run time; an explicit, owner-run `miles` mode that fetches the model once (a new outbound call to record in `docs/architecture.md`); the engine's library logging silenced; by-hand rows for accuracy, delay, CPU and memory.

Nothing else in this scope depends on the real engine being present.

### 3.11 The laptop check and the by-hand harness

- **Copilot key check (owner-run, about five minutes, Q2).** A stand-alone script that uses the same `miles.win32` hook code the feature uses. It asks the owner to hold and release the Copilot key a few times and type normally, and prints a short pass or fail for each of: Copilot and the Start menu stay closed; press and release are both seen, with the hold time; held-key repeats are ignored; ordinary typing and other Shift or Windows shortcuts still work; the keyboard is normal after it exits. It prints and stores no other key. The result goes in `docs/manual-tests/` and sets the default of `MILES_VOICE_KEY_MODE` (`hold` if release is seen, else `toggle`). It needs only the hook code, and nothing else waits for it, because both modes are built anyway.
- **By-hand harness.** A dev server in `tests/`, started by an npm script like the existing fake servers, with the fake Claude, invented calendar events (some with descriptions, one holding an instruction) and a scripted transcriber that returns fixed phrases in turn. On the laptop it uses the real key, microphone, speaker and notifier, so everything but speech recognition can be checked by hand before Q1 is settled. `npm run fake-claude -- --questions` keeps raising its three questions.
- **Fixtures.** One test app with the fake Claude, fake calendar and fake voice ports together (none exists today, 2.12).

### 3.12 History

Recorded inside `miles.ai.ask`, after its own commit, so every caller is covered:

| Kind (added to `KINDS`) | When | `note` (fixed format, never the prompt, a label or an answer) |
|---|---|---|
| `question_asked` | `raise_question` stored a row | `source=<source> kind=<choice or free_text>` |
| `question_answered` | `answer_question` stored an answer | the same, plus `via=<text or voice> answer=<choice, other or free_text>` |
| `question_timed_out` | `_resolve_overdue` resolved a row, which must now report which rows it resolved | the same as asked, plus `answer=default` |

Each entry's item is `("question", <id>)`. No migration is needed for the kinds. "Dismissed" is not added as a state or an action, and whether an answer was *acted on* isn't known to this epic, because no feature acts on answers yet; both are "where that's known" in the issue (see 7.1).

### 3.13 Docs that change

`docs/architecture.md` (components, dependency table and rule, where code goes, routes, settings count, Prompt assembly, Conversation service, Ask service, outbound calls, the "not part of the core platform" list, hazards), `docs/conventions/`, `docs/design.md` (the voice readout), `docs/TESTING_AND_EVALUATION.md`, `docs/manual-tests/` (a file for voice and one for the key check), `docs/setup/` (turning voice on; `calendar-credentials.md` still says iCloud is deferred), `README.md`'s feature table, `.env.example`, and the five `docs/TODO.md` items that name #73.

## 4. Non-functional requirements

1. **Local and private.** Audio never leaves the process: no file, no temporary file, no service, and the buffer is released after transcription. Transcripts, prompts, choices and answers are never logged or put in an error, by MILES or by a library it loads. The keyboard hook stores and logs nothing.
2. **Fast by hand (rule 7).** One key, held, from anywhere; no confirm step; a tap silences speech; a number or a label answers a question. Turning voice on is one line in `.env`. The key isn't re-entered anywhere.
3. **Responsive.** Recording starts within 100 ms of the key going down, and the hook callback returns in well under Windows' limit. A raised question is notified within 3 seconds. Speech starts within 1.5 seconds of a reply arriving. The readout follows the state within about a second. These are targets checked by hand on the laptop. The real engine's delay, CPU and memory are measured by hand when it is built, not gated.
4. **Text always works.** Nothing in typed chat or typed answers depends on voice being on, installed or working.
5. **No coupling to the window.** `miles.desktop` is untouched. With voice off, and on any system but Windows, the app behaves as today apart from the calendar brief, the history entries and one status route.
6. **Deterministic.** What an utterance means, which question it answers and what the calendar brief contains are decided by code, with tests for every rule in 3.4 and 3.7.
7. **Cost.** A spoken message is one Claude call, like a typed one. The calendar adds at most 6,000 characters to a prompt. No new paid service.
8. **Safe to test.** Automated tests never install a real hook, open a microphone, speak or notify; they fake the ports and `miles.win32`. CI stays Linux-only and inside its 10 minutes. Tests use invented events, questions and phrases only.
9. **Clean stop.** Closing the window stops recording, speech, the hook and child processes within the server's 2-second limit.
10. **Look.** The readout follows `docs/design.md` and gets the owner's eye on a screenshot.

## 5. Out of scope

- An always-listening wake word, acting on data (#72, #9) and deterministic rule evaluation (#7), as the issue says.
- Choosing a different speech library, Python version or workaround for faster-whisper (Q1 is the owner's).
- Voice from the phone or the always-on box: no audio upload route, no microphone in the page.
- Streaming replies, a queue of chat messages in the database, or any change to `send_message`'s `reply_in_progress` refusal.
- A dismissed state or dismiss action for questions; recording whether an answer was acted on.
- Showing questions in the window outside Chat (the open item in `docs/TODO.md` stays the owner's), a click action on the notification, a tray icon unless the notification fallback needs one.
- A settings screen, a mute setting, a choice of voice, speaking replies to typed messages, a confirm-before-send step.
- A column for how a message was entered, a "from: calendar" line under replies, calendar in `GET /api/chat/status`.
- Starting a calendar pull from a chat message, Google sign-in (#170), more than today and tomorrow, attendees or declined events.
- Raising the extra-section limits, storing extra sections with a message.
- The one-key show/hide idea, and anything in `.claude/`.
- Any accessibility work (rule 10).

## 6. Risks and hazards

### Blocking or unproved

1. **faster-whisper can't be installed on Python 3.15 today.** Every release from 0.7.0 requires `onnxruntime`, whose newest release on PyPI (1.32.0) has no wheel for 3.15 on Windows or Linux; older faster-whisper releases need a `ctranslate2` with no 3.15 wheel. `uv pip compile` for 3.15 with wheels only fails on both systems (checked 2026-12-31). `ctranslate2`, `tokenizers`, `av` and `numpy` do resolve for 3.15 on Windows. `docs/architecture.md` ("Python 3.15 is new") says to **ask the owner** rather than switch library or Python version.
2. **The Copilot key is untested on the owner's laptop.** It sends Left Shift + Windows + F23. Public remapping tools that block Windows' own reaction and see the release use a low-level keyboard hook, which has to hold back the Shift and Windows presses that come first. Whether that works here, and whether a hold sends repeats or an early release, needs the owner at the laptop. The issue's fallback is press to start, press to stop.
3. **A keyboard hook sees every key typed in Windows,** and Windows drops one that answers slowly. Nothing it sees may be stored or logged. It also needs a thread with a message loop, which MILES doesn't have.

### Concurrency and lifecycle

4. **A spoken message sent while a reply is pending is refused, not queued** (2.1). The issue asks to "show that it's waiting", which describes behaviour that doesn't exist. A refused message isn't stored, so the owner's spoken words are lost unless the caller keeps them.
5. **An open Chat doesn't notice messages from another input** (2.11), and the 15-second question poll stops when Chat isn't mounted or the window is hidden. MILES often runs minimised, so nothing that must reach the owner can depend on the page.
6. **`raise_question` has no signal.** Something has to notice new questions, and a restart leaves old ones pending. Without a record of what was announced, a question could be announced twice or never.
7. **Voice and text can race for one question.** The database allows one winner and the loser gets `already_resolved`. A timeout can also land while the owner is speaking.
8. **Several questions can wait at once, and a spoken phrase doesn't say which one it answers,** or whether it is an answer or a new message. Chat's rule that words never reach the wrong question or Claude applies to speech too.
9. **Closing the window ends everything,** including recording, transcription, playback and the hook. The server's shutdown limit is 2 seconds. Native threads that don't stop could keep the process alive.
10. **`miles serve` has no window or `miles.desktop`.** The always-on box (ML-15) and phone (ML-14) need the same API with no microphone, hotkey or Windows library.

### Calendar

11. **"No events" and "can't see the calendar" are easy to confuse.** An empty list can mean a free day, a source never pulled, a refused sign-in or dates outside the covered range. With iCloud working and Google not signed in, one source is visible and the other isn't. Events can also be stale.
12. **Overflowing the extra-section limits raises `ValueError`,** which the chat routes answer with a 500. Two long descriptions, or more than 20 one-event sections, are enough.
13. **Calendar text is written by other people.** Titles, locations, descriptions and calendar names must all go through `DataSection`. Section text isn't changed, so line breaks in a description can imitate another event's lines within the same section. Tests prove how text is marked, not that Claude obeys (`docs/architecture.md`).
14. **Retry loses the events,** because extra sections aren't stored and the retry route passes none.
15. **Earlier replies stay in the history.** A past "I can't see your calendar" is sent as an earlier turn, and could contradict the new prompt. Calendar details in a past reply are also sent again, unmarked, on later questions that don't need them.
16. **The calendar half of the sentence can't be dropped alone** without rewriting the part about tasks, which stays true. Three test files pin the wording.

### Speech

17. **Transcripts won't match choices exactly.** "Two", "option two", "2." or a label with punctuation is refused by `answer_question`. Any loosening must keep the number-means-position rule and stay deterministic: answers are matched by code, never interpreted by Claude.
18. **Transcription can be empty, wrong or invented** (silence, noise). Unlike typing, the owner doesn't see the text before it is sent, and each message is a paid call.
19. **The speech model has to come from somewhere.** faster-whisper normally downloads it from Hugging Face on first use: a new outbound call, a large file and a slow first start. `docs/architecture.md` lists every outbound call MILES makes. The tests' connection guard doesn't see sockets opened by compiled code.
20. **"Not kept" is easy to break.** Temporary audio files, library caches and crash leftovers can all keep audio. Transcripts are the owner's private words, so the no-logging rules for chat text apply, including to library log output.
21. **MILES can hear itself** if the owner speaks while a reply is being read out.
22. **Speaking aloud has privacy limits.** Replies and questions can hold personal or calendar text, read out in a shared room or shown in a Windows notification that stays in the notification centre.
23. **CPU load and memory** of a local model on the laptop, beside the owner's work, are unmeasured.

### Platform, dependencies and tests

24. **Windows notifications need an app identity.** The process sets the ID `MILES`, but the shortcuts don't carry it, so notifications may not show or may show under another name. Focus Assist can hide them silently.
25. **The page can't be relied on for the microphone or sound:** pywebview has no permission or autoplay handling, runs in private mode, and the look differs in a browser tab.
26. **Text-to-speech has no approved package.** Licences differ; `piper-tts`, for example, is GPL-3.0-or-later. Each addition is an `ASSUMED:` for the owner.
27. **CI can't exercise the risky parts.** The hook, microphone, speakers and notifications are Windows-only or need hardware, so only by-hand rows on the owner's laptop cover them. A dependency without a Linux wheel breaks CI for the whole repo.
28. **Every worktree and CI run installs all dependencies.** Speech packages are large and add to setup time and the 10-minute limit.
29. **An agent testing a global hotkey affects the owner's real keyboard,** and a second MILES in another worktree would claim the same key.

### Coupling

30. **Chat files are the busiest in the repo** (2.14): `conversation.py`, `context.py`, `Chat.tsx` and `Shell.tsx` all have unmerged changes. Several open branches add migrations, so a new one here can leave two heads.
31. **Recording question outcomes has gaps.** Timeouts are resolved in bulk with no list of ids, "dismissed" isn't a state, and `answer_question` can be called from any code. Question text may never go in an entry except in `note`.

### Introduced by the design in section 3

32. **The Windows built-ins are unproved on the laptop.** The speech and toast child processes, the wave-in recorder and the hook are all verified only by hand. A restricted PowerShell, a missing voice, or a toast that needs more registration than the app ID would each need the fallback in 3.9 or a new decision. A `powershell.exe` child takes a moment to start, which is why it is kept alive.
33. **Polling in three places:** the announcer every 2 seconds (a database read), the readout every second (in memory), and Chat's own. The page's polls stop when voice is off or the window is hidden; the announcer runs whenever voice is on.
34. **`announced_at` is a migration,** and the migration chain is contested (hazard 30): rebase onto the current head before merge.
35. **The chat turn moves `send_message`'s call site** in `src/miles/api/chat.py`, which open branches also change (2.14), and adds a `calendar` argument that #146 and #219 must carry through.
36. **A misheard phrase becomes a paid chat message** when it doesn't look like an answer (3.7, rule 4). The cost is one Haiku call and a visible message.
37. **A question that is spoken on start** is heard each time MILES starts while it is still pending, including the minimised start at sign-in.
38. **The built-in voice may sound poor.** It was chosen for needing nothing; a better voice is a later, owner-approved change behind the `Speaker` port.
39. **The engine route in Q1 that leaves out `onnxruntime` is unproved:** only the resolve was checked, not an import or a transcription on 3.15.

## 7. Assumptions and open questions

### 7.1 Assumptions

Each was decided without asking. Those marked **(review)** add something outside the approved stack or change a recorded rule, and are flagged for the owner.

- ASSUMED: Voice runs in the server process as a new `miles.voice` service package wired by `miles.api`, not in `miles.desktop` or the page (because desktop gets no settings or engine, the window is often minimised, and core logic mustn't depend on the window).
- ASSUMED **(review)**: `miles.voice` may import `miles.win32`, and `miles.win32` may grow into a package, with every `ctypes` call still inside it (because the hook and recorder are Windows calls and the rule is that they live there).
- ASSUMED **(review)**: Text-to-speech uses Windows' built-in `System.Speech` through a hidden `powershell.exe` child; no package (because it is built in, off-line and licence-free; the approved stack names no speech package).
- ASSUMED **(review)**: Audio capture uses Windows' `winmm` through `ctypes`; no package (because `sounddevice` and `pyaudio` are new packages and need a system library the Linux CI doesn't have).
- ASSUMED **(review)**: Notifications are Windows toasts through a `powershell.exe` child under the app ID `MILES`, with a notification-area balloon as the fallback if the by-hand row fails (because both are built in).
- ASSUMED: Start, stop and busy tones use the standard `winsound` module (because the readout can't be seen when the window is minimised).
- ASSUMED: Three settings, `MILES_VOICE` (default false), `MILES_VOICE_KEY` (default `copilot`) and `MILES_VOICE_KEY_MODE` (default `hold`) (because the issue asks for a configurable key and a fallback, and default-off protects the owner's keyboard from other worktrees and agents).
- ASSUMED: Both `hold` and `toggle` are built now (because the laptop check then only picks a default and blocks nothing).
- ASSUMED: A spoken message refused with `reply_in_progress` is kept in memory and retried every second for up to 150 seconds, shown as waiting, then shown as unsent; nothing is queued in the database (because the refusal is existing, tested behaviour in the busiest file, and a reply resolves within the 60-second client timeout).
- ASSUMED: A key press while voice is transcribing, waiting or thinking is ignored with a busy tone (because one utterance at a time needs no queue).
- ASSUMED: A recording under 300 ms is dropped and at most 60 seconds is kept; there is no confirm step before sending (because of rule 7; the owner sees the stored message in Chat).
- ASSUMED: Only replies to spoken messages are spoken (because typed chat is silent today and the issue ties speech to voice input).
- ASSUMED: The spoken reply has no added advisory sentence; the stored `advisory` flag and Chat's label meet "labelled as advisory" (because a disclaimer on every spoken reply wastes the owner's time).
- ASSUMED: New questions are noticed by a 2-second poll and marked with a new `question.announced_at` column; rows that exist at migration count as announced (because `raise_question` signals nobody and a restart must not announce twice or never).
- ASSUMED: The current question is the oldest pending one; it is spoken in full once per run when it becomes current, including on start; later ones get "Another question is waiting." (because a spoken answer must have one unambiguous target).
- ASSUMED: "Shown" is met by Chat, refreshed at once through `questions_rev`, plus the notification; no new place in the window (because the owner hasn't answered the `docs/TODO.md` item about questions outside Chat).
- ASSUMED: The notification holds the prompt (200 characters) and the choices, stays in the notification centre, and has no click action (because the owner is the only user of the laptop; flagged as Q4).
- ASSUMED: Spoken answers follow 3.7: the word "answer", a bare number word, ordinal or label for a choice question, or "other" and words; everything else is a chat message; homophones aren't matched (because matching must stay deterministic and `answer_question` must not loosen).
- ASSUMED: MILES confirms a voice answer aloud with its label (because the owner can't see what was heard).
- ASSUMED: No dismissed state is added; history records asked, answered and timed out, with the source, the kind, text or voice, and choice, other or free text in `note` (because the issue says "where that's known", there is no dismiss action today, and no feature acts on answers yet).
- ASSUMED: The history is written inside `miles.ai.ask`, and `answer_question` gains `via` (because answers can come from any code).
- ASSUMED: Today's and tomorrow's events go with every chat message when the calendar is seen, with no test of what the question is about (because a keyword test would be brittle and "send only what the question needs" is met by the two-day limit and trimmed fields).
- ASSUMED: The calendar is "seen" when at least one source has succeeded and covers today; a `not_configured` source is never mentioned; any other state but `ok` makes it "incomplete" (because iCloud works, Google is deferred on purpose, and stored events outlive a failed pull).
- ASSUMED: One section per day with one line per event and line breaks flattened, at most 6,000 characters, trimmed in the order of 3.4 (because 20 one-event sections overflow on a busy day and a multi-line description could imitate another event).
- ASSUMED: A retry sends the calendar as it is at retry time (because extra sections aren't stored).
- ASSUMED: Past replies that mention the calendar stay in the history as they are, with one prompt sentence about them (because rewriting stored replies is out of scope).
- ASSUMED: A chat message never starts a calendar pull (because the hourly pull exists and a pull would delay the reply).
- ASSUMED: The key isn't registered in `actions/registry.ts` (because the registry can't express a global key with Shift, Windows or a release).
- ASSUMED: The model for the real engine is fetched once by an explicit owner-run `miles` mode into the private folder, never at run time (because a silent download is a new outbound call and a slow first start). Its size is chosen when the engine is built.
- ASSUMED: The injection test checks where the event text is placed in the request; whether Claude only reports it is a by-hand `npm run real-claude` row on invented data (because `docs/architecture.md` says tests prove marking, not obedience).
- ASSUMED: The skill's Step 0 stage marker wasn't written by this pass (because the prompt asked for the scope section only, and `.claude/` isn't changed by product work).

### 7.2 Decisions only the owner can make

**Q1. The speech engine can't be installed today (blocks the real transcriber only).** faster-whisper needs `onnxruntime`, which has no Python 3.15 wheel on Windows or Linux (1.32.0, checked 2026-12-31). Everything else is built behind the transcriber boundary and merges without it. Until this is answered, D1 can't be shown by hand with real speech, and D2's spoken answer can't either; D3 and all automated proofs are unaffected. Options:

| | Option | Cost |
|---|---|---|
| a | Wait for an `onnxruntime` 3.15 wheel | No work, no date. Voice input stays off |
| b | Keep faster-whisper and Python 3.15, and tell `uv` to leave `onnxruntime` out. faster-whisper's current source imports it only inside its optional voice-activity filter, which push-to-talk doesn't need because the key marks the start and end. Its other requirements (`ctranslate2`, `tokenizers`, `av`, `numpy`, `huggingface-hub`, `tqdm`) resolve for 3.15 on Windows and Linux with wheels only (checked 2026-12-31) | A packaging override to maintain until the wheel exists. Unproved: only the resolve was checked, so it needs a short trial that it imports and transcribes on 3.15 |
| c | Run the engine in a side environment on Python 3.14, as a child process | Second interpreter and environment to install and keep; slower start |
| d | A different local engine with 3.15 support (for example whisper.cpp) | Changes the approved stack; new evaluation |
| e | Move the whole app to Python 3.14 | Touches every dependency and CI; reverses a stack decision |

**Recommendation: b, on the condition that a short trial passes; otherwise a.** It keeps both the approved library and the approved Python version. It is still a workaround, so it is the owner's call.

**Q2. Run the Copilot key check on the laptop** (3.11, about five minutes, once the hook code is merged). The owner has to be at the keyboard. If release is seen, the default is `hold`; if not, `toggle`. If Windows' own reaction can't be stopped at all, the owner picks another default key. D1's by-hand proof with the Copilot key waits for this; nothing else does.

**Q3. Review the Windows built-ins marked (review) in 7.1** in place of new packages: `System.Speech` for speech (the voice is plain; a better one would be a later change), `winmm` for the microphone, toasts through PowerShell, and the import-rule change for `miles.voice`.

**Q4. Privacy of speech and notifications.** Questions and replies are read aloud and the question text stays in the Windows notification centre. Assumed fine on the owner's own laptop; say if a mute setting or shorter notification text is wanted.

**Q5. Still open from `docs/TODO.md`:** should a waiting question show in the window outside Chat? This scope adds only the notification and speech.

**Q6. Is "timed out" enough for "dismissed"?** No dismiss action is built. Say if one is wanted.

**Q7. Approve the look of the voice readout** from the screenshot its task produces (`docs/design.md`).
