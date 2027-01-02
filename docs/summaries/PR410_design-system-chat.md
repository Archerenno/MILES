# PR #410: design a system in chat

Issue #220 (epic ML-42). Plan: `plan/issue-220-design-system-chat.md`. Four review rounds: two declined, then two approved (§2.7).

## 1. Criticality
Criticality: high
Rated: e6a97f369b4a6fd6fc0bc39f6abef9da8f7722f1

- Technical risk: med. The change spans the AI service, the prompt builder, the private-file writer and Chat, needed more than one review round, and two acceptance criteria rest on how the real Claude behaves, which no automated test covers. If it's wrong, the owner could get a poor draft, a missed conflict or a failed save. Reverting the PR puts that right: it only ever adds new files in one folder, changes no existing file and has no database change. Approved systems stay as plain text files.
- Design decisions: high. MILES can create a system for the first time (§3.1), which the master plan calls most of what the owner wants it for. Claude writes the draft and looks for the conflicts, and the owner decides (§3.2).
- Considered higher: high on the technical axis. Real data is written, but only as new files that never replace one. More personal text goes to Claude (§3.3), but to the service that chat already uses and within the monthly budget rules. No critical criterion is met.
- Criteria resting only on testing-table rows: 16, 17

### 1.1 Formal review checklist

- **Saving never overwrites.** `save_design` in `src/miles/ai/design.py` and `create_bytes_atomic` in `src/miles/privatefiles.py`. The older `write_bytes_atomic` in the same file, which the importers use, was split up to share code, so check that it still behaves the same.
- **What is sent to Claude.** `_other_systems` in `src/miles/ai/design.py`: the work document is recognised only by the word `arro` in its file name (§3.3).
- **Confirm the design decisions:** conflicts are found by AI, not by code (§3.2); an unfinished design is lost on a reload (§3.4); Haiku asks the questions (§3.5).
- **The merge with `main`** in `frontend/src/sections/Chat.tsx`, where designing and typing `/clear` meet (§2.1). It was resolved by hand, and row 21 tests it.
- **Rows to run yourself:** 16 to 18 (real Claude, invented data), 19 (your own documents) and 20 (the look).

### 1.2 How it works now

You can turn a goal into a complete written system without leaving MILES.

1. In Chat, you open the design screen and type what the system is for.
2. MILES reads your active system and the related parts of your other systems, then asks up to four short questions with suggested answers. You can skip them.
3. It writes a full draft: the goal, the rules, when it runs, the time it takes each week, how it fits with your other systems, and any existing rule it clashes with.
4. You ask for changes in plain words as often as you like. Each change gives a whole new draft.
5. One key saves it as a new document, one key throws it away. Nothing is saved before that, and no existing document is ever changed.
6. From then on, chat can answer questions about the new system, and later designs take it into account.

MILES doesn't run, remind you of or enforce the new system yet. The conflict check is the AI's reading, not an exact check by code.

You could adjust: how many questions it asks, which model asks them, how much of your documents it reads, how long a draft may be, what a draft must contain, and whether unfinished designs are kept.

## 2. What was built

### 2.1 Starting a design without starting one by accident
A normal question must never turn into a design. So a design has its own screen, opened with the "Design a system" button in Chat or `Alt D`, and the chat box still only sends messages. Text already typed in the chat box becomes the goal and stays in the box as well. The exception is `/clear`, the command that empties the chat: it isn't a goal, so the goal starts empty, and the command stays in the box and still works afterwards. The screen is `frontend/src/chat/DesignSystem.tsx`.

### 2.2 Questions before the draft
A draft made from one sentence would guess at things only the owner knows, such as how strict to be. MILES asks up to four questions, each with suggestions to pick and a field for the owner's own words. "Skip the questions" and "Draft now" go straight to a draft, and so does a goal that needs no questions.

### 2.3 The draft and its changes
The draft has fixed headings, so that nothing the issue asks for is left out, and names the known rule shapes it uses, so that it can become a structured system later (#41). It is shown as plain text. A requested change sends the current draft back and gets a complete new one. A reply that was cut off or refused is shown as a failure, never as a shorter system. The instructions to Claude are in `src/miles/ai/context.py` and the logic in `src/miles/ai/design.py`.

### 2.4 Saving
Approval writes exactly the text on screen to a new file in `systems/designed/` under the private folder, named after the draft's title. If the name is taken, the new file gets a number. Approving the same text twice gives one file.

### 2.5 Asking about it afterwards
Chat's search of the owner's files now includes that folder, so a saved system can be asked about at once (`src/miles/ai/files.py`).

### 2.6 Compared with the plan
Built as planned, with three additions. Two came from review: Claude is told when the list of the other systems' headings had to be cut, so that the draft says its conflict check was incomplete; and closing a design refreshes the spend line in Chat, because designs use the same budget. The third came from merging `main`, which had gained `/clear` (PR #417): a design doesn't take that command as its goal.

### 2.7 The review rounds
- **Round 1** found four faults, all fixed with tests: a typed answer that began like a suggestion lost its start; skipped answers were still sent with the first change; a cut list of headings was not mentioned; and discarding during a save still wrote the file.
- **Round 2** found no fault in the feature. The branch conflicted with `main` and CI hadn't run. `main` was merged, and the heading row's layout was fixed.
- **Round 3** approved commit 04d72f4. `main` then gained `/clear`, which conflicted in the Chat screen, so it was merged again, with tests for both ways of opening a design.
- **Round 4** approved the merged commit, e6a97f3. CI passes on it, backend and frontend.

## 3. Design decisions

### 3.1 MILES can create systems (asked for by the issue)
Component: Chat, which is core. Before, MILES could only answer from documents the owner wrote alone. Now it writes a new one with them. The result is a written document, not a set of rules that code can run.

### 3.2 The AI drafts and finds conflicts, the owner decides (asked for by the issue)
Component: the owner's systems, the core of the product. Claude lists the existing rules it thinks the draft contradicts, and is told never to settle a conflict itself. This isn't an exact check: Claude can miss one, and it sees only part of the documents. The planner chose to check only against what is sent (`ASSUMED:`), because the issue says to send only what the goal needs. The alternative, sending everything, costs more and shares more.

### 3.3 Designing reads more of the owner's documents
Component: what leaves the computer. A design sends the active system document as chat does, the headings of the other system documents, and up to 24,000 characters of their text (6,000 past the monthly cap). Notes, lists, goals and tickets are not sent. The issue asked for the work document to be left out; the planner chose to recognise it by the word `arro` in its file name (`ASSUMED:`), so renaming it without that word would send it.

### 3.4 A design is a separate screen with no history (`ASSUMED:` by the planner)
Component: Chat. The goal, questions and drafts are not chat messages, and an unfinished design is kept only while MILES is open. It survives switching sections but not a reload. The alternative was to store drafts, which nothing asked for and which would keep more personal text.

### 3.5 Limits and models (`ASSUMED:` by the planner, except Sonnet for drafts)
Haiku asks the questions, at most four. Sonnet writes the drafts, as the issue asks. Past the monthly cap Haiku writes them too, and the screen says so.

## 4. Technical notes

### 4.1 Longer replies
A full system is much longer than a chat reply, so drafts have their own limit: 8,000 output tokens, or 6,000 past the cap. Any call allowed more than 2,000 waits up to 240 seconds instead of 60. If 8,000 is still too few, the owner sees that the reply was cut off and has paid for it.

### 4.2 Chat waits for a draft
Claude calls run one at a time. A chat message sent while a draft is being written waits until it is done, up to 240 seconds.

### 4.3 How a save avoids overwriting
The finished text goes to a temporary file, which is then hard-linked to its name. Linking fails if the name exists, while a rename could replace the file on some systems. The cost is that a disk without hard links, such as an exFAT one, can't be saved to. The owner then sees that the system couldn't be saved, and nothing is written.

### 4.4 No database change, no new dependency
The screen holds the design and sends it with each request. The server stores only the usual cost row for each Claude call, with no text in it.

### 4.5 Known gaps
All were left by the reviewers as not blocking, checked against the code and still true. They are in `docs/TODO.md` under "Design a system (ML-42)".

- A text over 4,000 characters in the chat box becomes the goal, and the server then refuses it with only "Something went wrong. Try again."
- After a save, `Esc` and then `Alt D` shows the "Saved" page again. "Done" must be pressed first.
- A suggested answer can still be changed while the draft is being written. That draft ignores the change, but a later revision uses it.
- If no part of the other systems matches the goal and they are too long to send whole, parts are sent in document order, possibly unrelated ones.

The reviewers also noted that `docs/design.md` had no entry for this screen. It has one now, marked as a proposal.

## 5. Check before merging

1. **Nothing has run against the real Claude.** Whether drafts are good, real conflicts are spotted and replies arrive in time is unproven until rows 16 to 18 pass.
2. **The name of your work document** must contain `arro` as a separate word, such as `arro-work-system.md`, or it will be sent (§3.3).

## 6. Docs updated

- `docs/architecture.md`: a new "System design" part, a row in "Where code goes", the longer timeout and output limit, and the folder of designed systems among the files chat reads.
- `docs/design.md`: the look of the screen, as a proposal.
- `docs/conventions/backend.md`: designs go through `miles.ai.design`.
- `docs/manual-tests/design-system-chat.md` (new) and §73 of `docs/TESTING_AND_EVALUATION.md`: the rows of §7 and the script they use.
- `docs/manual-tests/chat-other-files.md`: row 16 names the new folder.
- `docs/TODO.md`: the gaps of §4, what the owner should try and confirm, and two older entries corrected.
- `README.md`: the feature, and what a design sends to Claude.

## 7. Manual testing for this branch

The setup, and the `start`, `stop`, `save`, `draft`, `sent` and `saved` commands used below, are in [`docs/manual-tests/design-system-chat.md`](../manual-tests/design-system-chat.md). Rows 16 to 18 use one run of `npm run real-claude`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The whole flow by keyboard alone | `start`. In the empty Chat box press Alt+D, type `polish more lanterns` and press Ctrl+Enter. Type `Strict, but not on Sundays`, press Tab, then Space. Press Ctrl+Enter. When the draft shows, press Tab, type `halve the time a day` and press Ctrl+Enter. When the new draft shows, press A. Then run `saved` and `sent` | The focus starts in the goal field, then in `Your own answer` under `How strict should it be?`, which keeps every letter typed. Space picks a suggestion of the second question. The first draft says `20 minutes.` under `## Time per week` and the second `10 minutes.`, and each takes the focus. A gives `Saved to your designed systems as polishing-lanterns.md. You can ask MILES about it in the chat.` `saved` prints only that name. `sent` prints one `questions claude-haiku-5-5` line, then two `draft claude-sonnet-5-5 limit=8000` lines with `answers=True`, the last with `change=True` | browser | ✅ auto: focus and typing as expected; drafts 20 then 10 minutes; `saved` shows only polishing-lanterns.md; `sent` as expected |
| 2 | The questions can be skipped | `start`. Press Alt+D, type `polish more lanterns`, press Ctrl+Enter, type `Strict` as the first answer, then activate `skip the questions`. Then run `sent` | A draft starting `# Polishing lanterns` shows. The last `sent` line is a `draft` with `answers=False` | browser | ✅ auto: draft `# Polishing lanterns`; last `sent` line is a draft with answers=False |
| 3 | A draft straight away, and a goal with nothing to ask | `start`. Draft a goal, then press D. Press Alt+D, type `nothing to ask about lanterns` and press Ctrl+Enter | The first draft shows with no questions before it. D goes back to the chat. The second goal also goes straight to a draft | browser | ✅ auto: draft with no questions, D back to chat, nothing-to-ask goal went straight to a draft |
| 4 | Discarding writes nothing | `start`. Draft a goal and press D. Run `saved`. Press Alt+D | The chat is back with the focus in its box, `saved` prints `nothing saved`, and the goal field is empty | browser | ✅ auto: chat box focused, `nothing saved`, goal field empty |
| 5 | `A` and `D` are letters while typing | `start`. Draft a goal, press Tab and type `add a day`. Run `saved` | `What should change?` holds `add a day`, the draft still shows, and `saved` prints `nothing saved` | browser | ✅ auto: `add a day` in the change box, draft still shown, `nothing saved` |
| 6 | The draft is plain text | `start`. Draft a goal | The draft shows `**one**` and `## Goal` exactly like that, with nothing bold and no real headings | browser | ✅ auto: `**one**` and `## Goal` shown literally |
| 7 | A design is kept through Esc and other sections, but not a reload | `start --delay 8`. Draft a goal, press Esc at once, click `home`, wait 10 seconds, click `chat` and press Alt+D. Then reload and press Alt+D | `MILES is drafting. This can take a few minutes…` shows first. Alt+D brings back the finished draft. After the reload the goal field is empty | browser | ✅ auto: drafting notice, finished draft back after Esc and Home, goal empty after reload |
| 8 | An ordinary message never starts a design | `start`. Type `design a system for polishing lanterns` in the Chat box and press Ctrl+Enter | A `you` row and the canned reply appear in the conversation, and the heading still reads `Chat` | browser | ✅ auto: `you` row and canned reply, heading `Chat` |
| 9 | The action is listed in Chat only | `start`. Open `/chat`, press Ctrl+K and type `design`. Press Esc, open `/`, press Ctrl+K and type `design` | In Chat: a `design a system` row with `Alt D`. On Home: `No matching action` | browser | ✅ auto: `design a system` with `Alt D` in Chat; `No matching action` on Home |
| 10 | A cut-off or refused reply shows nothing of it | `start`. Press Alt+D, type `please cut lanterns` and activate `draft now`. Change the goal to `please refuse lanterns` and activate `draft now` | First `The reply was cut off, so none of it is shown. Ask for something shorter.`, then `Claude refused the request.`, both in orange with the goal kept. `Half a sys` never shows | browser | ✅ auto: both messages in orange with goal kept; `Half a sys` not shown (the two 502s are the stand-in failures) |
| 11 | Past the cap, the draft says that the smaller model wrote it | `start --spend 100`. Draft a goal, then run `sent` | `The monthly cap is reached, so the smaller Haiku model wrote this draft.` shows above the draft. The `sent` line says `claude-haiku-5-5 limit=6000` | browser | ✅ auto: cap notice shown; `sent` says claude-haiku-5-5 limit=6000 |
| 12 | No budget and no key are explained | `start --spend 100 --hard-stop`, draft a goal, `stop`. Then `start --no-key`, reload the page and draft a goal | `This month's Claude budget is used up.`, then `MILES has no usable Claude API key. Check MILES_ANTHROPIC_API_KEY, then restart MILES.` | browser | ✅ auto: budget message, then API key message |
| 13 | A taken name is never overwritten, and a repeated save adds nothing | `start; save A; save A; save B; tail -n +1 "$W/app/private/systems/designed/"*; stop` | `{"file_name":"polishing-lanterns.md"} 200` twice, then `{"file_name":"polishing-lanterns-2.md"} 200`. The first file ends in `A` and the second in `B` | cli | ✅ auto: 200 polishing-lanterns.md twice, then -2.md; files end in A and B |
| 14 | The ARRO work document isn't sent, other systems are | `start; draft "polish more lanterns"; sent; stop` | `200`, then one line with `marks=['ZQharbourZQ']` and no `ZQworkZQ` | cli | ✅ auto: 200, marks=['ZQharbourZQ'] only |
| 15 | The chat finds a saved system | `start`. Draft a goal, press A, then Enter. Send `when do I polish lanterns?` in the Chat box | The canned reply's `from:` line, opened with `more` if it is cut, includes `Polishing lanterns` and shows no file name or folder | browser | ✅ auto: `from:` includes `Polishing lanterns`, no file name or folder |
| 16 | The real Claude asks, then drafts with every part | Start `npm run real-claude`. In `/chat` press Alt+D, type `I want a system for watering the three ferns every single day` and press Ctrl+Enter. If questions show, pick a suggestion for each and press Ctrl+Enter | At most 4 short questions, or none. Then a complete draft with the headings Goal, Rules and steps, When it runs, Time per week, How it fits with your systems, and Conflicts. It names at least one shape, such as schedule template or rotation, gives a rough time per week, and says how it fits the lighthouse handbook | browser | ✅ auto: real Claude: 3 questions, all headings, `Schedule template`, 10 to 14 minutes a week, fits Tides and Gears |
| 17 | The real Claude flags a conflict | With row 16's draft open, read its Conflicts section | It quotes or names the existing rule that the ferns are watered on odd days, says that daily watering clashes with it, and leaves the choice to the owner. It fails if it finds no conflict or settles it by itself | browser | ✅ auto: quoted the odd-days rule, said daily watering clashes, left the choice to the owner |
| 18 | The real Claude revises, and the chat answers from the saved system | With row 16's draft open, press Tab, type `Add a step: say good morning to the ferns first` and press Ctrl+Enter. Press A, then Enter. Send `What do I say to the ferns first?` | The new draft is complete again and has the step. The chat's reply says good morning, and its `from:` line includes the new system's name | browser | ✅ auto: complete revised draft with the step; chat said good morning and `from:` includes Daily Fern Watering |
| 19 | A draft on the owner's own documents is worth using | In your own MILES, design a system you really want. It is billed to your key. Don't copy the draft anywhere public | It reads like your own documents, is simple, and misses no conflict you know of | human | 👤 human |
| 20 | The look fits the rest of MILES | `start`. Go through goal, questions, draft and saved at 1280 x 800 and at 800 x 600 | It looks like the rest of Chat, and "Designing a system" in `docs/design.md` describes it | human | 👤 human |
| 21 | `/clear` in the chat box doesn't become a goal | `start`. Send `hello` in the Chat box and wait for the reply. Type `/clear` in the box and press Alt+D. Press Esc, then Ctrl+Enter. Then run `sent` | The goal field is empty. After Esc the box still holds `/clear` and has the focus. Ctrl+Enter empties the conversation at once, with no dialog. `sent` prints only a `chat` line, with no `questions` or `draft` line | browser | ✅ auto: goal empty, `/clear` kept and focused, conversation cleared with no dialog; only a `chat` line sent |

### Verification run
- Commit: 90da765 · Date: 2026-12-31 · Result: PASS
- ✅ 19 · ❌ 0 · 👤 2 (of which 0 were automatable rows that could not run)
- Rows 19 and 20 are `human` rows and were left for the owner
- Browser rows ran in Chrome on the built UI at `http://127.0.0.1:8775`; rows 16 to 18 used the real Claude on invented data
- No GIFs were exported

## 8. Ready to merge?

**Not yet.** The feature is approved and does what the issue asks as far as tests with a stand-in for Claude can show. It includes the latest `main`, and CI passes. What remains is to run Verify on the laptop, including rows 16 and 17, and to do the formal review in §1.1.

Suggested further changes, none of them blocking: explain a goal that is too long, and let `Alt D` start a new design after a save (§4.5).

## Cloud handoff
Issue: #220
PR: #410
Branch: feat/issue-220-design-system-chat
Base: main
Plan: plan/issue-220-design-system-chat.md
Reviewed: e6a97f369b4a6fd6fc0bc39f6abef9da8f7722f1
Needs Verify: 16, 17
