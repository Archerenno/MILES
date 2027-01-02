# Chat reads the parking journal, and /park writes to it

## Source

Issue #512 (no epic). Builds on "Other files" and the "Conversation service" in
[`docs/architecture.md`](../docs/architecture.md#other-files).

## Acceptance criteria

From "Done when":

1. With a synthetic journal, asking "what are my parked tasks?" sends Claude the whole "Currently parked" section, and MILES names each task and the date it comes back.
2. `/park ABC-123 tiring` adds exactly that entry, with no Claude call, and the next question about parked tasks includes it.
3. Tests show that the rest of the file is byte for byte the same after a park, for both kinds of line ending, and that a change made during the write isn't lost.
4. A missing file, a missing heading, a repeated task, a missing reason and an unreadable file each do what is described above.
5. It works by keyboard alone and follows `docs/design.md`. `docs/manual-tests/` and `docs/architecture.md` are updated.

The behaviour "described above" is the "In scope" list of the issue. Also from the
issue: note in `docs/TODO.md` that a park made here and one made by #436's dialog
don't know of each other, and `npm run check` passes.

## Approach

- `miles/ai/journal.py` (new): finds the "Currently parked" section (with `find_sections`, so fences are ignored), parses the command and writes the entry. It works on bytes, so nothing else in the file changes. It is in `miles.ai` because Chat is its only caller and a new service package isn't needed.
- `miles/privatefiles.py`: `write_bytes_atomic` takes an optional check run just before the replace, so a change made during the write is seen and the write is done again.
- `miles/ai/files.py`, `search.py`, `context.py`: `journal.md` is a new source and section kind. A message with a "park" word gets the section first, before other files, the rest of the journal among them, share the room. The prompt says what the journal is.
- `miles/api/chat.py`: `POST /api/chat/park`, apart from the message routes, so the command is never stored as a message or sent to Claude, and needs no key or budget.
- `frontend`: Chat sends a message that starts with `/park` to that route, as it handles `/clear`.

## Assumptions

The two in the issue (task and reason on one line with a one-word reason; the
return date is the next calendar day), and:

- ASSUMED: any message whose first word is `/park` is the command, so a wrong one shows how to type it and is never sent to Claude (because the command must never be sent).
- ASSUMED: the saved line is shown in Chat's status area and isn't stored in the conversation (because a stored message would be sent to Claude as history).
- ASSUMED: "a question about parked tasks" is one holding park, parks, parked or parking (because rules are deterministic, and a wrong match only adds the section: the rest of the journal is still searched).
- ASSUMED: a section too long for the limit is cut at the end, keeping the oldest entries (because they come back first).
- ASSUMED: a journal that isn't valid UTF-8 counts as damaged for writing (because that is the safest reading).
- ASSUMED: no command-palette action or shortcut for parking (because the typed command is the keyboard path, as `/clear` is).
