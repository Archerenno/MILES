# System changes by request (ML-40): Tasks

Scope: plan/epics/issue-146-system-changes-by-request/scope.md

## T1: System changes: lossless document model and line-range edit
- Depends on: none
- Risk: low
- Issue: #418

### Description
The existing readers drop the BOM, line endings and heading lines, so nothing they return can be written back. This task adds the pure code that can: it turns a document's raw bytes into lines and sections, and applies an edit that changes only the given line range. Nothing calls it yet.

Touches `src/miles/ai/documents.py` (shares its splitting rules) and a new module in `miles.ai`.

Acceptance criteria:
- From raw bytes, the model gives the bytes, their SHA-256, whether there is a BOM, and the lines with their own endings. Invalid UTF-8 is reported as not editable, never replaced.
- Sections have a heading path, a display title and first and last line numbers in the raw file, heading line included. Repeated headings stay separate sections.
- Heading and fence rules are shared with `split_document`, not copied, and `split_document` behaves exactly as before.
- The edit returns new bytes that differ only in the given range. An empty range inserts; an empty replacement removes.
- New lines take the ending of the line just before the edit, else the file's first ending, else LF. The file's final-newline state is kept.
- Tests cover a BOM, LF, CRLF, mixed endings, no final newline, repeated headings, headings in code fences, and edits at the start and end of the file.

### Start prompt
Goal: build the pure, lossless document model for system changes. No file access, no database, no Claude call.

Read scope sections 2.3, 3.3 and 4 ("Safety of the documents"), and risks 2 and 8.

Key files: `src/miles/ai/documents.py` (`split_document`, `_HEADING`, `_FENCE`, `_ITEM_FENCE`), `tests/test_ai_documents.py`, `tests/test_ai_imports.py`.

Constraints:
- Refactor so one piece of code finds headings and fences for both `split_document` and the new sections. The existing tests must pass unchanged.
- Text before the first heading is a section headed with the document's title, which the caller passes in.
- Define one conversion between a run of lines and the text that later tasks store and show (`before_text`, `after_text`). It must tell "no lines" from "one blank line", and accept an owner's edit with or without a final newline. The scope doesn't settle this, so record the choice in the docstring.
- No `repr` or exception may hold document text.
- Add the module to `docs/architecture.md`.

Not in this task: finding and reading files in the private folder (T2), parsing Claude's reply (T3), writing any file (T6).

## T2: System changes: read the editable system documents safely
- Depends on: T1
- Risk: low
- Issue: #419

### Description
Adds the reader that finds the system documents that may be changed and loads each into the T1 model. It is stricter than the chat's readers because its result leads to a write. It reads only.

Touches the new `miles.ai` module, `miles.privatefiles.check_private_dir` and the title rule in `src/miles/ai/files.py`.

Acceptance criteria:
- Lists `active-system.md`, the other `.md` and `.txt` files directly in `<private_dir>/systems/`, and the same in `systems/designed/` if it exists. No other subfolder, and no name starting with `.`.
- Each document has a key (path relative to `systems/`, forward slashes) and a title: "Active system" for the active document, otherwise worked out as `load_owner_files` does.
- Leaves out links, junctions, non-regular files, files over 1 MiB and invalid UTF-8.
- An unsafe private folder, or an `OSError` while checking it, gives no documents.
- One document can be read again by its key. A key that points outside the two folders is refused.
- Tests cover each of these with synthetic files.

### Start prompt
Goal: a read-only loader that returns every editable system document, and one document by key.

Read scope sections 2.2 to 2.4, 3.3 and 4 (safety and privacy), and risks 7, 24, 25 and 34.

Key files: the T1 module, `src/miles/ai/files.py` (`_Reader`, `_stem_title`, `_system_file`), `src/miles/ai/documents.py` (`MAX_DOCUMENT_BYTES`, `load_system_document`), `src/miles/privatefiles.py`, `tests/test_ai_files.py` and `tests/test_ai_documents.py` (link and unsafe-folder helpers).

Constraints:
- Call `check_private_dir` before any read, on the resolved paths. Never show or store the reason it returns, because it names a folder.
- The key is private: never in a log, an exception message or a `repr`.
- Reuse the title rule; don't write a second one.
- Don't change what chat reads. `load_system_document` and `load_owner_files` stay as they are.
- Works on Windows and Linux. Junctions need their own check on Windows.
- PR #410 may have added `systems/designed/` handling to `files.py`. Check before starting.

Not in this task: writing or copying files (T6), choosing sections for Claude (T4).

## T3: System changes: parse and check Claude's drafted edit
- Depends on: T1
- Risk: low
- Issue: #420

### Description
Claude's reply is free text, so code must decide whether it is a usable edit. This task adds the pure parser and checks for the reply format in scope 3.4. The result is either a validated draft, "no section fits", or "unusable". It makes no call and stores nothing.

Acceptance criteria:
- Parses `SECTION`, `FIND`, `REPLACE` and zero or more `CONFLICT` lines, or the single line `NONE`.
- `SECTION` must name a sent section. `FIND` must match a run of whole lines in that section exactly once, ignoring line endings only. Zero or several matches is unusable.
- Lines equal at the start and end of `FIND` and `REPLACE` are trimmed, so the draft holds the smallest differing range. An addition has an empty "before" and a position. No difference is unusable.
- Each conflict keeps the document title and heading path of the section it names, its line, and whether that line was found exactly there. A conflict naming an unknown section is dropped.
- A malformed reply never raises past the module and never yields a partial draft.
- Tests cover duplicate lines, repeated headings, paraphrased lines, additions, removals, edits at section edges and each malformed shape.

### Start prompt
Goal: a pure function from reply text plus the numbered sections that were sent to a validated draft or a failure.

Read scope section 3.4 (reply format and checks 2 to 5), and risks 8, 11 and 31.

Key files: the T1 module (sections, line ranges, lines-to-text conversion).

Constraints:
- Deterministic code only. The comparison is deliberately strict: don't normalise spaces, quotes or list markers.
- The draft carries the document, its base hash, title, heading path, start line, number of lines before, before text, after text and conflicts. These match the columns in scope 3.5, but this task doesn't use the database.
- Line numbers refer to the raw file, so the T1 edit function can apply the draft directly. Prove it in a test: draft, apply, compare bytes.
- Document lines can look like the format's own keywords (for example a line `REPLACE:`). Decide how that is handled and make sure the outcome is a failure, never a wrong edit.
- No exception or `repr` may hold reply or document text.

Not in this task: the prompt, the Claude call, and the check on the reply's outcome (`ok`, `truncated`, `refused`), which are T4; storing the draft (T5).

## T4: System changes: draft an edit with one Claude call
- Depends on: T2, T3
- Risk: med
- Issue: #421

### Description
Adds the operation that turns a request into a validated draft: choose sections, build the prompt, make one high-quality call, check the reply. No product code calls it until T11, so it costs nothing yet.

Touches `src/miles/ai/context.py` (`build_prompt`), `selection.py`, `budget.py` limits and `AIService`.

Acceptance criteria:
- Sections of all editable documents form one pool, chosen by the request's words within the budget state's `document_chars`.
- The prompt holds only the request and those sections, each labelled with a number and heading path. No file name, chat history or other file is sent.
- One `AIRequest` with `request_type="system_change"`, `origin="owner"`, `essential=True`, `quality="high"` and the state's `max_output_tokens`.
- Returns the draft with the heading paths sent and `downgraded`, or fails with `change_no_documents` (no call made), `change_no_section` or `change_unusable`. A `truncated` or `refused` reply is always `change_unusable`.
- The service's own errors (no key, budget, unavailable) pass through unchanged.
- The ordinary chat prompt is unchanged, and its pinned tests pass as they are.

### Start prompt
Goal: `miles.ai` gets one function that takes settings, engine, the AI service and the request text, and returns a validated draft or a named failure.

Read scope sections 2.5, 3.4 and 4 (privacy, cost), and risks 9 to 13, 32 and 33.

Key files: `src/miles/ai/context.py`, `selection.py` (`parts_to_send`, `select_parts`), `budget.py` (`limits_for`), `service.py`, `conversation.py` (`_call_and_store` shows the pattern), `tests/fake_claude.py`, `tests/test_ai_context.py`, and the T2 and T3 modules.

Constraints:
- `build_prompt` needs a way to take other instructions. If PR #410 has merged, use its `instructions` parameter and `_DATA_RULES`. Otherwise add the same shape, so whichever lands second conflicts little.
- Keep the per-request marker rules: document text is data. Test a document line that reads as an instruction.
- The selection code works on `DocumentPart`, whose heading path isn't unique. Keep a sure link from each chosen part back to its raw section.
- The instructions ask Claude to copy lines exactly, change nothing that wasn't asked for, and name contradictions only among the sections sent.
- Don't import `miles.ai.conversation` here, because T11 makes it import this module.
- Don't change the limits, the client or the timeout.

Not in this task: the prefix rule, failure codes on messages and the chat prompt's wording (T11); storing drafts (T5).

## T5: System changes: `system_change` table and draft store
- Depends on: none
- Risk: med
- Issue: #422

### Description
Adds the table that is the reliable record of every change, with its migration and the operations that touch no file: add a draft, read the open one, discard it, and list past changes. Nothing writes to it in the product until T11.

Acceptance criteria:
- Table and columns as in scope 3.5, with named checks, one new migration, and `message_id` set to null when its message is deleted.
- At most one open row (`draft`, `applying`, `undoing`), enforced by a partial unique index. Adding a second gives a clear "draft already open" result, including when two adds race.
- Adding a draft takes the caller's session, so the caller can commit it together with other rows.
- Discard is a compare-and-set from `draft`. A lost race and an unknown id are separate, named errors.
- The list returns `applied`, `undone` and `needs_check` rows, newest first, 50 per page, with `can_undo` on at most one row. Discarded rows never appear.
- `can_undo` is true only for the newest of the `applied` and `undone` rows, if it is `applied` and no row is open.
- No error or log line holds text from the row.

### Start prompt
Goal: the database side of system changes, with no file access.

Read scope sections 2.7, 3.5 and 3.6 (the discard and undo rules), and risks 23 and 27.

Key files: `src/miles/db/question.py` and `src/miles/migrations/versions/e21617475b99_question_table.py` (house pattern), `src/miles/db/timer.py` (`uq_work_run_open`, an open-row index), `src/miles/db/models.py`, `src/miles/db/conversation.py`, `docs/conventions/backend.md` ("Open-row rules"), `tests/test_db_question.py`, `tests/test_migrations_layout.py`. The store goes in `miles.ai`.

Constraints:
- Check the current migration head before writing the revision. PRs #342, #406 and #409 may each have added one on `eefb818b2246`, and there must be a single head.
- The migration runs on the owner's real database at the next start. It only adds a table and its indexes.
- Database exceptions carry bound values, so none may be logged or passed on with its text.
- Rows are never deleted by this feature.
- Tests use synthetic text only.

Not in this task: approve, crash recovery and copies (T6), undo (T7), routes (T8).

## T6: System changes: approve a draft with a previous-version copy and crash recovery
- Depends on: T2, T5
- Risk: med
- Issue: #423

### Description
The first code that overwrites a system document. It applies an approved draft to exactly the approved lines, keeps a full copy first, records the change, and settles a row left half-done by a crash. No route or screen reaches it yet and no real draft can exist before T11, but this is the write the owner's documents depend on, so review it with extra care.

Acceptance criteria:
- Follows the approve steps in scope 3.6 in order: hash check, `draft -> applying`, copy, atomic write, `applying -> applied`, activity entry.
- Only the approved line range changes; every other byte is the same.
- If the document changed, vanished or is no longer editable: `document_changed`, nothing written, still `draft`.
- An `OSError` from the copy or the write gives `document_busy` and returns the row to `draft`.
- The copy holds the exact previous bytes, is named as in scope 3.6, sits in `<private_dir>/system-history/`, and never replaces an existing file.
- A row left `applying` becomes `applied`, `draft` or `needs_check` by the file's hash. Running recovery twice is safe, and a recovered `applied` row gets its activity entry.
- Tests stop the sequence after each step and check both the file and the row.

### Start prompt
Goal: `approve(change id, after_text)` and recovery of `applying` rows, in `miles.ai`.

Read scope sections 2.4, 2.7, 3.6 and 4 (safety), and risks 1 to 6, 28, 37 and 38.

Key files: the T1 edit function, the T2 reader, the T5 store, `src/miles/privatefiles.py`, `src/miles/db/upgrade_copy.py` (precedent), `src/miles/activity/recorder.py` and `entries.py`, `src/miles/api/app.py` (start-up sweeps), `tests/test_privatefiles.py`, `tests/test_activity_entries.py` (pins `KINDS`).

Constraints:
- One process-wide lock covers approve and recovery, and will cover undo (T7). Recovery takes it too, so it can't misread a write in progress.
- Run recovery at start-up and before each list, open-draft read and approve. A recovery problem must never stop MILES from starting.
- Add a new-file-only write helper to `miles.privatefiles`, or use PR #410's `create_bytes_atomic` if merged. Call `check_private_dir` before writing the copy.
- Add only the `system_change_applied` kind here, recorded after the commit, item id the row id, no note.
- `after_text` replaces the stored draft text, and `owner_edited` says whether it differs.
- Add the rule for overwriting private documents to `docs/conventions/backend.md`.

Not in this task: undo and `undoing` rows (T7), HTTP errors (T8).

## T7: System changes: undo the newest change
- Depends on: T6
- Risk: med
- Issue: #424

### Description
Reverts the most recent change by putting the file back byte for byte from its copy, and settles a row left `undoing` by a crash. No route reaches it yet.

Acceptance criteria:
- Allowed only for the newest of the `applied` and `undone` rows, and only if it is `applied`; otherwise `not_latest`.
- Refused with `document_changed` if the file isn't exactly as the change left it, and with `copy_missing` if the copy is gone or its hash is wrong. Nothing is written in either case.
- Before writing, the current file is copied under a name ending `-undo.bak`. Afterwards the file equals its bytes from before the change, the row is `undone` with `undone_at`, and `system_change_undone` is recorded.
- An `OSError` gives `document_busy` and returns the row to `applied`.
- A row left `undoing` becomes `undone`, `applied` or `needs_check` by the file's hash, and running recovery twice is safe.
- Undo can't start while another row is open.
- Tests stop the sequence after each step and check both the file and the row.

### Start prompt
Goal: `undo(change id)` and recovery of `undoing` rows, extending the T6 module.

Read scope section 3.6 (undo, crash recovery, copies), assumptions 9, 10 and 15, and risks 3, 4, 36 and 38.

Key files: the T6 writer and its tests, the T5 store (`can_undo`), `src/miles/activity/entries.py`, `tests/test_activity_entries.py`.

Constraints:
- Use T6's lock, copy helper and recovery entry point. Don't build a second write path.
- The write goes through the same checks as approve: the T2 reader for the current file, and `check_private_dir` for the history folder.
- `copy_name` keeps pointing to the copy made at approval, because that is the one undo restores. The undo copy's name can be worked out from its timestamp, id and kind; decide whether a `needs_check` row after a failed undo needs to name it, and record the choice.
- The scope gives no separate code for "another row is open". Use the stale-write error, and note it in the PR.
- There is no redo and no undo of older changes.

Not in this task: routes (T8), the `U` key (T9).

## T8: System changes: API routes and the open draft in chat status
- Depends on: T7
- Risk: low
- Issue: #425

### Description
Exposes the store and the writer over HTTP so the UI can review, approve, discard, list and undo. No route creates a draft: that is `POST /api/chat/messages`, from T11.

Acceptance criteria:
- The five routes in scope 3.7, with their errors: 404 for an unknown id; 409 `stale_write`, `document_changed`, `document_busy`, `not_latest` and `copy_missing`; 422 for a bad body.
- `GET /api/system-changes/open` returns the review data, with `document_changed` worked out on read, or `null`.
- The list is newest first, 50 per page, paged with `before`, and includes each row's before and after text and, for a `needs_check` row, the copy's file name.
- `after_text` is at most 20,000 characters, with no lone surrogate or NUL. It may be empty unless `before_text` is empty too.
- `GET /api/chat/status` and the send and retry responses gain `open_system_change` (an id or `null`).
- No private text reaches a URL, a log or an error body, including when the service raises something unexpected.

### Start prompt
Goal: a thin router over the T5 to T7 operations.

Read scope sections 2.8 (API), 3.7 and 4 (privacy), and risks 23 and 24.

Key files: `src/miles/api/chat.py` (`_answers_failures`, body models, surrogate check, `StatusResponse`, `SendResponse`), `src/miles/api/systems.py` (409 `stale_write`), `src/miles/api/errors.py`, `deps.py`, `router.py`, `tests/test_api_chat.py`, `tests/test_api_imports.py`, `frontend/src/api/chat.ts` (types).

Constraints:
- Routes only validate and map. They are plain `def` and take the engine and settings, never a session.
- Bodies use `extra="forbid"` and `hide_input_in_errors=True`. A POST with nothing to send takes `{}`.
- `_answers_failures` is private to `chat.py` and maps chat errors. Follow the pattern; share code only if it stays simple.
- Line endings in `after_text` are normalised by the edit function, not here.
- Reading chat status must stay cheap: look up the open row without reading any document.
- Update the routes list in `docs/architecture.md`.

Not in this task: any screen (T9, T10, T12) and recognising a request in the chat (T11).

## T9: System changes: recent changes dialog with undo, opened by Alt C
- Depends on: T8
- Risk: low
- Issue: #426

### Description
Adds the "System changes" dialog and its first view: the dated list of approved changes, with undo. `Alt C` opens it from any section. Until T11 merges, the list is empty for the owner and says so in one plain line.

Acceptance criteria:
- `Alt C`, and an action in the command palette, open the dialog from every section. It never opens by itself.
- Rows show date, document, section and request, newest first. `undone` and `needs_check` are shown in words. A `needs_check` row says that MILES couldn't confirm the document's state and names the copy file.
- `Enter` on a row shows its before and after text. Older pages load on reaching the end.
- `U` undoes the newest change when `can_undo` is true, with no confirmation, and the list updates. A held key acts once.
- Each 409 code has plain wording on the dialog's error line.
- Everything works without the mouse and at 800 x 600, with long text scrolling inside the dialog.

### Start prompt
Goal: the dialog shell, the API client and the recent changes list.

Read scope sections 2.8 (frontend), 3.7, 3.8 and 4 (speed, design), and risks 19, 22, 36 and 40. Follow `docs/design.md`.

Key files: `frontend/src/ui/Dialog.tsx`, `useRowGrid.ts`, `useHeldKeyGuard.ts`, `showError.ts`, `dates.ts`; `frontend/src/actions/registry.ts`; `frontend/src/activity/openLapseLog.ts` and `LapseLog.tsx`, with its mount in `frontend/src/shell/Shell.tsx` (a dialog opened by an action); `frontend/src/test-dialogs.ts`.

Constraints:
- Check that `Alt C` is still free in the registry and in open PRs.
- Build the dialog so T10 can show a review instead of the list while a draft is open.
- Build the before and after blocks as one component that T10 reuses: labelled "Before" and "After", plain monospace text, no added colours, never rendered as HTML or Markdown.
- Show the document key as well when two listed documents share a title.
- The look is new, so put screenshots made with synthetic data in the PR for the owner.
- No accessibility work (hard rule 10).

Not in this task: the review, approve and discard (T10), and anything in the Chat section (T12).

## T10: System changes: review, edit, approve and discard a draft
- Depends on: T9
- Risk: low
- Issue: #427

### Description
While a draft is open, the "System changes" dialog shows the review instead of the list. The owner sees only the affected lines and any conflicts, can edit the new lines, and approves or discards with one key.

Acceptance criteria:
- Shows the request, document title (and key if the title is shared), heading path, Before and After, conflicts with their section and line, and the sections checked. A conflict whose wording wasn't found is marked so.
- Notes say when the cheaper model drafted it and when the document changed since drafting. If it changed, only discard is offered.
- Focus starts on the approve button. `A` approves, `D` discards, `E` moves to the After text area, `Esc` closes and leaves the draft waiting.
- In the text area, letters are text, `Esc` returns to the buttons and keeps the edit, and `Ctrl+Enter` approves.
- A key held from the chat can't approve or discard.
- After approve or discard the dialog shows the list. A 409 keeps the review open with plain wording and keeps the owner's edit.
- Works without the mouse and at 800 x 600, with long parts scrolling inside the dialog.

### Start prompt
Goal: the review view inside the T9 dialog.

Read scope sections 3.7, 3.8 and 4 (speed, design), assumptions 17 to 20 and 23, and risks 12, 18, 19, 21 and 40. Follow `docs/design.md`.

Key files: the T9 dialog, API client and before/after component; `frontend/src/ui/useHeldKeyGuard.ts`, `Dialog.tsx`, `showError.ts`; `frontend/src/forms/` (text area, `Button`); `frontend/src/test-dialogs.ts`.

Constraints:
- `Dialog.tsx` closes on `Esc`. In the text area `Esc` must only leave the field.
- The dialog's own keys aren't registry actions, because the registry is off while a modal is open. Show each key beside its button.
- Always show the "sections checked" list, so a clean result isn't read as "no conflict anywhere". A conflict never blocks approval.
- Don't use the attention colour, red or green for the blocks.
- Real drafts don't exist until T11, so test with stubbed responses and make the screenshots from synthetic data. The look is new: put them in the PR for the owner.
- Add the review and the list to `docs/design.md` once the owner has seen them.
- No accessibility work (hard rule 10).

Not in this task: starting a request or anything in the Chat section (T11, T12).

## T11: System changes: start a change from the chat
- Depends on: T4, T10
- Risk: high
- Issue: #428

### Description
Switches the feature on. A chat message that starts with "System change" now makes a paid drafting call and stores a draft, which the owner can approve into their real documents. This is the first point where the whole flow works, so it is kept small.

Acceptance criteria:
- The prefix rule in scope 3.2 is a pure function used by both send and retry. Any other message behaves exactly as before and never makes the drafting call.
- A change request makes at most one Claude call and gets the fixed reply naming the section and `Alt C`, not a chat answer.
- `change_empty` and `change_draft_open` are decided before any call. All five codes in scope 3.4 are stored on the message, have UI wording, and can be retried.
- The draft, the reply and the answered status are committed together.
- The chat prompt tells Claude how the owner starts a system change.
- An end-to-end test with synthetic documents requests, approves and undoes a change, and compares the file's bytes at each step.
- `npm run fake-claude` answers a change request with a usable edit of its own document.

### Start prompt
Goal: connect the chat's shared answering path to the T4 drafting function and the T5 store.

Read scope sections 2.6, 3.2, 3.4 (result, failure codes) and 3.9, and risks 14, 16, 17, 30, 35, 39 and 41.

Key files: `src/miles/ai/conversation.py` (`_call_and_store`, `_store_reply`, `FAILURE_CODES`), `src/miles/ai/context.py` (`_SYSTEM_PROMPT`), `src/miles/api/chat.py` (`FailureCode`), `frontend/src/api/chat.ts`, `frontend/src/chat/failures.ts`, `tests/test_ai_conversation.py`, `tests/test_ai_context.py`, `tests/fake_claude_server.py`.

Constraints:
- Branch inside the path that send and retry share, so voice (#73) needs nothing extra. Nothing in the frontend decides.
- Reuse the existing handling of a missing key, budget stop and unavailable service. Don't send `extra_sections` with a change request.
- If another row opens during the call, the message fails with `change_draft_open`.
- Never log the request, the draft or a database error's text.
- PRs #406, #409 and #410 touch the same files. Check what has merged.
- Update `docs/architecture.md` ("Why chat is built this way"), `docs/TESTING_AND_EVALUATION.md` and `docs/TODO.md`, and add the by-hand test file in `docs/manual-tests/`.

Not in this task: the waiting-draft line and the palette action (T12).

## T12: System changes: waiting-draft line and start action in Chat
- Depends on: T11
- Risk: low
- Issue: #429

### Description
Two small helps in the Chat section. A status line reminds the owner that a draft is waiting, because an open draft blocks every further request. A command palette action starts a request, so the phrase doesn't have to be remembered.

Acceptance criteria:
- While a draft is open, a line above the text box says a system change is waiting and names `Alt C`. It shows after a request, on opening Chat and after a restart.
- It goes away once the draft is approved or discarded in the dialog, without leaving Chat.
- The palette action "Start a system change" exists only in Chat and has no shortcut. It puts `System change: ` in the text box with the cursor at the end.
- The action never throws away text the owner has already typed, and never puts the prefix into an answer to one of MILES's questions.
- Sending, question answers, stray-Enter handling and focus work as before, and the existing Chat tests pass unchanged.

### Start prompt
Goal: show `open_system_change` in Chat and add the start action.

Read scope sections 2.8 (Chat screen, actions), 3.7 (last bullets) and 3.8 ("In the chat"), assumption 22, and risks 20, 21, 35 and 40.

Key files: `frontend/src/sections/Chat.tsx`, `frontend/src/sections/questionSet.ts` (`viewOf`) and `useQuestionBox.ts` (or wherever they now live), `frontend/src/api/chat.ts`, `frontend/src/actions/registry.ts`, `frontend/src/ui/StatusMessage.tsx`, the T9 dialog, and `docs/architecture.md` ("The Chat section").

Constraints:
- Don't change `viewOf` or the question logic. The text box code is fragile: a wrong change can send an answer to the wrong place.
- Use the value already in the chat status and send responses. The dialog must tell Chat when the draft is decided, for example with a window event as the other actions do.
- Decide what the action does when the box holds text or a question is showing. The scope doesn't say; keep the owner's text and record the choice.
- The line isn't a warning, so it doesn't use the attention colour. Follow `docs/design.md`, and put a screenshot in the PR.
- PRs #406, #409, #410 and #417 also edit `Chat.tsx`. Check what has merged.
- No accessibility work (hard rule 10).

Not in this task: the dialog's own views (T9, T10) and how a request is recognised (T11).
