# PR #150 summary: load and split the active system document, using the shared private-folder check

Issue #94, task T9 of epic #17 (MILES chat core). Plan: `plan/issue-94-active-system-document.md`. Review: 3 rounds. Round 1 was declined because CI was red on an unformatted code block in the plan file; round 2 approved. Main was then merged in and the check's home changed (§3.1); round 3 approved that revision (543a556) with no required changes.

## 1. Criticality
Criticality: med

- Technical risk: med. The PR lets `miles.ai` use the shared privacy check (`check_private_dir` in `miles.privatefiles`) and changes the check slightly (§3.2) so it also steps past a path that runs under a file. That check is what stops personal files landing in a folder the public repo tracks, so a subtle mistake in it would matter. But the change can only make the check reach the same answer it would have reached for a sensible folder, the importer's whole test suite passes unchanged, and a new test pins the new case. Nothing stores, sends or deletes data: the new loader only reads one file and returns values in memory, and nothing calls it yet. Reverting the PR puts everything right. Round 3 found one slow case in the splitter (§3.5): a heading line with a huge run of spaces could make a load hang. It can't be reached yet and a revert or small fix cures it. Med rather than low because a shared core utility changed, the merge with main reworked logic, and three review rounds were needed.
- Design decisions: low. Nothing reaches the owner yet: no route, command or UI calls the loader. §2.1 and §2.2 set how MILES will see the system document once chat exists (one file, read fresh, split at headings), which the owner will feel later through T10 (#95) and T11 (#96); the task where chat first answers from the document end to end is the place for a high design review.
- Considered higher: med on the design axis, because the splitting rules (only `#` headings split, 1 MB limit) shape what chat will later quote. Not taken: users experience none of it in this PR, and each rule is a planner assumption filling in a detail of a concept the epic scope already set. High on the technical axis was not considered: no real data is written, nothing leaves the machine, and a revert undoes everything.
- Criteria resting only on testing-table rows: none

## 2. Design decisions

### 2.1 MILES reads its knowledge of the owner's system from exactly one file, fresh each time

Component: the MILES chat core's input, which will be central once chat exists, but is unused today.

Before: nothing in the app read the owner's system document. After: there is a loader that reads `systems/active-system.md` inside the private folder, and only that file. It never lists the folder or opens a neighbour, so other private files can't leak into what chat sees. It rereads the file on every call, so an edit the owner saves is picked up on the next message with no restart. If the file can't be used, the loader says why with one of six fixed states (loaded, missing, empty, unreadable, too large, unsafe location) instead of failing, so T11 can word a helpful reply for each. The issue and epic scope asked for this; the planner chose a 1,048,576-byte limit (a file of exactly that size loads) and that a folder named `systems` that is actually a file counts as "missing", while a folder where the document should be counts as "unreadable".

### 2.2 The document is split into parts at Markdown headings

Component: how the later selector (T10) picks which parts of the system to send to Claude, and how the prompt builder (T11) shows the outline.

Each `#` to `######` heading starts a part, labelled with its full heading path such as `Work > Gears`. A part holds only the text directly under its heading, not its sub-headings' text, and every heading gives a part even if it has no text, so T11 can show the whole outline. Text before the first heading becomes a part called "Active system" (a fixed name, so no file name appears). Headings inside fenced code blocks don't split. Planner choices the owner may want to know about, since they decide how the owner should format the document:

- Underlined (setext) headings don't split, because `---` also means a rule or front matter and a wrong split was judged worse than a larger part.
- A bare `#` line, `#hashtag` without a space, and a line indented four spaces are ordinary text.
- Windows line endings are turned into plain line feeds first; bad bytes become the replacement character rather than failing the load.

## 3. Technical notes

### 3.1 What was built versus the plan

Built as the revised plan says. The PR first moved `check_private_dir` and `IGNORED_FOLDER` from the importer into `miles.config`. Main then moved them to `miles.privatefiles` (PR #145), so the merge kept that one copy and dropped this PR's: `miles.config`, the importer and their tests are now identical to main. `miles.ai.documents` imports the check from `miles.privatefiles`. The new `src/miles/ai/documents.py` holds the state, part and document types, `load_system_document` and the public `split_document`, which T10 and T11 can call on invented text in their tests. `tests/test_ai_documents.py` covers each of the six states, the no-path rule, the single-file rule (with an audit hook that records every file open and folder listing during the call), the edit-is-seen rule, every splitting rule in the plan and a source check that `splitlines` is never used. `tests/test_ai_imports.py` gained `miles.ai.documents` in its import-safety subprocess, and its allow-list gained exactly `miles.privatefiles`, with a row proving that import is accepted and one proving `miles.extract` is still refused. `docs/architecture.md` states the same rule.

One divergence from the first plan: the change to the shared check (§3.2), which the revised plan now includes. Apart from that import rule, the plan's permanent doc edits were deferred to this stage and are drafted in §5.

### 3.2 Change to the shared check: a path under a file is now stepped past

`check_private_dir` walks up from the given folder until it finds the repo root, skipping ancestors that don't exist. On Linux, asking whether `private/systems/active-system.md` is the repo root when `systems` is a file raises "not a directory" rather than "not found", so the walk stopped with an error and the loader reported "unsafe location" instead of "missing" (`test_systems_is_a_file` failed on the Linux CI runner only). The fix skips that error too. This is safe: a path under a file can't be the repo root, so skipping it only lets the walk continue to the parents, where the real answer is found. The importer (`python -m miles.extract`) uses the same function, so it changes there too, in the same harmless way: a refusal becomes the right answer only in a case the importer would never have reached usefully. The reviewer judged it safe, and `test_check_private_dir_walks_past_a_path_under_a_file` in `tests/test_privatefiles.py` pins both outcomes (under `private` passes, under `data` is refused). That test only guards the fix on Linux, which CI uses: Windows reports "not found" for such a path, so there it passes with or without the fix.

### 3.3 Safety check before the file is opened

The loader resolves both the private folder and the document path and checks each, so a link from inside `private` to a file elsewhere in the repo is caught, as the importer does for `staging`. If the check can't be made (no repo root, a failed comparison), the result is "unsafe location": a check that can't complete never counts as safe. The check runs first, so an unsafe file is never opened at all (a test proves it).

### 3.4 No path in any value

The check's refusal text names the folder, so it is dropped, not stored; exception messages are never kept. A test asserts that for every state, neither the result's `repr` nor any field contains the temporary folder, `systems` or `active-system`. That matters because these values will later go to Claude and the UI.

### 3.5 Gotchas and risks

- **A heading line with a very long run of spaces or tabs is slow to split.** The pattern that removes a closing `#` run (`_CLOSING_RUN` in `miles.ai.documents`) takes four times as long when the run doubles: about 0.3 s for 8,000 spaces in the middle of a heading and 1.2 s for 16,000. The result is still correct. At that rate, a file near the 1 MB limit made of one such line would take over an hour (extrapolated, not run), and once chat calls the loader the owner would see a message hang. An ordinary document never has such a line, so the reviewer didn't block on it. §5.3 drafts a follow-up to fix it before chat uses the loader.
- `except OSError, RuntimeError:` without brackets is Python 3.14+ syntax (PEP 758), valid on 3.15, as already noted for `miles.ai.pricing`.
- Tests patch `documents.find_repo_root`, because the loader imports it by name. A later refactor that calls `miles.config.find_repo_root` through the module would quietly bypass those patches.
- The audit hook in the tests can't be removed once installed; it is installed once and switched on only during the call.
- A heading that itself contains ` > ` makes the joined `heading` label ambiguous; the tuple keeps the parts apart. Not handled further (planned).
- If the owner saves the file while it is being read, the loader gets whatever the system returned; there is no lock. With one small file, this is unlikely and fixed by the next message.

## 4. Before deciding to merge

- Confirm the splitting choices in §2.2, above all that underlined headings don't split, since they decide how the owner should format the document.
- Confirm the 1 MB limit (§2.1).
- Decide whether the slow heading case (§3.5) can wait for the follow-up in §5.3. Nothing calls the loader until chat is built.
- Note that `miles.ai` may now import `miles.privatefiles` (§3.1), which widens its import rule by one module.

## 5. Proposed doc changes

### 5.1 `docs/architecture.md`

The import rule for `miles.privatefiles` is already in this PR. Still to add:

Add under "Conventions for later epics", after "AI costs":

```markdown
### System document

`miles.ai.documents.load_system_document(settings)` reads the owner's system document, `systems/active-system.md` under `private_dir`, and nothing else: it opens no other file and lists no folder. It reads the file on every call, so an edit applies to the next message without a restart. It never raises for a problem with the file or folder; the result's `state` is one of `loaded`, `missing`, `empty`, `unreadable`, `too_large` (over 1,048,576 bytes; exactly that size loads) or `unsafe_location`. Before opening anything it runs `check_private_dir` on the resolved private folder and the resolved document path; a check that can't be made counts as unsafe.

Bytes are decoded as UTF-8 with a leading BOM dropped and bad bytes replaced; CRLF and CR become LF. `split_document` (public, so later tasks can test with invented text) splits on line feeds only, never `str.splitlines()`, and starts a part at each ATX heading (`#` to `######`) outside a fenced code block. A part has a heading path such as `("Work", "Gears")` and only the text directly under its heading; every heading gives a part, even with no text. Text before the first heading is a part headed `Active system`. Underlined headings don't split. No state, part or `repr` holds a path or an exception message, so results are safe to show in the UI or send to Claude.
```

In "Settings", add at the end of the first paragraph:

```markdown
`check_private_dir` lives in `miles.privatefiles`; every reader or writer of `private_dir` must call it on the resolved path before opening or writing anything there (the desktop window doesn't yet; see [`TODO.md`](TODO.md)). It skips ancestors that are missing or sit under a file.
```

### 5.2 `docs/extract-package.md`

No change: it already says the check lives in `miles.privatefiles`.

### 5.3 `docs/TODO.md`

Replace the `MILES_PRIVATE_DIR` entry with:

```markdown
- **`Settings` accepts an unsafe `MILES_PRIVATE_DIR`.** An empty value means the repo root, and a value such as `data/exports` or `~/exports` (`~` isn't expanded) means a folder in the public repo that git doesn't ignore. `check_private_dir` is shared in `miles.privatefiles`; the import command and the system document loader (`miles.ai.documents`) call it, but `Settings` itself still accepts the value. Any other code that reads or writes `private_dir` must call it too. The desktop window still does without the check: it writes its temporary data to `<private_dir>/webview` and deletes that folder when it closes. With an unsafe value, that data sits in a folder git doesn't ignore while MILES runs, for example `webview` in the repo root. Follow-up: call `miles.privatefiles.check_private_dir` before the window starts. `miles serve` doesn't use the folder. (From PR #62, PR #78, PR #81, PR #82, PR #145 and PR #150.)
```

Add, next to the other follow-ups for epic #17:

```markdown
- **A heading with a huge run of spaces is slow to split.** `_CLOSING_RUN` in `miles.ai.documents` takes quadratic time on a heading line with a very long run of spaces or tabs (about 0.3 s for 8,000), so a strange file under the 1 MB limit could hang a load. The result is still correct. Follow-up: strip the closing `#` run in linear time, with a test, before chat calls the loader (T11, #96). (From PR #150's review.)
```

### 5.4 `README.md`

No change: its "Extract package" bullet already says that any code reading or writing under `private_dir` calls `miles.privatefiles.check_private_dir` first.

### 5.5 `docs/TESTING_AND_EVALUATION.md`

No new rows: nothing in this PR can be reached from a command, route or UI. The existing import-command row "A folder inside the repo that git doesn't ignore is refused, and nothing is created" and the row "The shared folder check accepts a `private` folder inside the repo and a folder outside it, and refuses the repo root" still cover the check and need no change; the regression row in §7 is for this branch only and should not be added.

## 6. Planning follow-up

None. Issue #94 and epic #3's plan both put `check_private_dir` in `miles.privatefiles`, which is where it is. Epic #17's scope and task list still say it moves to `miles.config`; issue #94 replaced that on 2026-12-18.

## 7. Manual testing for this branch

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| Regression: the import command still refuses a private folder inside the repo that git doesn't ignore, after the check changed | From the worktree root: `uv run --frozen python -m miles.extract --private-dir data/exports; echo "exit $?"; ls -d data` | `error: private folder <repo>\data\exports is inside the repository but not under a folder named "private"; nothing was read or written` (with `/` separators on Linux), then `exit 2`, then a `No such file or directory` error for `data` | cli | ✅ auto: refusal message as expected, `exit 2`, no `data` folder |

### Verification run
- Commit: 66e23da · Date: 2026-12-18 · Result: PASS
- ✅ 1 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

Yes, once the owner is happy with the splitting choices in §2.2 and the size limit in §2.1. Finish & Cleanup should apply §5. One optional code change: make the closing-`#` handling linear (§3.5), now or as the §5.3 follow-up. It doesn't block the merge.
