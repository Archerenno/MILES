# System changes by request (ML-40, #146): Scope

Written against local `main` at `9449b63`. `origin/main` was 17 commits ahead (`9006869`): task editing, the update prompt, pipeline and docs. None of those commits touch the AI, chat, activity or private-file code described here.

## 1. Problem and outcome

### Problem

The owner changes their systems at least twice a week, from ideas noted in a journal or reminder. Each edit takes 5 to 15 minutes in Apple Notes: find the document, find the section, reword it, check nothing else contradicts it. Nothing records what changed or why. Once Notes is retired (#355), the documents in `private/systems/` are the only up-to-date copy of the owner's systems, and today no MILES code can change them (2.2). Developing the systems is the central part of the #1 goal, so this upkeep should cost a minute or two.

### What the owner can do afterwards

1. **Ask for a change in the chat.** A message that starts with the words `System change` (for example "System change: chats past 15 minutes count as debt") is a change request. MILES finds the document and section it affects and drafts the edit with one Claude call. Any other message is an ordinary question, exactly as now.
2. **Review before anything is written.** The review shows the document, the section, the lines as they are now and the lines as they would be, and nothing else of the document. `A` approves, `D` discards, and the owner can edit the new lines first. Until approval, no file is touched.
3. **See conflicts.** If the draft contradicts another rule among the sections Claude saw, the review names that rule and its section. MILES never changes the other rule. The review also lists which sections were checked, so a clean result isn't read as "no conflict anywhere".
4. **Read the history.** Each approved change is kept with its date, the request in the owner's words, the document, the section and the before and after text. `Alt C` opens a recent changes list, newest first. Each approved or undone change also adds one activity history entry that links to it.
5. **Undo.** The most recent change is reverted with one key (`U` in the list), which puts the file back byte for byte.
6. **Recover from a bad write.** Before every write, MILES keeps a full copy of the file as it was.

### How anyone can observe that it works

With synthetic documents and the fake Claude client:

- A change request produces a review holding only the affected lines. Approving it changes exactly those lines in the file; every other byte (BOM, line endings, the rest of the text) is the same as before.
- Discarding leaves the file byte for byte unchanged, and so does every failure path.
- A request whose fake reply names a contradicting rule shows that rule in the review, and the rule's text is unchanged after approval.
- After approval the change is in `GET /api/system-changes`, in the recent changes list, and in `GET /api/activity` under its kind. Undo restores the previous bytes and marks the change undone.
- A full copy of the previous version exists on disk before the file changes.
- Request, review, edit, approve, discard, list and undo all work with no mouse.
- An ordinary question (one that doesn't start with `System change`) never produces a draft, and never makes the drafting call.

## 2. Codebase context and integration points

Describes what exists. Open PRs are named as such; nothing in them is on `main`.

### 2.1 State of the dependencies

| Issue | State | What it means here |
|---|---|---|
| #17 chat core | closed | Chat, Claude client, AI service and budget are on `main` |
| #68 activity history | closed | `record`, `KINDS` and `GET /api/activity` are on `main` |
| #326 other files | closed | `load_owner_files` is on `main` |
| #220 design a system (ML-42) | open, PR #410 unmerged | Closest precedent, and heavily overlapping. See 2.9 |
| #355 retire Apple Notes | open, waits on #146 | Afterwards these documents are the only up-to-date copy of the owner's systems |
| #40 backups | in progress | The archive, encryption and file modules exist. No scheduled or complete backup yet |
| #73 voice | not built | Must need nothing extra here |

### 2.2 The system documents on disk

- Location: `<settings.private_dir>/systems/`. `active-system.md` is the active system document. Other `.md` and `.txt` files directly in the folder are "other system documents"; `plan/MASTER_PLAN.md` names one, `arro-work-system.md`. PR #410 adds a subfolder, `systems/designed/`.
- The content is private and wasn't opened for this scoping. Real size, line endings, encoding and heading style are therefore unknown.
- **No code on `main` writes to `private/systems/`.** Every reader opens the files fresh on each message, so an edit shows in the next chat answer with no restart.

### 2.3 Readers of the system documents

**`src/miles/ai/documents.py`**
- `load_system_document(settings) -> SystemDocument(state, parts)` reads only `active-system.md`. It never raises for a file problem; `DocumentState` is `loaded`, `missing`, `empty`, `unreadable`, `too_large` (over `MAX_DOCUMENT_BYTES`, 1 MiB) or `unsafe_location`.
- `split_document(text) -> tuple[DocumentPart, ...]` splits at ATX headings outside code fences. `DocumentPart` has `heading_path` and `text`, with no line numbers, offsets, heading level or file.
- Repeated headings are separate parts with equal `heading_path`, so a path doesn't identify a part uniquely. Text before the first heading is headed `Active system` (`DOCUMENT_NAME`), whichever document was split.
- Tests patch `documents.find_repo_root`, because the module imports it by name.

**`src/miles/ai/files.py`**
- `load_owner_files(settings) -> list[OwnerFile]` reads `systems/` (without `active-system.md`), plus goals, tickets, notes, OneNote lists and reminders. `OwnerFile` has `source`, `title`, `lines` and `copied`, and its docstring says it holds no file name or path. System documents have `source is Source.SYSTEM`.
- The title is the first heading, or the file name tidied by `_stem_title`. Two files can share a title.
- `_Reader._real` skips links and junctions inside the private folder and runs `check_private_dir` on the resolved path. `_Reader.read` skips non-regular, oversized, blank and unreadable files silently. `_Reader.names` skips names starting with `.` and everything without a listed suffix, and doesn't enter subfolders.

**Both readers lose information.** They drop a BOM, turn CRLF and CR into LF and replace invalid UTF-8 with U+FFFD. `split_document` also drops the heading line itself and the blank lines around a part's text, and `_lines` drops trailing line feeds. The original bytes can't be rebuilt from what either returns.

### 2.4 Private-folder safety and writing

**`src/miles/privatefiles.py`** (imports at most `miles.config`; takes explicit, resolved paths)
- `check_private_dir(private_dir, repo_root)` returns a reason or `None`, and can raise `OSError`, which must count as unsafe. The reason names a folder, so it must not be shown or stored. Every reader or writer of the private folder must call it first.
- `write_bytes_atomic(path, data)` writes a `<name>.<random>.tmp` file beside the target, fsyncs it and calls `os.replace`. It returns `"written"` or `"unchanged"`, `OSError` propagates, and a failed write leaves the old file intact. It makes no copy of the old content and doesn't check that the file is still what the caller last read. Users: `backup/files.py`, `calendar/google/provider.py`, `extract/staging.py`.
- `create_bytes_atomic` (new file only, never replaces) exists only in PR #410.

**`src/miles/db/upgrade_copy.py`** is the existing precedent for "keep a copy before changing": a timestamped name beside the original, the last 3 kept, old ones deleted only after success.

**`src/miles/backup/archive.py`** puts the whole private folder into a backup, except the live database, its upgrade copies, `*.tmp` files, links, and the `webview` and `backup-work` folders at its root. Any other new file under `private/` is included.

### 2.5 Calling Claude

**`src/miles/ai/service.py`** is the only way to make a Claude call.
- `AIService.call(AIRequest) -> AIResult`. `AIRequest` takes `request_type` (`[a-z_]+`, no fixed list, so a new type needs no migration), `origin`, `essential`, `quality`, `system`, `messages` and `max_output_tokens`. An `owner` request must be `essential`.
- `quality="high"` is Sonnet, `"standard"` is Haiku. **No product code on `main` uses `high` yet.**
- `AIResult` has `text`, `outcome` (`ok`, `truncated`, `refused`), `model`, `downgraded` and `call_id`. `truncated` is a normal return, not an exception.
- Raises `NoApiKey`, `BudgetRefused`, `AIUnavailable` (categories `auth`, `rate_limited`, `unreachable`, `rejected`) or `UnknownModel`.
- One process-wide lock covers each whole call, so a draft and a chat message wait for each other.
- Each call is logged in `ai_call` with cost and no text.

**`src/miles/ai/budget.py`** owns every size limit and the budget decision.
- `limits_for(state)` returns `NORMAL_LIMITS` (document 40,000 characters, outline 6,000, other files 12,000, output 2,000 tokens) or `DEGRADED_LIMITS` past the cap (8,000, 2,000, 3,000, 1,000).
- `AIService` lowers `max_output_tokens` to the state's limit, so a caller can't ask for more than 2,000 tokens.
- Past the cap `high` is downgraded to Haiku, and `AIResult.downgraded` says so. With the hard stop on, everything is refused.

**`src/miles/ai/client.py`**: one request, no retry, 60-second timeout, `effort: low`. No tools, structured output or streaming: a reply is plain text. Tests pin exactly what is sent.

**`src/miles/ai/context.py`** builds prompts and implements "outside text is data".
- `DataSection(kind, label, text)`, `document_sections` and `build_prompt`, with a random marker per request. Labels must never hold a file name or path; the caller must ensure it.
- `build_prompt` always uses the one chat system prompt, `_SYSTEM_PROMPT`. It states "You can't change anything. You can't create, edit or complete tasks, events, rules or settings", asks for one to three sentences and forbids Markdown. There is no parameter for other instructions on `main`; PR #410 adds one.
- The prompt says the active system document wins over other system documents, which win over the rest.

**Choosing context** (all pure and deterministic)
- `src/miles/ai/selection.py`: `parts_to_send` and `select_parts` match words over `DocumentPart`s, dropping parts that score zero.
- `src/miles/ai/search.py`: `find_matches` returns at most 5 `Match(title, section)` from `OwnerFile`s, with excerpts that can hold `[...]` gaps. A `Match` doesn't say which file or lines it came from.

### 2.6 The chat

**`src/miles/ai/conversation.py`**
- `send_message` is documented as the one operation every input uses for what the owner says, voice included. It stores the message as `pending`, makes at most one Claude call and stores the reply or a failure code. `retry_message` answers a failed one again.
- Every message is an ordinary question: always `request_type="chat"`, `quality="standard"`. There is no intent detection, command or routing. `architecture.md` ("Why chat is built this way") records that Claude has no tools, "so chat can't change anything".
- `client_token` makes a repeated send safe. A process-wide claim lock allows one pending message per conversation.
- `FAILURE_CODES`, `AI_FAILURE_CODES` and the `CODE_*` constants are shared by the routes and the UI wording.
- Limits: 4,000 characters for a message.

**`src/miles/db/conversation.py`**: `conversation` and `message`. CHECK constraints fix which columns belong to which role; a MILES message must have `reply_to_id`, `advisory`, `outcome` and `context_headings`. There is no field for a draft, proposal or attachment. `miles.ai.conversation` always stores `advisory=True`.

**`src/miles/ai/ask.py`** and the `question` table are the ask channel: MILES raises a question with choices or free text, and the answer is stored once. Prompts are at most 2,000 characters. Nothing raises a question yet. It is a service a caller could use, not one built to show an edit.

### 2.7 Database and activity history

- **Tables:** subclass `MilesModel` (`src/miles/db/base.py`) in a `src/miles/db/` module, imported in `src/miles/db/models.py`. The house pattern is `AUTOINCREMENT` through `__table_args__`, named `CheckConstraint`s, fixed values as checked text and `UTCDateTime`. `src/miles/db/question.py` and its revision `e21617475b99` are good examples. "At most one open row" is a hand-written partial unique index (see "Open-row rules" in `docs/conventions/backend.md`).
- **Migrations:** `src/miles/migrations/versions/`, a single head, `eefb818b2246`. They run automatically at every start on the real database.
- **Commit rules:** routes commit explicitly. `create_db_engine` rolls back a failed commit itself. A write that depends on what the caller last read is a conditional `UPDATE` (compare-and-set), answering 409 `stale_write` in `miles.systems`.
- **Activity:** `record(engine, kind, item=(type, id), note=..., ...)` in `src/miles/activity/recorder.py`, called after the caller's own commit. It returns an id or `None`, never raises, and may drop the entry. Item types are `[a-z_]+`; ids are text of up to 200 characters; a note is up to 500.
- A new kind goes in `KINDS` in `src/miles/activity/entries.py` (now `section_opened`, `lapse`, `work_run`), with a test that it is stored. `tests/test_activity_entries.py` pins the exact tuple. No migration is needed.
- Entries can't be edited or deleted (`tests/test_activity_append_only.py`).
- `docs/TODO.md` ("Confirm that each later epic's data fits an activity entry") already expects #146 to keep the request and texts in its own table with an entry linking to it, as the issue's notes say.
- **`GET /api/activity`** reads by kind and day range, 50 per page. The entry carries only the item type and id. **No frontend code calls it: there is no activity history screen or client function.**

### 2.8 API and frontend

**API** (`src/miles/api/`)
- A feature is a module with an `APIRouter`, registered in `router.py`. Routes that lead to a Claude call are plain `def` and take `EngineDep`, `SettingsDep` and `AIServiceDep` from `deps.py`, never a session.
- Private text travels only in JSON bodies, because the access log prints URLs. Every route in `chat.py` and `presession.py` has an `_answers_failures` decorator, so no exception (and no text) reaches the server log.
- Errors use `error_response` in `errors.py`: `{detail, code, errors?}`. Bodies use `extra="forbid"`, `hide_input_in_errors=True` and a lone-surrogate check. A `POST` with nothing to send takes `{}`.
- `GET /api/chat/status` and `POST /api/chat/messages` return the budget, which the UI uses for its spend line.

**Chat screen** (`frontend/src/sections/Chat.tsx`, 859 lines)
- One card: heading row, scrolling conversation, status lines, `QuestionPanel`, text box. `MessageRow` renders text only, never HTML or Markdown.
- One text box serves messages and question answers. `viewOf` in `questionSet.ts` decides which, and `architecture.md` ("The Chat section") says to keep that rule in any change. `useQuestionBox.ts`, `useStrayEnter.ts` and `useFocusAfterDialog.ts` handle sending, stray Enters and focus.
- Ctrl+Enter sends and Enter makes a new line. Leaving Chat unmounts it and loses unsent state.
- Types and calls: `frontend/src/api/chat.ts`. Failure wording: `frontend/src/chat/failures.ts`.

**Actions and shortcuts** (`frontend/src/actions/registry.ts`): one entry per action, optionally limited to a `section`. An action reaches a component through a window event, as `activity/openLapseLog.ts` does.
- Taken globally: `L`, `?`, `Ctrl K`, `Alt` with `S`, `N`, `O`, `X`, `W`, and `Alt H` (Hours).
- Taken in Calendar: `D`, `W`, `P`, `T`, `N`, `R`. Taken by the reason prompt while it shows: `1` to `4`, `N`, `Esc`.
- Claimed by open PRs: `Alt D` (#410, Chat only) and `Alt F` (#342).
- A plain-key shortcut does nothing while focus is in a text field, and Chat puts focus in its text box on opening. While a modal dialog is open no registry shortcut runs.

**Sections** (`frontend/src/sections/registry.ts`): a section `id` is stored in the activity history, so it can never be renamed or reused. A section can have sub-pages.

**Reusable parts:** `ui/Dialog.tsx`, `ui/StatusMessage.tsx`, `ui/useRowGrid.ts`, `ui/useHeldKeyGuard.ts`, `ui/useWriteQueue.ts`, `ui/showError.ts`, `ui/dates.ts`, `forms/` (text areas, `Button`) and `activity/ChoiceList.tsx`. **There is no before-and-after or diff component, and no diff code in the backend.**

**Design** (`docs/design.md`): orange (`--color-attention`) is for warnings and debt only, and there is no red or green pair for removed and added lines. Raw colours fail `frontend/src/styles.test.ts`. Nothing may be told by colour alone. New screens need a mockup or screenshot shown to the owner. Every screen must work at 800 x 600.

### 2.9 Open PRs that overlap

**PR #410 (ML-42, #220)** is the closest precedent. As of its head `3df7b83` it:
- adds `src/miles/ai/design.py` and `src/miles/api/design.py`: Sonnet drafts, a stateless server and approval through a save route;
- gives `build_prompt` an `instructions` parameter and moves the data rules into a shared `_DATA_RULES`;
- adds `design_output_tokens` and `design_example_chars` to `Limits`, a special case for its request type in `AIService`, and a 240-second timeout for replies over 2,000 tokens;
- makes `load_owner_files` also read `systems/designed/`, and adds `OwnerFile.work` for the ARRO work document;
- replaces the chat card with a design view opened by a button or `Alt D`, held in a module store so it survives leaving Chat, with plain `A` to approve and `D` to discard;
- wraps most of `Chat.tsx`'s markup, so other edits there will conflict.

Its designed systems are documents this epic may change, once merged (issue note, 2026-12-27).

| PR | Overlap |
|---|---|
| #406 (#219, older messages) | `conversation.py`, `context.py`, `budget.py`, `Chat.tsx`, `chat.ts`, a migration |
| #409 (#377, skipped files) | `files.py`, `conversation.py`, `Chat.tsx`, `chat.ts`, a migration |
| #417 (`/clear`) | `Chat.tsx`: a typed command handled in the frontend and never sent, the first of its kind |
| #342 (#329, feedback notes) | `registry.ts` for actions and sections, `Shell.tsx`, `models.py`, `router.py`, a migration |

### 2.10 Import rules and tests

- `miles.ai` may import `miles.config`, `miles.privatefiles`, `miles.db` and `miles.activity`, and no other service package (`tests/test_ai_imports.py`). No other service package may import `miles.ai`. A new service package needs its own guard test and an entry in `tests/test_api_imports.py`.
- `tests/conftest.py` points the database and private folder into `tmp_path` and refuses outside connections. Fixtures: `settings`, `engine`, `ai_app`, `ai_client`, `fake_claude`.
- `tests/fake_claude.py`: `FakeClaudeClient` queues replies and records requests; `make_reply(stop_reason="max_tokens")` gives a cut-off reply.
- `tests/test_ai_files.py` (`Owner.write`, `sections`) and `tests/test_ai_documents.py` (`made_up_root`, link and unsafe-folder cases) have helpers for synthetic documents.
- `tests/test_privatefiles.py` covers the atomic write, and `tests/test_activity_contract.py` shows the recording contract.
- `tests/test_ai_budget.py` and `tests/test_ai_context.py` pin limits and prompt wording.
- `tests/fake_claude_server.py` (`npm run fake-claude`) is the by-hand check. It writes only `active-system.md` and always gives one canned reply, so it can't produce a usable edit as it stands.
- Frontend tests sit beside their files, in jsdom. Dialog tests use `test-dialogs.ts`; tests that render `App` use `stubFetchBesideTimer`.

### 2.11 Docs that describe this area

- `docs/architecture.md`: "System document", "Other files", "Prompt assembly", "AI service", "Activity history", "The Chat section", "Why chat is built this way", the routes list, the model registry and the "Where code goes" table.
- `docs/conventions/backend.md` and `frontend.md`. The issue says to take the conventions from `README.md`; they have since moved here.
- `docs/design.md`, `docs/TESTING_AND_EVALUATION.md`, `docs/manual-tests/` (one file per feature) and `docs/TODO.md`.

## 3. Technical concept

Module and route names below are proposals; the contracts between the parts are what matters. Section 7 lists every choice here that the issue doesn't state.

### 3.1 Overview and data flow

```
owner message "System change: ..."          (typed now, spoken once #73 exists)
  -> send_message (shared path, 2.6) stores it as usual
  -> deterministic prefix rule: change request, not a question
  -> editable-document reader: raw bytes of every system document, split into sections with line ranges
  -> selection (2.5) picks the sections to send, within the budget limits
  -> one Claude call: request_type "system_change", quality "high"
  -> reply parsed and checked by code against the raw text
  -> system_change row, status "draft" (the file is untouched)
  -> MILES chat message: a fixed sentence pointing to the review
owner presses Alt C -> review dialog -> A (approve) / D (discard) / edit
  approve -> file still as drafted? -> copy of previous version -> atomic write -> row "applied" -> activity entry
Alt C later -> recent changes list -> U undoes the newest one
```

Five parts, with these responsibilities:

| Part | Where | Does |
|---|---|---|
| Editable-document reader | `miles.ai` (new module) | Reads system documents without losing bytes; gives sections with line ranges; applies a line-range edit to the raw text |
| Change drafting | `miles.ai` (new module) | Builds the prompt, makes the call, parses and checks the reply, stores the draft |
| Change store and writer | `miles.ai` (same or a sibling module), `miles.db` (table), `miles.privatefiles` (copy helper) | Approve, discard, undo, list, crash recovery, previous-version copies, activity entries |
| API | `src/miles/api/` (new router) | Review, approve, discard, list, undo |
| UI | `frontend/src/` | Review and recent changes dialog, registry actions, chat status line |

Everything stays in `miles.ai` plus `miles.db`, `miles.privatefiles` and `miles.activity`, which the import rule (2.10) already allows. No new service package.

### 3.2 Recognising a change request

- **Rule:** after leading whitespace is removed, the message starts with `system change` (any case), followed by end of text, whitespace or one of `: , . - ;`. The rest of the message, with that separator and surrounding whitespace removed, is the request. An empty request fails with `change_empty` and makes no call.
- **Where:** in `miles.ai.conversation`, inside the shared answering path that both `send_message` and `retry_message` use. So it applies to every input, including voice (#73) and a retry of a failed request, with nothing in the frontend deciding.
- It is a pure function of the message text: no Claude call, no setting, no state.
- A change request does not also get a chat answer: one message, at most one Claude call, as now.
- The chat system prompt's "You can't change anything" (risk 14) gains one sentence telling Claude that the owner changes a system document by starting a message with "System change", so it can say so when asked. The pinned prompt tests and the matching rows in `docs/TESTING_AND_EVALUATION.md` change with it.
- **Rejected:** asking Claude to classify each message (an extra call on every message, and a question could become an edit by accident, which #220 forbids for its own flow); a `/change` command handled in the frontend as PR #417 does for `/clear` (voice would miss it, risk 17); a separate mode or route for requests (same problem: `send_message` is the one path voice uses).

### 3.3 Editable-document reader

The existing readers can't be used for writing (risk 2), so this is a new reader. It doesn't replace them: chat keeps `load_system_document` and `load_owner_files`.

- **Which files:** `active-system.md`, every other `.md` and `.txt` file directly in `<private_dir>/systems/`, and the same in `systems/designed/` if that folder exists. No other subfolder. Names starting with `.` are skipped, as `_Reader.names` does.
- **Safety, same as the existing readers:** `check_private_dir` first, with `OSError` counted as unsafe; 1 MiB size limit.
- **Stricter than the existing readers, because it leads to a write.** A file is *not editable* (and is left out of drafting) when it is a link or junction, is not a regular file, is over the size limit, or is not valid UTF-8. A file with mixed line endings is editable; the edit uses the line ending of the line just before the edit (or the file's first line ending, or LF in a file with none).
- **Document key:** the path relative to `systems/` with forward slashes, for example `active-system.md` or `designed/sleep.md`. It is stored in the database and shown to the owner. It is never sent to Claude, logged, put in an error, or used as an activity item id.
- **Raw model:** the exact bytes, their SHA-256, whether there is a BOM, and the lines with their own line endings kept.
- **Sections:** split at ATX headings outside code fences with the same heading and fence rules as `split_document` (share the code, don't copy the regular expressions). Each section has its `heading_path`, its title for display, and its first and last line number in the raw file, heading line included. Text before the first heading is a section headed with the document's title.
- **Title:** as `load_owner_files` works it out (first heading, else the tidied file name); the active document is "Active system".
- **Edit function (pure):** given raw bytes, a line range and replacement lines, returns new bytes in which only that range differs. Replacement lines get the line ending chosen above. A replacement that ends the file keeps the file's existing final-newline state.

### 3.4 Drafting the edit

**Context sent (least-context rule).** The sections of all editable documents form one pool. `parts_to_send` / `select_parts` choose from it by the request's words, within `limits.document_chars` for the budget state. Each sent section is a `DataSection` labelled with a number and its heading path, never a file name. The prompt uses the per-request marker rules in `context.py`, so document text is data (risk 13). No chat history and no non-system files are sent.

**Instructions.** `build_prompt` needs a way to take instructions other than the chat ones. PR #410 adds exactly that (an `instructions` parameter and a shared `_DATA_RULES`). Use it if it has merged; otherwise add the same shape here, so whichever merges second has a trivial conflict.

**Call.** `AIRequest(request_type="system_change", origin="owner", essential=True, quality="high", ...)` with the state's normal `max_output_tokens`. No new limit and no longer timeout are needed, because the reply holds only the changed lines.

**Reply format** (plain text, since the client has no structured output):

```
SECTION: <number of one sent section>
FIND:
<whole lines copied exactly from that section>
REPLACE:
<the lines that replace them; may be empty>
CONFLICT: <section number> | <the conflicting line, copied exactly>      (zero or more)
```

or the single line `NONE` when no sent section fits the request. To add text, Claude copies the line it goes after into `FIND` and repeats it in `REPLACE` with the new lines.

**Checks by code** (deterministic; any failure means no draft and a failure code on the message):

1. The outcome is `ok`. `truncated` and `refused` are never usable (risk 9).
2. The reply parses, and `SECTION` names a sent section.
3. `FIND` is at least one line and matches a run of whole lines in that section **exactly once**, comparing line text without line endings. Zero or several matches is a failure, not a guess (risk 8).
4. Lines that are the same at the start and at the end of `FIND` and `REPLACE` are trimmed off, so the stored change is the smallest line range that differs. An addition therefore has an empty "before" and a position. If nothing differs, it is a failure.
5. Each `CONFLICT` is kept with the heading path and document title of the section it names. If its quoted line isn't found exactly in that section, the conflict is still shown, marked as "wording not found in the document". A `CONFLICT` naming an unknown section is dropped.

**Result.** A `system_change` row with status `draft` (3.5), and a MILES chat message with fixed wording written by code, such as: `I drafted a change to "<section title>". Press Alt C to review it.` It is stored like any reply (`outcome="ok"`, `advisory=True`, `context_headings` = the heading paths sent), so the chat screen needs no new message type. If `AIResult.downgraded` is true, the row records it and the review says the cheaper model drafted it (risk 10).

**Failure codes** added to `FAILURE_CODES`, each with wording in `frontend/src/chat/failures.ts`. They are stored on the owner's message like the existing ones, so retry works unchanged:

| Code | When | Claude call made |
|---|---|---|
| `change_empty` | Nothing after the prefix | no |
| `change_draft_open` | Another draft is waiting for review | no |
| `change_no_documents` | No editable system document, or the private folder is unsafe | no |
| `change_no_section` | Claude answered `NONE` | yes |
| `change_unusable` | Any check above failed, or the reply was cut off or refused | yes |

The existing codes for no key, budget hard stop and an unavailable service apply as they do for chat.

**Rejected:** Claude returning the whole rewritten section or document (hits the 2,000-token cap, needs #410's special limits, and lets Claude alter lines nobody asked about, risk 11); line numbers instead of `FIND` text (a wrong number can't be detected by code, a wrong `FIND` can); a first call to pick the section and a second to draft (twice the cost for a twice-a-week action; the word-match selection already narrows the context).

### 3.5 Data: the `system_change` table

One new table in `src/miles/db/`, following the house pattern (2.7), with one migration.

| Column | Meaning |
|---|---|
| `id` | AUTOINCREMENT |
| `status` | `draft`, `applying`, `applied`, `undoing`, `undone`, `discarded`, `needs_check` (checked text) |
| `request_text` | The request in the owner's words, without the prefix |
| `message_id` | The owner's chat message, nullable, `SET NULL` on delete, so clearing a conversation never removes a change |
| `document_key` | 3.3 |
| `document_title`, `heading_path` (JSON list) | For display and the history |
| `start_line`, `before_line_count` | Where the change sits in the file as drafted |
| `before_text` | The affected lines as they were (may be empty for an addition) |
| `after_text` | The replacement: Claude's draft, overwritten by the owner's version on approval |
| `owner_edited` | Whether the approved text differs from the draft |
| `conflicts` | JSON list of `{document_title, heading_path, line, found}` |
| `checked_headings` | JSON list of the heading paths that were sent |
| `downgraded` | The draft came from the cheaper model |
| `base_sha256` | Hash of the whole file when drafted |
| `after_sha256` | Hash the file will have once applied; set when approval starts |
| `copy_name` | File name of the previous-version copy; set when approval starts |
| `created_at`, `decided_at`, `undone_at` | `UTCDateTime` |

Rules:

- **At most one open row** (`draft`, `applying` or `undoing`), as a partial unique index (the "open-row rules" convention). A new request while one is open fails with `change_draft_open` before any paid call.
- Every status change is a conditional `UPDATE` on the expected current status (compare-and-set). A lost race answers 409 `stale_write`, as in `miles.systems`.
- Rows are never deleted by this feature. Discarded drafts stay as `discarded` rows and don't appear in the recent changes list.
- `before_text`, `after_text`, `request_text`, `conflicts` and the titles are private. They never appear in a log, an exception message or an activity entry's item fields (risk 23).

### 3.6 Approve, discard, undo and crash recovery

**Approve** (`after_text` comes from the review, edited or not):

1. Read the file again with the editable-document reader. If it is no longer editable, or its hash differs from `base_sha256`: 409 `document_changed`, nothing written, the row stays `draft`. The review then offers only discard; the owner asks again. There is no automatic re-fit of the draft to the changed file.
2. Compute the new bytes with the pure edit function, and their hash.
3. Compare-and-set `draft -> applying`, storing `after_text`, `owner_edited`, `after_sha256` and `copy_name`; commit.
4. Write the previous-version copy (below).
5. `write_bytes_atomic` the new bytes to the document.
6. Compare-and-set `applying -> applied` with `decided_at`; commit.
7. `record(engine, "system_change_applied", item=("system_change", id))`, after the commit, with no note.

If step 4 or 5 raises `OSError` (for example a Windows lock, risk 6), the row goes back to `draft` and the answer is 409 `document_busy`. The document is intact, because the atomic write leaves the old file in place.

**Discard:** compare-and-set `draft -> discarded`. No file is read or written.

**Undo:**

- Allowed only for the row with the highest id among `applied` and `undone` rows, and only if it is `applied`. So once the newest change is undone, nothing can be undone until another change is applied. Otherwise 409 `not_latest`.
- The file's current hash must equal `after_sha256`, else 409 `document_changed`. The copy named by `copy_name` must exist and hash to `base_sha256`, else 409 `copy_missing`.
- Then, like approve: `applied -> undoing`; a new copy of the current file; atomic write of the copy's bytes; `undoing -> undone` with `undone_at`; `record(engine, "system_change_undone", item=("system_change", id))`.
- There is no redo. Undo is refused while a draft is open (the one-open-row rule covers it).

**Crash recovery (risk 4).** A row left in `applying` or `undoing` means a crash between the status change and the last commit. It is settled by code the next time changes are read (at start-up and before any list, review, approve or undo), by comparing the file's hash:

| Row | File hash equals | Becomes |
|---|---|---|
| `applying` | `after_sha256` | `applied` (and the activity entry is recorded) |
| `applying` | `base_sha256` | `draft` |
| `undoing` | `base_sha256` | `undone` (and the activity entry is recorded) |
| `undoing` | `after_sha256` | `applied` |
| either | anything else, or the file can't be read | `needs_check` |

A `needs_check` row is shown in the list with a plain line saying MILES couldn't confirm the document's state and naming the copy file. It is terminal and can't be approved or undone.

**Previous-version copies.**

- Folder: `<private_dir>/system-history/`. It is outside `systems/`, so no reader treats a copy as a system document (risk 5), and inside `private/`, so backups include it (2.4).
- Name: `<UTC timestamp>-<change id>-<apply|undo>.bak`. The name holds no document name, and `.bak` is not a suffix any reader lists.
- Content: the exact bytes of the file before the write.
- Written with a new-file-only helper in `miles.privatefiles` (PR #410's `create_bytes_atomic` if it has merged, otherwise the same function added here), after `check_private_dir`.
- Copies are never deleted by MILES.

**Activity.** Two new kinds in `KINDS`: `system_change_applied` and `system_change_undone`, item type `system_change`, item id the row id as text, no note. The pinned tuple in `tests/test_activity_entries.py` changes. Because `record` may drop an entry (risk 28), the table is the reliable record, and the recent changes list reads only the table.

### 3.7 API

A new router, registered in `router.py`, in the style of `chat.py`: plain `def` routes, `_answers_failures`, `error_response`, bodies with `extra="forbid"` and `hide_input_in_errors=True`, private text only in JSON bodies.

| Route | Does | Errors |
|---|---|---|
| `GET /api/system-changes/open` | The open draft's review data, or `null` | |
| `POST /api/system-changes/{id}/approve` `{after_text}` | 3.6 approve; returns the applied change | 404; 409 `stale_write`, `document_changed`, `document_busy`; 422 |
| `POST /api/system-changes/{id}/discard` `{}` | 3.6 discard | 404; 409 `stale_write` |
| `GET /api/system-changes?before=<id>` | `applied`, `undone` and `needs_check` rows, newest first, 50 per page, with `can_undo` on at most one | |
| `POST /api/system-changes/{id}/undo` `{}` | 3.6 undo | 404; 409 `stale_write`, `not_latest`, `document_changed`, `copy_missing`, `document_busy` |

- Review data: `id`, `request_text`, `document_title`, `document_key`, `heading_path`, `before_text`, `after_text`, `conflicts`, `checked_headings`, `downgraded`, `created_at`, and `document_changed` (worked out on read, so the review can say so before the owner presses approve).
- `after_text` on approve: at most 20,000 characters, no lone surrogates, no NUL. Line endings in it are normalised to the document's. It may be empty (the lines are removed) unless `before_text` is empty too.
- `GET /api/chat/status` and the `POST /api/chat/messages` response gain `open_system_change` (an id or `null`), so the chat screen knows a draft is waiting without a second request.
- Starting a request has no route of its own: it is `POST /api/chat/messages`.

### 3.8 UI

`docs/design.md` requires a mockup or screenshot shown to the owner before a new screen's look is settled; the review and the list are new, so their look needs that step. What is fixed here is behaviour and keys.

- **One dialog, "System changes"**, built on `ui/Dialog.tsx` (modal, opened only by the owner, at most 42rem wide, works at 800 x 600 with the long parts scrolling inside it). `Alt C` opens it from any section; it is a registry action. While a draft is open it shows the **review**; otherwise the **recent changes list**. It never opens by itself.
- **In the chat:** MILES's fixed reply already says a draft is ready. While a draft is open, a status line above the text box says a system change is waiting and names `Alt C`. The text box, `viewOf` and the question logic are not changed (risk 20). A second registry action, "start a system change" (command palette, Chat only, no shortcut), opens Chat and puts `System change: ` in the text box.
- **Review:** the request; the document title (and the document key when two documents share a title); the section's heading path; a "Before" block and an "After" block of plain monospace text, told apart by their labels and position, not by colour (no red and green, no attention colour); the conflicts, each with its section and line; the "sections checked" list; the downgraded and document-changed notes when they apply.
  - Focus starts on the dialog's approve button, not in a text field, so plain keys work: `A` approve, `D` discard, `E` puts focus in the After text area, `Esc` closes the dialog and leaves the draft waiting.
  - In the text area, typing is text. `Esc` returns focus to the buttons (keeping the edit), and `Ctrl+Enter` approves, matching the chat's send key.
  - `A`, `D` and `Ctrl+Enter` use `useHeldKeyGuard`, so a held or repeated key from the chat can't approve an unread draft (risk 19).
  - The draft lives on the server, so leaving Chat, closing the dialog or restarting MILES loses nothing except an unsaved edit of the After text (risk 21).
  - After approve or discard the dialog shows the list.
- **Recent changes list:** rows newest first through `ui/useRowGrid.ts`: date, document, section and the request, with status shown in words for `undone` and `needs_check`. `Enter` on a row shows its before and after text. `U` undoes the newest change when `can_undo` is true, with no confirmation dialog (a copy is kept, so it is recoverable). Older pages load on reaching the end.
- Error wording for the 409 codes goes through `ui/showError.ts` and the dialog's error line.
- No accessibility work (hard rule 10).

### 3.9 Docs and tests

- `docs/architecture.md`: a new section for system changes; updates to "Why chat is built this way" (chat can now start a change, Claude still has no tools and code does every write), the routes list, the model registry and "Where code goes".
- `docs/conventions/backend.md`: the rule that anything that overwrites a private document goes through the editable-document reader and the copy-then-atomic-write sequence.
- `docs/design.md`: the review and list, once the owner has seen them. `docs/manual-tests/`: one file for this feature. `docs/TESTING_AND_EVALUATION.md`: the changed prompt rows. `docs/TODO.md`: the "fits an activity entry" item for #146 is settled.
- Tests use synthetic documents and `FakeClaudeClient` only. Byte-level cases must include a BOM, CRLF, mixed endings, no final newline, repeated headings, a duplicated line, a link and invalid UTF-8.
- `tests/fake_claude_server.py` gives one canned chat reply (2.10). For the by-hand check it needs to answer a `system_change` request with a reply in the 3.4 format that fits its own synthetic document.

## 4. Non-functional requirements

**Safety of the documents**
- No path writes a system document without the owner's approval of that exact text.
- A write changes only the approved line range. All other bytes are identical, including BOM and line endings.
- Every write is atomic and is preceded by a full copy of the previous bytes. A failed or interrupted write leaves either the old file or the new one, never a partial file.
- MILES never overwrites a file that changed since it was last read for this change (hash check on approve and on undo).
- Links, non-regular files, oversized files and files that aren't valid UTF-8 are never written.
- Only files in `private/systems/` and `private/systems/designed/` can be changed. Only `private/system-history/` receives copies.

**Privacy**
- Document text, request text and file names never reach a log, an exception message, a URL, a fixture, an issue, a PR or a doc. Tests use synthetic data.
- Claude receives only the selected sections and the request: no file names, no chat history, no other files.
- Text from documents is sent as data under the per-request marker rules.

**Cost**
- One Claude call per change request, through `AIService`, logged in `ai_call`. Approve, discard, list and undo make no call.
- `change_empty`, `change_draft_open` and `change_no_documents` are decided before any call.
- Input is bounded by the budget state's `document_chars`; output by its `max_output_tokens`. Past the cap the service's own downgrade and hard stop apply, and the review says when the cheaper model was used.

**Speed and effort (hard rule 7)**
- A change takes: one typed (or spoken) sentence, one wait for the draft (at most the client's 60-second timeout), `Alt C`, `A`. No document or section is chosen by hand, and nothing is re-entered.
- Approve, discard, undo and opening the list answer without a Claude call, so they feel immediate (well under a second for a 1 MiB document).
- Keyboard-first: every step works without the mouse. `Alt C` is in the shared action registry; the dialog's own keys are shown beside their buttons.

**Determinism (hard rule 2)**
- Recognising a request, choosing context, validating the reply, applying the edit, the hash checks and crash recovery are code. Claude only proposes wording and names possible conflicts.

**Design**
- Follows `docs/design.md`: the Dialog pattern, tokens only (no raw colours), nothing told by colour alone, works at 800 x 600. The new look is shown to the owner before it is settled.

**Compatibility**
- Works on Windows (the owner's machine) and Linux (CI). Nothing depends on the desktop window, so it works in a browser tab and later on the always-on box.
- Ordinary chat behaviour is unchanged for every message that isn't a change request.
- No new dependency, framework or service.

## 5. Out of scope

From the issue:
- Editing structured system definitions after migration (#10).
- Creating new systems or new documents (#41, #42, #220). This epic only changes documents that exist.
- MILES suggesting changes by itself (#9, #69).
- Importing from Apple Notes (#355).
- Editing any file outside `private/systems/`.
- Building voice input (#73). Only the shared path is kept voice-ready.

Decided in this scope:
- More than one edit per request: several separate places, several sections or several documents at once. A request that needs it fails as `change_no_section` or `change_unusable`, and the owner asks in smaller steps.
- Resolving a conflict, or editing the conflicting rule as part of the same change.
- A complete conflict check across all documents. Only the sections sent are checked, and the review says which.
- Re-fitting a draft to a document that changed after drafting. The owner asks again.
- Undo of anything but the newest change, redo, and undo of an undo.
- Deleting, trimming or browsing previous-version copies from the UI. Restoring from a copy by hand is a file copy.
- A word-level or coloured diff. The review is line-level before and after blocks.
- An activity history screen. Changes are read back by date in the recent changes list; the activity entries are reachable through the existing `GET /api/activity`.
- Renaming, moving or deleting documents; creating or removing whole documents.
- Rewriting earlier chat answers that quote an old rule (risk 15).
- Changing how chat reads documents, the budget limits, the Claude client (tools, structured output, streaming, timeout) or the cap.
- Encrypting the stored before and after text. It sits in `miles.db` like chat messages do.
- Any accessibility work (hard rule 10).

## 6. Risks and hazards

### Writing the owner's documents

1. **This is the first code to overwrite the system documents.** After #355 they are the only up-to-date copy, and full backups (#40) aren't finished. A bad write matters more here than in any existing feature.
2. **Writing back what the readers return would damage the file.** They lose the BOM, CRLF, invalid bytes, heading lines and outer blank lines (2.3). "Writes exactly that change" and "byte for byte unchanged" both depend on the original bytes.
3. **The file can change between draft and approval, or between approval and undo.** The owner or the planning session can edit it in another program. `write_bytes_atomic` doesn't detect this and would replace those edits silently.
4. **The file and the database can't share a transaction.** A crash or a locked database between the file write and the commit leaves a changed document with no history row, or the reverse. Undo and the recent changes list read the table.
5. **Where the previous version is kept matters.** An `.md` or `.txt` copy directly in `systems/` would be read by the chat as another system document, so old rules would compete with new ones. PR #410 also reads `.md` files in `systems/designed/`. Files ending in `.tmp` are left out of backups, and `private/webview` is deleted when the window closes.
6. **Windows file locks.** `os.replace` can fail with `PermissionError` while another program holds the file open. CI runs on Linux only, so this shows up only on the owner's machine.
7. **Links and unsafe folders.** `_Reader` refuses links below the private folder, while `load_system_document` only checks that the resolved path is safe. So `active-system.md` may legitimately be a link today, and `os.replace` on a link would replace the link, not its target.
8. **Finding the place to edit is ambiguous.** Heading paths can repeat, titles can be shared by two files, the same line can occur twice, and `Match` excerpts can have gaps.

### Claude's part

9. **Output is capped at 2,000 tokens (1,000 past the cap) and 60 seconds.** A reply that restates a long section can be cut off, and `truncated` comes back as a normal result. Treating it as complete would delete the rest of the section.
10. **Sonnet becomes Haiku past the cap**, although the issue wants Sonnet because exact wording matters. Only `AIResult.downgraded` tells.
11. **Replies are free text.** There is no structured output, so a malformed or paraphrased answer must be expected. Claude can also change lines that weren't asked about.
12. **Conflict flags can't be complete under the least-context rule.** Claude sees only the parts that word matching chose. A contradicting rule in different words, in another document, or dropped for size isn't seen. Past the cap the active document shrinks to 8,000 characters. A silent "no conflict" would mislead.
13. **Document text is data.** A document may hold lines that read as instructions. The marker rules in `context.py` cover this only for prompts built by `build_prompt`.
14. **The chat prompt says MILES can't change anything.** As long as it does, chat replies will contradict this feature. The wording is pinned by tests and by rows in `docs/TESTING_AND_EVALUATION.md`.
15. **Old answers stay in the history.** After an edit, up to 12 earlier turns can still quote the old rule.

### Telling a change request from a question

16. **There is no routing in the chat.** "Chats past 15 minutes count as debt" can be read as a statement, a question or a change. Guessing costs an extra call, or starts an edit by accident. #220 demands one clear way to begin, "so an ordinary question never turns into one by accident"; #146 doesn't say how a request is recognised.
17. **`send_message` is the shared path for voice (#73).** An entry point only in the frontend would miss the requirement that spoken requests work with nothing extra built.

### Keyboard and UI

18. **One-key approve and discard clash with typing.** Chat's focus normally sits in the text box, where plain keys are text, and the draft is editable. PR #410's `A` and `D` work only outside text fields.
19. **A held or repeated key could approve something unread.** Existing guards: `useHeldKeyGuard`, `useStrayEnter`, and the 500 ms hold in the question flow.
20. **The Chat text box logic is fragile.** It joins messages, question answers, focus rules and scroll holding, with about 4,300 lines of tests. `architecture.md` warns that a wrong change can send an answer to the wrong question or to Claude.
21. **Leaving Chat drops its state.** An unapproved draft that lives only in the component is lost, though it was paid for.
22. **No approved look for a before-and-after view.** The palette has no colours for it, and orange is reserved for warnings and debt.

### Privacy

23. **The before and after text is private and long-lived.** It would sit unencrypted in `miles.db` and in the upgrade copies beside it, as chat messages do now. Database exceptions carry bound values in `params`, so they must never be logged.
24. **No file name may reach Claude, a log or an error**, but writing back needs the name. `OwnerFile` deliberately has none.
25. **Whether the ARRO work document is included isn't stated.** #146 covers "the documents in `private/systems/`", while #220 keeps that one out of design calls. The chat does send it.

### Coordination

26. **Overlap with PR #410 is the largest schedule risk.** Both change `build_prompt`, `Limits`, the output cap, `files.py`, `privatefiles.py`, `registry.ts` and `Chat.tsx`. Built separately, each gets its own drafting path and approval UI. Its details can still change before it merges.
27. **Migration heads will clash.** PRs #342, #406 and #409 each add a revision on `eefb818b2246`. Whichever merges later must re-point its `down_revision`, or MILES won't start.
28. **`record` can drop the activity entry**, so the change can be missing from the history although it was applied. The epic's own table has to be the reliable record. The issue's "appears in the activity history" can only be tested where no lock interferes.
29. **"Read back by date" has no screen to build on**, because no UI shows the activity history.

### Introduced by the design in section 3 (define-done pass)

30. **The prefix rule can misfire both ways.** A question that happens to start with "System change" becomes a paid drafting call (nothing is written, and the draft can be discarded). A request phrased without the prefix gets an ordinary chat answer, so the chat prompt must tell Claude to point the owner to the prefix. Speech-to-text may also write the prefix differently ("Systems change", "System, change"); only #73 can show that.
31. **The reply format depends on Claude copying lines exactly.** Trailing spaces, smart quotes, tabs or list markers that Claude normalises make `FIND` miss, and the request fails as `change_unusable` after a paid call. The comparison rule (exact, apart from line endings) is deliberately strict; loosening it trades failed drafts for wrong matches.
32. **A section larger than the budget's document limit can never be sent**, so it can never be edited. `select_parts` skips a part that doesn't fit, and past the cap the limit is 8,000 characters. The real documents weren't opened, so whether such a section exists is unknown.
33. **The combined pool changes what "least context" means.** Sections from every system document compete for one limit, so a large active document can crowd out the document the request is really about. Selection is by shared words only.
34. **Refusing links may block the active document.** If `active-system.md` is a link today (risk 7), every request about it fails as not editable until the owner replaces the link with a real file.
35. **One open draft blocks all further requests.** A forgotten draft makes every later request fail with `change_draft_open` until the owner opens `Alt C` and decides. The chat status line is the only reminder.
36. **Undo without confirmation** relies on `useHeldKeyGuard` and on the copy. A mistaken `U` can't be redone in MILES; the owner would restore the `-undo.bak` copy by hand.
37. **Copies are never deleted**, so `private/system-history/` grows by up to the document's size per change, and every backup includes it. At about two small changes a week this is small, but nothing bounds it.
38. **Crash recovery runs on reads**, so it must be safe to run twice and concurrently with an approve in the same process. The compare-and-set updates cover the database side; a recovery that reads the file while another thread is between copy and write could wrongly choose `needs_check`. One process-wide lock around approve, undo and recovery avoids it.
39. **The pinned chat prompt wording changes** (3.2). PRs #406, #409 and #410 touch the same prompt and tests, so the wording change conflicts with whichever lands around it.
40. **`Alt C` and the `A` / `D` keys** must be checked against the registry at build time: PR #410 uses `A` and `D` in its own view and `Alt D` in Chat, and other open PRs may claim `Alt C` first.
41. **A fixed MILES reply sits in the chat history** and is sent to Claude as an assistant turn in later questions. It mentions `Alt C`, which may lead Claude to repeat it in unrelated answers.

## 7. Assumptions and open questions

Under `/autoship` nothing was asked. Each choice the issue doesn't state is recorded here. Those marked **(behaviour or data)** change what the owner sees or what is stored.

### Assumptions

1. ASSUMED: a change request is a message that starts with the words `System change`, recognised by code in the shared `send_message` path **(behaviour)** (because #146 doesn't say how a request is recognised, #220 demands a start that an ordinary question can't trigger by accident, and voice must work with nothing extra, which rules out a frontend-only command or mode).
2. ASSUMED: a change request gets no chat answer, only the draft and a fixed MILES sentence pointing to the review **(behaviour)** (because the chat allows one Claude call per message and the drafting call uses it).
3. ASSUMED: one request makes one edit: one continuous run of lines, in one section, in one document **(behaviour)** (because the issue speaks of "which system document and section" and a review of "only the affected lines", and one range keeps the write checkable).
4. ASSUMED: Claude returns the lines to find and their replacement, not a rewritten section, and code rejects the draft unless the lines occur exactly once **(behaviour)** (because output is capped at 2,000 tokens, replies are free text, and exact wording matters).
5. ASSUMED: all documents in `private/systems/` can be changed, including the ARRO work document, plus `systems/designed/` if it exists **(behaviour)** (because the issue says "the documents in `private/systems/`" and its 2026-12-27 note adds the designed ones; risk 25).
6. ASSUMED: a document that is a link or junction, isn't valid UTF-8, or is over 1 MiB can't be changed by request **(behaviour)** (because a write through a link replaces the link, and a file that can't be read losslessly can't be written back exactly).
7. ASSUMED: only one draft can wait at a time; a new request while one waits is refused before any Claude call **(behaviour and data)** (because two drafts against the same file would invalidate each other, and refusing costs nothing).
8. ASSUMED: if the document changed between drafting and approval, approval is refused and the owner asks again; MILES doesn't re-fit the draft **(behaviour)** (because silently replacing outside edits is the worst outcome, and re-fitting is extra logic the issue doesn't ask for).
9. ASSUMED: undo covers only the newest change, only while the file is exactly as that change left it, and there is no redo; once it is undone, nothing can be undone until the next change **(behaviour)** (because the issue says "the most recent change can be reverted in one step" and no more).
10. ASSUMED: undo needs no confirmation dialog **(behaviour)** (because the issue says "one step", a copy is kept before the undo write, and a held-key guard prevents an accidental repeat).
11. ASSUMED: changes are stored in a new `system_change` table holding the request, document key and title, section, before and after text, conflicts, the sections checked, file hashes and the copy's name **(data)** (because the issue's pre-launch note asks for this epic's own table, and the hashes and copy name are what make approve, undo and crash recovery safe).
12. ASSUMED: discarded drafts are kept as rows and never shown in the recent changes list; no row is ever deleted **(data)** (because a kept row costs nothing and the draft was paid for; deleting is the alternative if the owner prefers less stored text).
13. ASSUMED: the stored "after" text is what was approved; Claude's original draft isn't kept separately, only a flag that the owner edited it **(data)** (because the issue asks for before and after text, not the draft).
14. ASSUMED: the full previous version of the file is copied to `private/system-history/` before every write, including an undo, and copies are never deleted **(data)** (because the issue requires a copy before writing, the folder must be outside `systems/` so the chat doesn't read old rules, and the files are small).
15. ASSUMED: two activity kinds are added, `system_change_applied` and `system_change_undone`, each linking to the row by id with no note **(data)** (because the pre-launch note asks for one linking entry, an undo is also a change to the systems, and the private text stays in the table).
16. ASSUMED: "read back by date" is met by the recent changes list (dated, newest first, paged) and the existing `GET /api/activity`; no activity history screen is built (because none exists and the issue asks only for a plain list).
17. ASSUMED: the review and the recent changes list are one modal dialog opened with `Alt C` from anywhere, showing the review while a draft waits and the list otherwise; it never opens by itself **(behaviour)** (because `docs/design.md` says a dialog is opened only by the owner, a modal keeps the fragile chat text box untouched, and `Alt C` is free on `main`).
18. ASSUMED: in the review, `A` approves and `D` discards when focus isn't in the text area, `E` starts editing, and `Ctrl+Enter` approves from the text area **(behaviour)** (because plain keys can't work while typing, `A` and `D` match PR #410, and `Ctrl+Enter` matches the chat's send key).
19. ASSUMED: a conflict never blocks approval; it is shown, and the review also lists the sections that were checked **(behaviour)** (because the issue says conflicts are "flagged, not resolved", and the least-context rule means the check can't be complete).
20. ASSUMED: past the spending cap a draft is still made by the cheaper model and the review says so **(behaviour)** (because the budget service owns that decision for every caller, and the owner reviews every draft anyway).
21. ASSUMED: the chat system prompt gains a sentence saying how the owner starts a system change **(behaviour)** (because it now says MILES can't change anything, which would contradict this feature).
22. ASSUMED: a "start a system change" action is added to the command palette, with no shortcut, which opens Chat and types the prefix (because the owner shouldn't have to remember the phrase, and typing two words needs no key of its own).
23. ASSUMED: the before and after view is line-level, two labelled blocks with no added colours (because the palette has no pair for removed and added text, and orange is reserved for warnings and debt).
24. ASSUMED: the drafting call sends no chat history and no files other than system documents (because the issue's least-context rule says to send only the sections the request needs).
25. ASSUMED: this epic doesn't wait for PR #410; where both need the same change (`build_prompt` instructions, a new-file-only write helper, reading `systems/designed/`), this epic uses #410's version if merged and otherwise adds the same shape (because #146 depends only on #17, #68 and #326).

### Open questions for the owner (none block the split)

- Is "System change" the phrase you want to start a request with, typed and spoken?
- Should the ARRO work document be changeable by request?
- Is `active-system.md`, or any other system document, a link rather than a real file? If so it can't be changed until it is a real file.
- Should discarded drafts be kept, or deleted?
- Should old previous-version copies ever be removed, and after how many?
- The review and list need your look at a mockup or screenshot before their appearance is settled (`docs/design.md`).
