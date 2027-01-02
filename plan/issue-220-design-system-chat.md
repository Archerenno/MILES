# ML-42: Design a system in chat

## Source

Issue #220 (body and both pre-launch notes). Builds on #17 (chat) and #326 (`miles.ai.files`). `CLAUDE.md`, `docs/architecture.md`, `docs/design.md`.

## Acceptance criteria

- With synthetic documents, a typed goal leads to questions, then a draft that names its rule shapes, its fit with existing systems and its weekly time.
- Skipping the questions still gives a draft.
- A requested change gives a revised draft.
- Approving writes exactly the approved text to one new file. Discarding writes nothing. A name clash never overwrites a file.
- A goal that contradicts a synthetic existing rule is flagged in the draft.
- After approval, a chat question about the new system is answered from its file.
- The whole flow works with the keyboard alone.

Added from "In scope" and "Safety and privacy":

- A reply that was cut off or refused is never shown or saved.
- A draft made by Haiku because the budget is past the cap says so.
- The ARRO work document is not sent to a design. No file path is sent.
- An ordinary chat message never starts a design.

## Approach

- `miles.ai.design`: questions, drafting and saving. Stateless: the client holds the goal, answers and draft, so no table or migration.
- Context: the active system document (as chat selects it), plus the parts of the other system documents (from `load_owner_files`, so the same folder and link checks) that share words with the goal, plus their headings. The design prompts live in `miles.ai.context` beside the chat prompt.
- `load_owner_files` also reads `systems/designed/`, so chat's search finds designed systems with no other change.
- Output: design drafts get their own token limit per budget state, and a request with a long limit gets a longer timeout, because 60 seconds is too short for a full draft.
- Saving: `miles.privatefiles.create_bytes_atomic` writes a temporary file and links it into place, which fails if the name is taken. `write_bytes_atomic` replaces files, so it can't be used.
- `miles.api.design`: `POST /api/design/questions`, `/draft` and `/save`.
- UI (changed by the owner on 2026-12-31, from a separate screen opened by a button or `Alt D`): the chat command `/design <goal>` starts a design, shown as an entry in the conversation. Any text that isn't the command is an ordinary message. The design lives in a module store, so it survives switching sections while a draft is being written. Keys: `Ctrl+Enter` moves on, `A` approves, `D` discards, `Esc` goes to the chat box, and `/design` alone goes back to the design.

## Assumptions

- ASSUMED: questions use Haiku and drafts use Sonnet (because the issue asks for Sonnet for drafts only, and CLAUDE.md puts cheap calls on Haiku).
- ASSUMED: a design is one entry in Chat and its goal, questions and drafts are not stored as chat messages (because nothing asks for a history of them, and they are personal data).
- ASSUMED: an unfinished design is kept only while MILES is open (because nothing asks for saved drafts).
- ASSUMED: the ARRO work document is any file in `systems/` with `arro` as a word of its name (because `plan/MASTER_PLAN.md` names it `arro-work-system.md`).
- ASSUMED: conflicts are checked against what is sent: the active document as chat selects it and the other documents' parts that match the goal. The draft is told to say when that may be incomplete (because the issue says to send only what the goal needs).
- ASSUMED: at most 4 questions.
- ASSUMED: saving the same text again under the same name writes no second file (because a retried approve must not duplicate a system).
- ASSUMED: a design reply may be 8,000 output tokens (6,000 past the cap), with a 4 minute timeout.
