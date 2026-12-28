# Plan: say which files a chat reply left out (#377)

## Source

Issue #377. It follows #326 (PR #353). The files read are described under
"Other files" in [`docs/architecture.md`](../docs/architecture.md#other-files).

## Acceptance criteria

1. After a reply, show a short note when files were skipped, for example
   "2 files left out: <file names>". Show names only, never contents.
2. Show nothing when no file was skipped.
3. The note is in the same place as the existing list of titles under a reply.
4. Tests use invented files: one damaged, one over the limit, one unreadable.
   Each must appear in the note, and the good files must still be used.

## Approach

- `miles.ai.files`: `load_owner_files` can collect the names of the files it
  skips, in reading order. The bare file name only, no folder or path.
- A damaged file is one holding a NUL byte. Today such a file is searched as if
  it were text, so it is now skipped as well as named. Other broken characters
  are still repaired, as before.
- The names are stored with the reply in a new nullable column,
  `message.skipped_files`, so the note survives a reload, as the titles do. The
  revision only adds a column, so no table is rebuilt.
- The names are never sent to Claude and never logged.
- `Chat.tsx`: one more `message-note` line under the titles.

## Assumptions

- ASSUMED: a damaged file is one that holds a NUL byte, and it is no longer
  searched (because nothing skipped damaged files before: bad UTF-8 is repaired
  and used, and a text file never holds a NUL; a zero-filled or UTF-16 file does).
- ASSUMED: blank files, links, folders and pipes are not named (because the issue
  lists damaged, over 1 MiB and unreadable only, and a missing file is normal).
- ASSUMED: a folder that can't be listed is not named (because the files in it
  are unknown).
- ASSUMED: the active system document is not named in this note (because Chat
  already shows its own notice for it).
- ASSUMED: the names are stored in the database with the reply (because a note
  that vanished on reload couldn't explain an earlier answer). Older replies
  show no note.
