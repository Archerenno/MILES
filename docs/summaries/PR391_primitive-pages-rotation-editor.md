# PR #391: Primitive pages, the editor framework and the rotation editor (#118)

Links: [issue #118](https://github.com/Archerenno/MILES/issues/118), [PR #391](https://github.com/Archerenno/MILES/pull/391), `plan/issue-118-primitive-pages-rotation-editor.md`. Reviewed in two rounds and approved at `0319705`.

## 1. Criticality

Criticality: med

- Technical risk: med. The change spans the API client, the Systems pages and a new framework every later editor will build on, and it took two review rounds. If it is wrong, the owner could lose unsaved typing (§4.1), store a duplicate (§4.2) or replace a newer edit. Reverting the PR would put the app right: there is no change to the backend, the database or the stored format, and anything saved stays readable.
- Design decisions: med. Primitives, the building blocks of a system, can be made and edited on screen for the first time (§3.1). That is a contained step in a core component, and unsaved work now behaves differently there (§3.2).
- Considered higher: high on design, because a core part gets its first screens. It doesn't apply: a rotation can be written down here but not yet used, and the task where it first works end to end is T11 (#119), which adds "next item", advance and skip. High on technical risk was considered because the owner's real definitions can now be stored from the screen. The format and the tables were already set by #113, and this PR changes neither.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 A system's page shows what the system is made of

Until now a system was only a name and a description on screen, although the backend could already hold its primitives. Each system's page now has a "Primitives" part listing every one with its kind and a line such as "2 items, 1 unavailable" (`PrimitiveList.tsx`). Under it the owner chooses a kind, today only rotation, and presses "add primitive". A "Show archived primitives" box brings back the hidden ones.

### 2.2 A page for each primitive

A rotation is a list of things that take turns, such as chores. Its page holds a name, notes and the ordered items, each with a label and an "Available" box (`PrimitivePage.tsx`, `editors/rotation.tsx`). It works by keyboard alone: Enter saves, and Alt+Up and Alt+Down move an item with the cursor following. New and existing primitives share the page, and archiving asks once in place, as for systems.

When the server refuses a value, its message appears beside the field it is about and the cursor goes to the first one. The message is tied to the item, not its position, so it stays with the right row if the rows are then reordered (`errorPlaces.ts`).

### 2.3 A frame the other ten kinds plug into

Ten more kinds of primitive are planned. Saving, errors, unsaved work, conflicts and archiving are all handled once, by the shared page. A later kind supplies only what differs: its label, an empty starting definition, its one-line summary and its form. That is one file and one registry entry, plus its type in the API client.

### 2.4 Compared with the plan

Built as planned, with no material divergence. Round 1 of the review was declined for three things, all fixed in `0319705`: the editor lookup wouldn't have compiled once a second kind existed, "Saved." came back after a reload or Back, and manual row 21 was out of date.

## 3. Design decisions

### 3.1 Primitives can be made and edited on screen

- **Component:** the Systems section, core: later features read these definitions.
- **Before:** a primitive could only be made through the API. **After:** the owner adds, edits, reorders and archives a rotation in the app. Nothing acts on it yet.
- **Chosen by:** the issue. The word "primitives" in the UI is the planner's `ASSUMED:`, because the issue uses it.

### 3.2 Unsaved work on a primitive survives leaving the page

- **Component:** the primitive pages only. A system's own name and description are still dropped when its page is left, so the two pages next to each other behave differently.
- **Before:** no such page. **After:** half-finished edits come back when the owner returns, "unsaved changes" shows, and reloading or closing asks first. They live in memory only and are gone after a reload, because definitions are private and mustn't sit in browser storage.
- **Chosen by:** the issue. Archiving keeps unsaved edits, shown read-only, by the planner's `ASSUMED:`, because it loses nothing.

### 3.3 When the primitive changed elsewhere, the owner decides

- **Component:** saving a primitive.
- **After:** a save based on an old version stores nothing. The page keeps the edits and offers "save again", which replaces the newer version, or "load latest", which drops the edits. Pressing Enter can't replace the newer version by accident. The two versions aren't shown side by side.
- **Chosen by:** the issue.

### 3.4 Smaller assumptions by the planner

- "Show archived primitives" was added, because without it an archived primitive couldn't be reached to unarchive it.
- Editing a primitive has no shortcut in the action registry, because it is occasional and Enter already saves. Advance and skip, the frequent actions, come with T11.
- The API client has the five definition calls only. Advance and skip come with their controls in T11.
- The question before closing is the browser's own, with no change to the desktop window (§4.1).

## 4. Technical notes

### 4.1 Closing the desktop window may lose unsaved edits

The question before closing relies on the browser's `beforeunload`. It was seen on reload in Chromium. The native window (`src/miles/desktop.py`) does nothing on closing, so it may shut without asking, and the owner would lose what they hadn't saved. It hasn't been tried, because it needs Windows (row 39).

### 4.2 A lost answer can lead to a duplicate

If a new primitive is stored but the answer never arrives, the page keeps the text and says the change "may not have been saved". Saving again makes a second one. The extra can be archived, not deleted.

### 4.3 One unreadable primitive still blocks its system's page

If one stored primitive can't be read, the system's page shows only an error, as do its sub-systems' and primitives' pages. `docs/TODO.md` asked for a decision in this task. The behaviour was kept without one, and the entry stays open.

### 4.4 No way to discard edits in one step

Unless the primitive changed elsewhere, unsaved edits go only by undoing them, saving, or reloading, which drops all of them. The system page doesn't mark which primitives have them.

### 4.5 Some error wording is technical

An empty item label shows "String should have at least 1 character", which is the validation library's text. The server checks the name after the definition, so a bad label and an empty name are reported one save apart.

### 4.6 Conventions

- The server is the only validator; the page adds no checks of its own.
- Drafts sit in a module-level store, so a save still on its way is also tracked after its page is left. Only one write per primitive is sent at a time.
- Item ids are generated in the browser and never shown.
- No new dependency.

## 5. Anything the human should check

1. **Closing the desktop window on Windows with unsaved edits** (§4.1, row 39): does it ask?
2. **Whether one unreadable primitive may block its whole system page** (§4.3): still undecided.
3. **The look and wording** (row 38), including the word "primitives". The form styles are still a first draft the owner hasn't approved.
4. **Whether a "discard" button is wanted** (§4.4).
5. **The duplicate after a lost answer** (§4.2) and **the technical wording for an empty label** (§4.5): accept for now or send back.
6. **Rows 21 to 37 haven't been run row by row.** A scripted run against a real backend covered create, reorder, a refused value, a stale save with "save again", archive, unarchive and the reload question. Verify runs later, on the laptop.
7. **The PR description says 893 frontend tests; it is now 894.**

## 6. Docs updated

- `docs/systems-framework.md`: the primitive pages, the four corrections from the review, and a new part on primitive editors with how to add a kind.
- `docs/TESTING_AND_EVALUATION.md`, section 64: rows 25, 26 and 28 made exact, and rows 32 to 39 added.
- `docs/TODO.md`: the open decision in §4.3 updated, entries added for §4.1, §4.2, §4.4 and §4.5, the look review extended to these pages, and two form hazards passed on to the first editor they affect.
- `docs/design.md`: how primitives, "unsaved changes" and the stale notice look.

## 7. Manual testing for this branch

These are the changed and new rows of section 64 in `docs/TESTING_AND_EVALUATION.md`, with the same numbers. Start the real backend and the UI dev server as in "Local verification setup" there, with a database path that doesn't exist yet, and open `http://localhost:5173/`. Paths are relative to that address. Button names are written as they look, in lower case.

**Row 21 breaks its database on purpose, so run it last or with its own database.** It needs a system `Sample household` (the first one made, id 1) with a sub-system `Sample shed`. Rows 22 to 39 run in order on a database with two systems, `Sample household` (made first) and `Sample garden`. The browser's question before a reload is a native dialog: in Playwright, answer it with a `dialog` handler.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 21 | A building block that can't be read stops its system's page, not the list | With the backend running, in Git Bash from the worktree root: `curl -s -o /dev/null -w '%{http_code}\n' --json '{"name": "Sample rotation", "definition": {"kind": "rotation", "schema_version": 1, "items": []}}' http://localhost:5173/api/systems/1/primitives`. Open `/systems/1`. Then run `MILES_DB_PATH="$TEMP/miles-verify/miles.db" uv run python -c "import os, sqlite3; c = sqlite3.connect(os.environ['MILES_DB_PATH']); c.execute('update system_primitive set schema_version = 99'); c.commit()"` (use the backend's own `MILES_DB_PATH` if you chose another) and reload. Press `all systems`, then open `Sample shed` | `201`. The page first opens as usual, with `Sample rotation`, `rotation` and `No items` under `Primitives`. After the reload it shows `Stored data can't be read.` in orange and no form. The list still shows every system. The `Sample shed` page shows the same message, because it loads its parent too | browser | 👤 Chrome unavailable |
| 22 | A rotation is made by keyboard | On `Sample household`, Tab to `add primitive` and press Enter. Type `Sample chores` in **Name**. Tab to `add item`, press Enter and type `Water plants`. Tab to `add item`, press Enter, type `Sweep porch` and press Enter | The page `New rotation` opens with focus on its heading. Each added item's **Label** takes the cursor. The last Enter shows `Saved.` and the heading is `Sample chores`. No item id is shown | browser | 👤 Chrome unavailable |
| 23 | Items are reordered and made unavailable | In the second item's **Label**, press Alt+Up. Tab to its **Available** box, press Space, then Tab to `save` and press Enter. Reload | `Sweep porch` moves to the top and keeps the cursor. After the reload it is still first and not ticked | browser | 👤 Chrome unavailable |
| 24 | The system page sums it up | Follow the `Sample household` link | Under `Primitives`: `Sample chores`, `rotation`, `2 items, 1 unavailable` | browser | 👤 Chrome unavailable |
| 25 | A refused value is shown at its field | Open `Sample chores`, clear the first item's **Label** and press `save` | `String should have at least 1 character` in orange under that **Label**, which has the cursor. Nothing is saved | browser | 👤 Chrome unavailable |
| 26 | Unsaved edits come back | Without saving, follow `Sample household`, click `home`, click `systems`, open `Sample household`, then `Sample chores`. Then press F5 and cancel the browser's question. Press F5 again and accept it | The empty **Label** is still empty and `unsaved changes` shows. The browser asks before reloading, and cancelling keeps the page and the edits. Accepting drops them: the stored label is back and `unsaved changes` is gone | browser | 👤 Chrome unavailable |
| 27 | A stale save offers two choices, and load latest drops the edits | Open `Sample chores` in two tabs. In the first, change **Notes** and save. In the second, change **Name** and press `save`, then press `load latest` | The second says `This changed elsewhere, so nothing was saved.`, keeps the typed name and shows `save again` and `load latest`, with no `save`. After `load latest` it shows the first tab's notes and the old name, with no `unsaved changes` | browser | 👤 Chrome unavailable |
| 28 | Save again keeps the edits | Reload both tabs. In the first, change **Notes** to `First notes` and save. In the second, change **Notes** to `Second notes`, press `save`, then `save again`. Reload it | After `save again`, `Saved.` shows and `save` is back. After the reload **Notes** is `Second notes` | browser | 👤 Chrome unavailable |
| 29 | Archive and unarchive | Press `archive`, then `confirm archive` | `Archived.`, the fields and item buttons can't be used, there is no `save`, and focus is on `unarchive`. `unarchive` brings them back | browser | 👤 Chrome unavailable |
| 30 | An archived primitive can be found again | Archive it again, follow `Sample household`, then tick **Show archived primitives** | `No primitives to show.` until the box is ticked, then `Sample chores` marked `archived`. Its link opens it. Unarchive it | browser | 👤 Chrome unavailable |
| 31 | An unknown address is handled | Open `/systems/1/primitives/999` and `/systems/1/primitives/new/nothing` | Both show `Primitive not found` and an `all systems` link | browser | 👤 Chrome unavailable |
| 32 | A new rotation is reported as saved once | On `Sample household`, press `add primitive`, type `Sample errands` in **Name** and press Enter. Reload. Then follow the `Sample household` link and press the browser's Back | `Saved.` shows after Enter. It doesn't show after the reload or after Back | browser | 👤 Chrome unavailable |
| 33 | An unfinished new rotation is kept for its own system | On `Sample household`, press `add primitive` and type `Half done` in **Name**. Click `all systems`, open `Sample garden` and press `add primitive`. Then click `all systems`, open `Sample household` and press `add primitive`. Clear **Name** | On `Sample garden` the **Name** is empty. Back on `Sample household` it holds `Half done` and `unsaved changes` shows. After clearing it, `unsaved changes` is gone | browser | 👤 Chrome unavailable |
| 34 | An undone edit is no edit | Open `Sample chores`, type `X` at the end of **Name**, then press Backspace. Press F5 | `unsaved changes` shows after `X` and goes after Backspace. The page reloads without a question | browser | 👤 Chrome unavailable |
| 35 | Archiving keeps unsaved edits | On `Sample chores`, type ` later` at the end of **Name**. Press `archive`, then `confirm archive`. Then press `unarchive` and `save` | While archived, **Name** still ends in ` later` but can't be typed in, `unsaved changes` shows and there is no `save`. After `unarchive` the edit is still there with a `save` button, not `save again`, and `save` gives `Saved.` | browser | 👤 Chrome unavailable |
| 36 | A primitive in an archived system can't be changed | On `Sample chores later`, follow the `Sample household` link, press `archive`, then `confirm archive`. Press the browser's Back. Afterwards follow the link again and press `unarchive` | `Its system is archived. Unarchive that one to change this.` shows, the fields and item buttons can't be used, and there is no `save`, `archive` or `unarchive`. After `unarchive` on the system page, `Sample chores later` is listed there again | browser | 👤 Chrome unavailable |
| 37 | A stopped backend loses nothing | Open `Sample chores later`, add ` two` to **Name**, stop `miles serve` and press `save`. Start it again with the same database, wait until it's ready and press `save` | First `The change may not have been saved (status 502).` in orange, with the text and `unsaved changes` still there. Then `Saved.` | browser | 👤 Chrome unavailable |
| 38 | The pages look right | Look at `Sample household`, a new rotation and `Sample chores later two`, at full size and at 800 x 600. Compare with "Systems" and "Forms" in `design.md` | Nothing is cut off or overlaps, and the owner is happy with the look and wording | human | 👤 human |
| 39 | Closing the desktop window with unsaved edits | On Windows, stop the backend and run `npm run build`. In Git Bash from the worktree root, run `MILES_DB_PATH="$TEMP/miles-verify/miles.db" MILES_PRIVATE_DIR="$TEMP/miles-verify/private" MILES_PORT=8775 uv run miles`. Open a primitive, type in **Name** and close the window with its X | It isn't known whether the window asks first. Record which: if it closes at once, the edits are lost, and the entry in `TODO.md` needs doing | human | 👤 human |

### Verification run

- Commit: 7f3cebf · Date: 2026-12-27 · Result: PARTIAL
- ✅ 0 · ❌ 0 · 👤 19 (of which 17 were automatable rows that could not run)
- Rows 21 to 37: 👤 Chrome unavailable. Two Chrome browsers are connected (macOS and Windows) and the owner has to choose one. The Verify agent couldn't ask, so it ran no browser action.
- The app did start: the UI on port 5173 and the backend on port 8775, with a temporary database, both returned 200.

## 8. Ready to merge?

**Yes, once Verify has run the table.** The review is approved and no acceptance criterion is left open.

Suggested further changes, none blocking: settle §4.3 before more kinds are added, and try row 39 on Windows. If the window closes without asking, a follow-up can handle its closing event.

## Cloud handoff
Issue: #118
PR: #391
Branch: feat/issue-118-primitive-pages-rotation-editor
Base: main
Plan: plan/issue-118-primitive-pages-rotation-editor.md
Reviewed: ca0f15d51a2ba5edbb706659c627bb5faee4c3eb
Needs Verify: none
