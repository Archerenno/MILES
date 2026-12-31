# PR #409: Chat says which files it left out

Issue #377. Plan: `plan/issue-377-skipped-files-note.md`. Approved in review, then again after `main` was merged in at the owner's request to clear the conflicts.

## 1. Criticality
Criticality: med
Rated: afe4aa932bb299e5e0f9b872a69efe14c7fb6f12

- Technical risk: med. The change spans file reading, stored chat messages, the chat API and the Chat screen, and adds one column to the real message table when MILES next starts (§4.1). The column is additive: no existing message is changed, and MILES copies the database first. If the code is wrong, the owner sees a wrong or missing note, or a good file is no longer used in answers. Reverting the PR puts that right and loses no message. The older code won't start on the upgraded database until it is stepped back, though (§4.2). No new data goes to Claude, the log or any service.
- Design decisions: med. Chat is a core part and the owner will notice the new line under replies (§3.1), but how answers are made stays the same.
- Considered higher: high on the technical axis, because the change alters a table that holds real messages. It doesn't apply: the column only adds to the table, nothing is rewritten, and no damage would remain after a revert.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Saying why an answer may be missing something
When Chat answers, it searches the owner's notes, lists, reminders, goals, tickets and other system documents. A file it couldn't use was dropped in silence, so a missing answer looked as if the owner had never written it down. Each reply now ends with a line such as `2 files left out: broken.txt, huge.txt`, in the same muted style as the `from:` line and directly below it. A long `from:` line now opens and closes with `more` and `less` (PR #401, already in `main`). The note sits outside that, so it shows in full whether the list is closed or open, and also on a reply with no sources. It gives file names only, with no folder and no contents. With nothing left out, there is no line (`frontend/src/sections/Chat.tsx`).

### 2.2 Which files are named
A file is named when it is over 1 MiB, is damaged, or exists but can't be opened. The other files are still used for the answer. A file that doesn't exist is normal and isn't mentioned. The names are collected while the files are read (`src/miles/ai/files.py`).

### 2.3 Keeping the note with its reply
The names are saved with the reply, as the titles are, so an old reply still explains itself after a reload, even once the files are repaired. Replies saved before this change show no note, because nobody recorded what they left out.

### 2.4 Compared with the plan
Built as planned, with no divergence. Merging `main` changed only how the note fits with PR #401's shorter `from:` line (§2.1).

## 3. Design decisions

### 3.1 Chat admits what it couldn't read
Component: the Chat reply, one of the most used parts. Before, a skipped file was invisible. Now the owner sees its name under the reply and can fix it. The issue chose the wording and the place.

Every reply checks every file, whatever the question. So one broken file is named under **every** reply until it is fixed, and all names are listed with no limit. This follows from the issue's wording and is in `docs/TODO.md` for the owner to confirm.

### 3.2 What counts as damaged
Before, a damaged file was searched as if it were text, and nothing was skipped for being damaged. Now a file that holds a NUL byte (a zero character that ordinary text never has) counts as damaged and is no longer searched. That covers files filled with zeros after a crash, and also text saved as UTF-16, which must be saved again as UTF-8 to be used. Files with only a few broken characters are still repaired and used. The planner chose this (`ASSUMED:`), because the issue doesn't define "damaged".

### 3.3 What is not named
All chosen by the planner (`ASSUMED:`):
- Blank files, links, folders and pipes, because the issue lists only damaged, too large and unreadable files.
- Files in a folder that can't be listed, because their names are unknown. A whole folder could therefore still be missing without a note.
- The active system document, because Chat already has its own notice for it.

### 3.4 The names are stored
The planner chose to store the names with the reply (`ASSUMED:`) instead of showing them only once, because a note that vanished on reload couldn't explain an earlier answer. Deleting a conversation deletes them too.

## 4. Technical notes

1. **One database change.** Revision `688671996607` adds the nullable column `message.skipped_files`. SQLite adds it in place, so the table isn't rebuilt and message ids are still never reused. A test steps the change back and forward and checks that the messages stay.
2. **Going back needs one more step than reverting.** Older code refuses to start on a database whose revision it doesn't know, as with every migration here. Before reverting, run `npm run alembic -- downgrade eefb818b2246`, which removes only the stored names. Restoring the copy made before the upgrade also works, but loses anything saved since ("Going back to a copy" in `docs/architecture.md`).
3. **Another migration may merge first.** The open PRs #406 and #342 each add one that follows the same revision as this one, `eefb818b2246`, which is still the newest on `main`. If either merges first, `main` would have two newest revisions after this PR and MILES wouldn't start. The `down_revision` here must first be pointed at the other one, and the step-down command in §4.2 must then name that revision instead.
4. **The conflicts with `main` are fixed.** PR #401 had changed the line next to this one in `Chat.tsx`. Both are kept, and a new test checks that the note stays outside the closed list.
5. **Privacy.** File names can be personal. They stay in the local database and on the screen. A test checks that they reach neither the request to Claude nor the log.
6. **Odd names are cleaned.** Characters that aren't valid text become `?`, because such a name could not be saved and the reply would fail.
7. **The database doesn't check that only MILES's messages have names.** Only the reply code writes them, so this matters only to future code.

## 5. Check before deciding to merge

1. **Verify hasn't run.** The rows in §7 run on the laptop from `/autoship-land`. Nobody has looked at the new line in a browser yet. The API was tried here with invented files and gave the expected names for a damaged and an oversized file.
2. **The migration order** (§4.3), at merge time: has #406 or #342 merged first?
3. **Two backend tests fail in the cloud container:** `test_without_the_stand_in_the_suite_guard_stops_the_real_client` and `test_configured_icloud_is_pulled_by_the_real_provider`. This is put down to the container's proxy, a problem already listed in `docs/TODO.md`. CI is green on `afe4aa93`.
4. **Is a note under every reply right** while a file stays broken (§3.1)? It can be changed after merging.
5. **Is any file in use saved as UTF-16?** It will now be named and not searched (§3.2).

## 6. Docs updated

- `docs/architecture.md`: damaged files are skipped, and where the names go (reviewer's wording).
- `docs/conventions/backend.md`: the new column (reviewer's wording).
- `docs/design.md`: the second muted line, and that it shows with the list closed, open or absent.
- `docs/manual-tests/chat-other-files.md`: rows 21 to 27, the same as §7. Rows 21, 22, 23 and 25 now open the sources with `more`.
- `docs/TESTING_AND_EVALUATION.md` and `docs/manual-tests/focus-timer-tables.md`: the newest revision's id in existing rows. Section 37 also moves its "one before" revision, and one step-down row now names its target.
- `docs/TODO.md`: the choices in §3 for the owner to confirm.

## 7. Manual testing for this branch

Run in Git Bash from the worktree root, after `npm run setup`. The numbers are those in `docs/manual-tests/chat-other-files.md`. Run rows 21 to 25 in order, in one go. Send with Ctrl+Enter. In a command, `\|` stands for a plain `|`. When finished, stop the script and run `rm -rf "$TEMP/miles-issue326"`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 21 | A reply names no file when none was left out | In one window run `npm run fake-claude -- --port 8775 --folder "$TEMP/miles-issue326/left"` (the folder must not exist yet) and start the UI dev server. In another: `N="$TEMP/miles-issue326/left/private/notes"; mkdir -p "$N"; printf '# Good list\n\n- Copper walrus\n' > "$N/good.txt"`. Open `/chat` and send `copper walrus` | The reply's `from:` line is cut and ends in `more`. Opened, it ends with `Good list`. The words `left out` appear nowhere | browser | ✅ auto: `from:` cut with `more`, opened ends `Good list`, no `left out`; 0 console errors, gif 409-row21-no-note.gif |
| 22 | One damaged file is named, without a restart | After row 21, in the same second window: `printf 'copper walrus\0' > "$N/damaged.txt"`. Send `copper walrus` again | Directly under the new reply's `from:` line, in the same small muted text: `1 file left out: damaged.txt`. The `from:` line, opened with `more`, still ends with `Good list`. No folder shows. The first reply still has no such line | browser | ✅ auto: `1 file left out: damaged.txt` under `from:`, list ends `Good list`, first reply has none; 0 console errors, gif 409-row22-damaged.gif |
| 23 | A file over 1 MiB is named too, and the good file is still used | After row 22: `head -c 1100000 /dev/zero \| tr '\0' 'a' > "$N/huge.txt"`. Send `copper walrus` again | Under the new reply: `2 files left out: damaged.txt, huge.txt`. Its `from:` line, opened with `more`, still ends with `Good list` | browser | ✅ auto: `2 files left out: damaged.txt, huge.txt`, list ends `Good list`; 0 console errors, gif 409-row23-oversize.gif |
| 24 | The note stays with the reply it belongs to, and stops once the files are gone | After row 23: `rm "$N/damaged.txt" "$N/huge.txt"`. Send `copper walrus` again, then reload the page | The newest reply has no `left out` line. After the reload the second reply still says `1 file left out: damaged.txt`, the third `2 files left out: damaged.txt, huge.txt`, and the first and fourth nothing | browser | ✅ auto: newest reply has no note; after reload replies 2 and 3 keep theirs, 1 and 4 none; 0 console errors, gif 409-row24-persists.gif |
| 25 | A file Windows refuses to open is named (Windows only) | After row 24: `printf 'copper walrus' > "$N/locked.txt"; MSYS_NO_PATHCONV=1 icacls "$(cygpath -w "$N/locked.txt")" /deny "*S-1-1-0:(RD)"`. Send `copper walrus`. Then undo it: `MSYS_NO_PATHCONV=1 icacls "$(cygpath -w "$N/locked.txt")" /remove:d "*S-1-1-0"` | Under the new reply: `1 file left out: locked.txt`, and its `from:` line, opened with `more`, still ends with `Good list` | browser | ✅ auto: `1 file left out: locked.txt`, list ends `Good list`; deny rule removed after; 0 console errors, gif 409-row25-locked.gif |
| 26 | Damaged, over the limit and unreadable files are named in every place that is searched; blank ones and folders aren't; names reach neither Claude nor the log | `uv run --frozen pytest -q tests/test_ai_files.py -k "left_out or leaves_out or broken_is_not_named"; echo "exit $?"` | `3 passed` and `exit 0` | cli | ✅ auto: `3 passed`, `exit 0` |
| 27 | A reply stored before the update has no note, and the update keeps every message | `uv run --frozen pytest -q tests/test_db_conversation.py -k skipped_files; echo "exit $?"` | `1 passed` and `exit 0` | cli | ✅ auto: `1 passed`, `exit 0` |

### Verification run
- Commit: 08b9dac · Date: 2026-12-31 · Result: PASS
- ✅ 7 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

Yes, once Verify passes on the laptop and the migration order is checked (§4.3). No further changes are suggested. If the note turns out to be tiresome under every reply, showing it only when the list of names changes would be a small follow-up.

## Cloud handoff
Issue: #377
PR: #409
Branch: feat/issue-377-skipped-files-note
Base: main
Plan: plan/issue-377-skipped-files-note.md
Reviewed: 3af5bde68c25c61f71715c5fcd218a4a09d99efd
Needs Verify: none
