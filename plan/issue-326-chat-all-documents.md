# Chat: answer from all of the owner's systems, lists and notes

## Source

GitHub issue #326 (depends on #324, merged). Related: #260 (live Orbit tickets, not
built). No epic scope document.

## Acceptance criteria

From the issue, word for word:

- With synthetic files, a question about the item after a named one in a long bullet list, in an exported note, sends that part of the list in order.
- The same works for a synthetic system document, reminder and OneNote list.
- The text sent stays within the limit however many files there are, and the search stays quick with 1,000 files.
- When an export and a system document disagree, both are labelled so that the system document wins.
- A file outside the listed places is never opened. The checks of `check_private_dir` apply to every resolved path, and an unreadable file is skipped without failing the message.
- No file text, name or path reaches a log or an error.
- `docs/architecture.md` and the README's description of what the chat reads match.
- `npm run check` passes.

From the issue's "Change" list, also tested:

- Differences in spelling, capitals and punctuation in a title don't hide a match.
- The smaller limit applies past the monthly cap; nothing matching sends nothing.
- A tickets copy more than a day old is labelled with its age.
- The sources under a reply name titles, never a path.
- Notes, reminders and OneNote lists carry no export or file date, and the prompt
  doesn't call them out of date (owner's change, 2026-12-27).

## Approach

- `miles/ai/files.py` (new): reads the listed places fresh on every message and
  turns them into documents (kind, title, lines, and the tickets' copy date). It can't import
  `miles.extract` (import guard), so it has its own small note and reminder
  header parsing.
- Reminders of one Apple list become one document, in export order, because each
  reminder is its own file and "what comes after X?" needs the list together.
- `miles/ai/search.py` (new): pure and deterministic matching and excerpting.
  Words are normalised as in `selection.py`, without accents; long words also
  match one edit apart, and titles and items also match with punctuation and
  spaces removed. A file that fits its share is sent whole; otherwise the lines
  around the best matching lines, in file order, with `[...]` for gaps.
- Besides the best scores, a file holding most of what was asked is kept, and
  room is held for one other system document: a title match must not crowd out
  a system document that disagrees with an export.
- `budget.Limits.file_chars`: 12,000, or 3,000 past the cap. It counts labels,
  text and a per-section overhead.
- `context.py`: new section kinds and a fixed prompt paragraph (precedence, imported
  lists are current, ticket age, "couldn't find it"). The sentence saying MILES
  can't see tasks is reworded, or Claude would deny having reminders and tickets.
- `conversation.py`: matches go after the document parts; their titles are added
  to `context_headings`, which the UI already shows as "from: ...".

## Non-functional requirements

No new manual step and no UI change, so keyboard use is unchanged. No new
dependency, no extra Claude call. Nothing is logged.

## Assumptions

- ASSUMED: "every document in `systems/`" means the `.md` and `.txt` files directly in it, not subfolders (because `systems/exports/` holds machine definition files, not documents).
- ASSUMED: `notes/` and `reminders/` mean the `.txt` files directly in them (because that is what the exports make and the importers read).
- ASSUMED: any symlink or junction inside the private folder is skipped, even one leading to another listed file (because a link could make MILES open a file outside the listed places). A private folder that is itself a link still works.
- ASSUMED: a file over 1 MiB is skipped (because the system document has the same limit).
- ASSUMED: the search uses the current message only, so a follow-up that names nothing sends no matches (because the issue asks for the same result for the same question and files, and older messages are #219).
- ASSUMED: notes, reminders and OneNote lists are sent as kind `owner_list`, not `export` (because the kind is on the tag Claude reads, and `export` would suggest an old copy).
- ASSUMED: `goals.txt` isn't one of the imported lists or a system document, so it keeps its own kind, `owner_file`.
- ASSUMED: the copy date of `orbit/tickets.md` is the first `YYYY-MM-DD` (optionally with a time) or `D Month YYYY` in its first 10 lines, preferring a line that says "copied"; a date with no time counts from the start of that day (because the file's format isn't recorded, and this errs towards saying its age). With no date found it is labelled as unknown.
- ASSUMED: the limits are 12,000 characters and 3,000 past the cap, with at most 5 matches (starting values).
- ASSUMED: when the title or a heading identifies a list, its start (the top of the file, or the matched heading) is sent even if the message also names an item, and other matching lines share the room with it. In the OneNote lists, a heading that matches more than the file's title does replaces the top (because a shared word can't reliably tell a named item from an ordinary one, and `onenote/lists.md` holds many lists).
- ASSUMED: with "next" in the message, the start of the tickets' Next part is always sent, preferring a heading, then a "Next" label, then a line starting with the word. Other lines share the room when the message has a ticket number, a whole line, two words of one line, a word on no more than 3 lines, or one word of a line along with "after", "before" or "following".
