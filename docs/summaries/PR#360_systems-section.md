# PR #360: Systems section, list page and system page

Issue #117 (T9 of epic #3). Plan: `plan/issue-117-systems-section.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. New screens plus a small addition to the shared status message, and the work needed more than one review round (four, the first declined; the last two followed merges of `main`). The worst likely fault is a wrong or lost edit to a system's name or description, or a misleading message. The server still checks every change and refuses outdated ones. Nothing is deleted, there is no migration, and reverting the PR removes the screens and leaves the stored systems intact.
- Design decisions: med. Systems can be managed on screen for the first time (§3.1), but the screens cover only a name, a description and sub-systems. The first kind of building block, a rotation, now exists behind the API (PR #361), but no screen shows or makes one, and nothing else in MILES acts on systems yet.
- Considered higher: high, on both axes. Technical: real system names can now be typed in, but the storage format was already merged with its API in PR #346 and this PR doesn't change it. Design: a system doesn't work end to end until the owner can set up its building blocks on screen (T10) and act on them (T11), so one of those is the task to read about.
- Criteria resting only on testing-table rows: 8 (the visible indent of sub-systems; the automated test checks only that they are nested under their system)
- Thorough review: approved at med. It confirmed row 8's indent from the styles and the list screenshot.

## 2. What was built

**The owner had no way to see or change systems in MILES.** The storage and API existed, but only a command line could reach them. There is now a Systems entry in the navigation and the command palette, with two pages.

**The list page answers "what systems do I have, and which am I working under?"** It shows each system with its sub-systems indented below it and marks the active time system. Typing a name and pressing Enter adds a system. Archived systems stay hidden until "Show archived" is ticked. The code is in `frontend/src/sections/systems/SystemsList.tsx`.

**The system page is where one system is changed.** The owner can edit its name and description, make it the active time system or clear that, add sub-systems, and archive or unarchive it. A sub-system's page leaves out the active and sub-system parts, because the model has one level only. The code is in `SystemPage.tsx` in the same folder.

**When something goes wrong, the page says what happened to the change.** A refused name is explained beside its field, and the cursor goes there. If the system was changed in another window, the page loads the newer version, keeps what was typed and asks the owner to save again. If the server sends data the page can't show, a message and a reload link appear and the navigation stays usable.

**The first review round found four faults, all fixed:**
- A load error stayed on screen after a later load worked.
- The owner was told to "save again" on a system that had been archived elsewhere, where saving is impossible.
- Text changed back to its old value during a save was lost.
- Four screenshot links in the PR were broken.

The second round approved the result. The third and fourth approved it again after `main` was merged in twice, which changed only docs and one code comment here.

**Against the plan:** everything in the issue is there. Two things were added after the plan: the message for a system archived elsewhere (§3.4), and a way for a page to clear one particular status message (§4).

## 3. Design decisions

Systems are a core part of MILES, but these screens cover only their outline.

### 3.1 Systems can be managed inside MILES
Before, there was no screen. Now the owner can create, edit, archive and nest systems with the keyboard alone. Chosen by the issue.

### 3.2 The active time system is set by hand and changes nothing else yet
The owner marks one top-level system as the one being worked under. Chat still answers from the separate system document, and the help text says so. The concept comes from the issue; the exact wording is `ASSUMED:`.

### 3.3 Nothing can be deleted, and archiving asks first
Archiving hides a system and its sub-systems and makes them read-only. The "archive" button turns into "confirm archive" and "cancel", with focus on "cancel", so a stray Enter does nothing. The active time system can't be archived until it's cleared. Chosen by the issue and the existing API. `ASSUMED:` a sub-system of an archived system offers no archive or unarchive until its parent is unarchived.

### 3.4 A save refused because of a change made elsewhere is explained, not repeated
After a refused save, typed fields are kept, untouched fields take the newer values, and the owner decides whether to save again (`ASSUMED:`). If the system was archived elsewhere, the typed text stays visible in read-only fields and is described as unsaved (`ASSUMED:`, recorded in the PR body but not in the plan).

### 3.5 Smaller choices, all `ASSUMED:`
- After adding a system or sub-system, the page stays put with an empty field, so several can be added in a row.
- "Go to Systems" has no shortcut, because these are setup screens.
- Unsaved name and description edits are dropped when the page is left.
- The page heading takes focus without showing an outline.

## 4. Technical notes

- **One change at a time per page.** A second Enter while a change is on its way is ignored. Without this, a double press could add a system twice or cause a false "changed elsewhere" message.
- **A sub-system's page makes two requests**, one for its parent, because only the parent shows whether it's archived. If the parent can't be loaded, the page shows an error instead of the sub-system.
- **The shared status message gained `dismiss(id)`.** It clears one message only if it is still the one showing. Other screens don't use it, so they behave as before. A mistake would show as a stale error or a missing confirmation on the list page.
- **The API types are written by hand.** A test compares them with the shared examples file, which a backend test compares with the real schema, so a change on one side fails a test.
- **Tests replace the server with made-up answers.** The PR body says creating, a refused name, a refused archive, an outdated save and archiving were also tried against a real server.
- **Building blocks are loaded but not shown.** The API returns a system's building blocks with it since PR #361, and the page ignores them until T10. The one visible effect is the first gap in §4.1.
- **The pages have their own error boundaries.** PR #348 (still an open draft) puts one around every section, and these then become redundant but harmless.

### 4.1 Known gaps, not blocking
- If a stored building block can't be read, its system's page and its sub-systems' pages show only `Stored data can't be read.`, so none of them can be viewed or changed there. The list still works. It's unlikely now, because building blocks can only be made through the API, which checks them. T10 should decide whether to show the rest.
- If a system or sub-system is created but the reload after it fails, the load error replaces "Created ...". The owner could think it failed and add it twice, and can then only archive the extra one.
- Confirming archive throws away unsaved name and description edits without saying so.
- If the name was changed elsewhere while an unsaved name edit is open here, adding a sub-system loads the newer version without a message. The next save then replaces the newer name. The heading does show it. The same goes for the description, which nothing else on the page shows.
- If the list failed to load and a new system's name is then refused, the load error goes and "Loading…" stays until the next load.
- A held Enter can repeat on two controls. It can set and then clear the active time system, or replace "Created ..." with "Enter a name." Nothing is lost, and the page shows the result.

All six are in `docs/TODO.md`.

## 5. Check before merging

- **Verify was skipped, so every row below is still `pending`.** While this summary was updated, a throwaway browser script ran the main steps and checks of all 21 rows against a real backend on the merged code, and all passed. It didn't check colours or the exact Git Bash commands in row 21. `/autoship-land` on the laptop can still run the table properly.
- **The look and wording are not approved yet.** The form styles are still a first draft. The screenshots are in the PR body.

## 6. Docs updated

- `docs/TESTING_AND_EVALUATION.md`: §63 gained rows for the cases found in review and others it lacked, and row 21 for a building block that can't be read; the navigation in §51 row S1 now includes `systems`.
- `docs/systems-framework.md`: a new "Pages" section with the rules the screens follow, including that building blocks aren't shown yet.
- `docs/architecture.md`: where the Systems pages live.
- `docs/conventions/frontend.md`: how to clear one status message.
- `docs/design.md`: the look of the Systems pages, marked as unconfirmed.
- `docs/TODO.md`: the gaps in §4.1 and two follow-ups added (the unreadable building block extends PR #361's item); the item about never having seen a real MILES error in the UI removed, because the PR's real-server check covered it.
- `docs/manual-tests/shared-ui-pieces.md`: the status message now has a screen that uses it.
- `docs/manual-tests/hours-section.md`: the navigation in row 10 now includes `systems`.
- `README.md`: the list of what the window shows today.

## 7. Manual testing for this branch

Start the real backend and the UI dev server as in "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`, with a database path that doesn't exist yet, and open `http://localhost:5173/`. Run the rows in order: later rows use what earlier ones made.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The section opens by keyboard, with focus on its heading | From Home, press Ctrl+K, type `systems` and press Enter. Then press Tab once | `/systems` opens, `systems` is current in the navigation, and `No systems to show.` shows. Before Tab, `document.activeElement.textContent` is `Systems`. After Tab the cursor is in **New system name** | browser | pending |
| 2 | A system is made with a name and Enter | Type `Sample household`, press Enter, type `Sample garden`, press Enter | Each is listed, `Created Sample garden.` shows, and the field is empty and still has the cursor | browser | pending |
| 3 | A refused name is shown beside the field | With the field empty, press Enter | `Enter a name.` in orange under the field, which has an orange border and the cursor. Nothing is added | browser | pending |
| 4 | A system page opens filled in | Tab to the `Sample household` link and press Enter | The heading is `Sample household` and has focus. **Name** holds `Sample household` | browser | pending |
| 5 | Name and description are saved | Type `An invented system.` in **Description**, then focus `save` and press Enter. Reload the page | `Saved.` shows. After the reload the description is still there | browser | pending |
| 6 | A long name is refused beside the field | Fill **Name** with 121 letters and press Enter | `Use 120 characters or fewer.` under **Name**, which has focus and keeps the text. Reloading shows `Sample household` | browser | pending |
| 7 | The active time system is set | Press `set as active time system`, then `all systems` | `This is now the active time system.` and the button reads `clear active time system`. The help text says it is separate from the system document MILES answers from. In the list, `active time system` follows `Sample household` only | browser | pending |
| 8 | A sub-system is added and indented | Open `Sample household`, type `Sample shed` in **New sub-system name** and press Enter. Press `all systems` | `Created Sample shed.` and it is listed on the page. In the list it is indented under `Sample household` | browser | pending |
| 9 | A sub-system has no active or sub-system parts | Open `Sample shed` | `Part of Sample household` with a link, a form and `archive`. No `set as active time system` and no `add sub-system` | browser | pending |
| 10 | The active system can't be archived, and the message is in view | Set the window to 800 x 600. On `Sample household`, Tab to `archive`, press Enter twice, then Enter on `archive` again and Shift+Tab to `confirm archive`, and press Enter | The first Enter shows `confirm archive` and `cancel` with focus on `cancel`. The second puts `archive` back. After `confirm archive`, `The active time system can't be archived.` shows in orange at the top of the window, and focus is on `archive` | browser | pending |
| 11 | Archive and show archived | Open `Sample garden`, press `archive`, then `confirm archive`. Press `all systems`, then tick **Show archived** with Space | `Archived.`, the fields can't be typed in, there is no `save`, and focus is on `unarchive`. The list leaves `Sample garden` out until the box is ticked, then marks it `archived` | browser | pending |
| 12 | Unarchive | Open `Sample garden` and press `unarchive` | `Unarchived.`, the fields can be typed in again and focus is on `archive` | browser | pending |
| 13 | A change made elsewhere isn't overwritten unnoticed | Open `Sample garden` in two tabs. In the first, change **Description** and save. In the second, change **Name** and press Enter | The second says it wasn't saved and the edits are kept. Its **Name** is what was typed and its **Description** is the first tab's. Pressing `save` then says `Saved.` | browser | pending |
| 14 | A save on a system archived elsewhere is explained | Open `Sample garden` in two tabs. In the first, press `archive`, then `confirm archive`. In the second, add ` unsaved` to **Name** and press Enter. Afterwards press `unarchive` in the second tab | The second says `This was archived elsewhere, so your edit wasn't saved. Any text you changed is still shown here, unsaved.` The typed name is still there, the fields can't be typed in and there is no `save`. After `unarchive`, `Unarchived.` shows and `save` is back | browser | pending |
| 15 | The active time system is cleared | Open `Sample household` and press `clear active time system` | `The active time system is cleared.` The button reads `set as active time system`, and the green `active time system` line above the form is gone | browser | pending |
| 16 | A sub-system of an archived system can't be changed | On `Sample household`, press `archive`, then `confirm archive`. Press `all systems`, tick **Show archived** and open `Sample shed`. Afterwards open `Sample household` through the `Part of` link and press `unarchive` | In the list, both `Sample household` and `Sample shed` are marked `archived`. The `Sample shed` page says `The system this is part of is archived. Unarchive that one to change this.`, its fields can't be typed in, and there is no `save`, `archive` or `unarchive`. After `unarchive`, `Sample shed` is listed on the `Sample household` page again | browser | pending |
| 17 | An unknown address is handled | Open `/systems/999`, then `/systems/abc` | Both show `System not found` and an `all systems` link | browser | pending |
| 18 | Data that can't be shown gives a message, not a blank app | Open `/`. Run in the page: `const f = window.fetch; window.fetch = (u, o) => String(u).includes('/api/systems') ? Promise.resolve(new Response('{}', { headers: { 'Content-Type': 'application/json' } })) : f(u, o)`. Click `systems` in the navigation. Then click `Reload the page` | `Something went wrong` and `This page couldn't be shown.` show, with the navigation still above them. After the reload the list shows | browser | pending |
| 19 | A stopped backend is reported | On the `Sample garden` page, add ` two` to **Name**, stop `miles serve` and press `save` | `The change may not have been saved (status 502).` in orange. What was typed stays | browser | pending |
| 20 | A load error goes away after a later load works | With the backend still stopped, press `all systems`. Start `miles serve` again with the same database and wait until it's ready. Tick **Show archived** | First `Couldn't load this (status 502).` in orange. After the tick, the systems are listed and the orange line is gone | browser | pending |
| 21 | A building block that can't be read stops its system's page, not the list | With the backend running, in Git Bash from the worktree root: `curl -s -o /dev/null -w '%{http_code}\n' --json '{"name": "Sample rotation", "definition": {"kind": "rotation", "schema_version": 1, "items": []}}' http://localhost:5173/api/systems/1/primitives`. Open `/systems/1`. Then run `MILES_DB_PATH="$TEMP/miles-verify/miles.db" uv run python -c "import os, sqlite3; c = sqlite3.connect(os.environ['MILES_DB_PATH']); c.execute('update system_primitive set schema_version = 99'); c.commit()"` (use the backend's own `MILES_DB_PATH` if you chose another) and reload. Press `all systems`, then open `Sample shed` | `201`. The page first opens as usual, with no sign of `Sample rotation`. After the reload it shows `Stored data can't be read.` in orange and no form. The list still shows every system. The `Sample shed` page shows the same message, because it loads its parent too | browser | pending |

### Verification run
- Skipped (--skip-verify)

## 8. Ready to merge? / Suggested further changes?

Ready to merge. The review approved the code, and the gaps in §4.1 can wait for a later Systems task.

## Cloud handoff
Issue: #117
PR: #360
Branch: feat/issue-117-systems-section
Base: main
Plan: plan/issue-117-systems-section.md
Reviewed: 543684da5c939708b21b47173ecd6d42344a763f
Needs Verify: none
