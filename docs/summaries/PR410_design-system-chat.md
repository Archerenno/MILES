# PR #410: design a system in chat

Issue #220 (epic ML-42). Plan: `plan/issue-220-design-system-chat.md`. Five review rounds; the last approved the code described here (§2.7).

## 1. Criticality
Criticality: high
Rated: b781f426416139b5ff984802f4158eafc6d6f68f

- Technical risk: med. The change spans the AI service, the prompt builder, the private-file writer and Chat, needed more than one review round, and two acceptance criteria rest on how the real Claude behaves, which no automated test covers. If it's wrong, the owner could get a poor draft, a missed conflict or a failed save. Reverting the PR puts that right: it only adds new files in one folder, never changes an existing one, and has no database change. Approved systems stay as plain text files.
- Design decisions: high. MILES can create a system for the first time (§3.1), which the issue calls most of what the owner wants it for. Claude writes the draft and looks for the conflicts, and the owner decides (§3.2).
- Considered higher: high on the technical axis. It doesn't apply: real data is written, but only as new plain-text files that never replace one, and the extra personal text sent to Claude (§3.3) goes to the service that chat already uses, within the monthly budget rules. No critical criterion is met.
- Criteria resting only on testing-table rows: 16, 17

### 1.1 Formal review checklist

- **Saving never overwrites.** `save_design` in `src/miles/ai/design.py` and `create_bytes_atomic` in `src/miles/privatefiles.py`. The older `write_bytes_atomic` in the same file, which the importers use, was split up to share code, so check that it still behaves the same.
- **What is sent to Claude.** `_other_systems` in `src/miles/ai/design.py`: the work document is recognised only by the word `arro` in its file name (§3.3).
- **A message is never taken for a design, or the reverse.** `designGoal` and `send` in `frontend/src/sections/Chat.tsx`.
- **Typing never approves a draft.** The focus effect in `frontend/src/chat/DesignSystem.tsx`: `A` saves and `D` discards while a draft has the focus, so a draft must not take the focus from the chat box (row 23).
- **Confirm the design decisions:** conflicts are found by AI, not by code (§3.2); a design is an entry in the conversation but isn't stored with it (§3.4); Haiku asks the questions (§3.5).
- **Rows to run yourself:** 16 to 18 (real Claude, invented data), 19 (your own documents) and 20 (the look).

### 1.2 How it works now

You can turn a goal into a complete written system in the chat.

1. You type `/design` and what the system is for. It appears as an entry in the conversation.
2. MILES reads your active system and the related parts of your other systems, then asks up to four short questions with suggested answers. You can skip them.
3. It writes a full draft: goal, rules, when it runs, weekly time, fit with your other systems, and any existing rule it clashes with.
4. You ask for changes in plain words. Each gives a whole new draft.
5. One key saves it as a new document, one throws it away. No existing document is changed.
6. From then on, chat can answer questions about the new system, and later designs take it into account.

You can keep chatting beside a design. MILES doesn't run, remind you of or enforce the new system yet, and the conflict check is the AI's reading, not an exact check.

You could adjust: how many questions it asks, which model asks them, how much of your documents it reads, how long a draft may be, what it must contain, and whether unfinished designs are kept.

## 2. What was built

### 2.1 Starting a design without starting one by accident
A normal question must never turn into a design. So a design starts only from a command, `/design` followed by the goal, sent in the chat box like any message. Anything else, such as "design a system for lamps" or `/designer`, is an ordinary message. `/design` alone goes back to the design under way, or asks for a goal if there is none.

A command that can't be carried out stays in the box with the reason above it: no goal, a goal over 4,000 characters, or a design already under way, because answers and drafts are never replaced. A design that was saved, or that failed before its first questions or draft, doesn't block a new one. Like messages, `/design` needs a Claude key. The command is read in `frontend/src/sections/Chat.tsx` and the design is kept in `frontend/src/chat/design.ts`.

### 2.2 The design in the conversation
The design is one entry among the messages, showing the command as typed and, below it, the current step (`frontend/src/chat/DesignSystem.tsx`). Its place follows when it last changed, so a new draft moves it to the bottom. It takes the focus when the command is sent, so the keys act on it: `Ctrl Enter` moves on, `A` approves, `D` discards and `Esc` goes to the chat box. If the focus is in the chat box when a draft arrives, it stays there, so a letter being typed can't approve or discard the draft.

`/clear` keeps a design under way, which may hold a paid draft, and removes only the line about a saved one.

### 2.3 Questions before the draft
A draft made from one sentence would guess at things only the owner knows, such as how strict to be. MILES asks up to four questions, each with suggestions to pick and a field for the owner's own words. "Skip the questions" goes straight to a draft, and so does a goal that needs no questions. If the questions fail, the entry offers "Try again" and "Draft without questions".

### 2.4 The draft and its changes
The draft has fixed headings, so that nothing the issue asks for is left out, and names the known rule shapes it uses, so that it can become a structured system later (#41). It is shown as plain text. A requested change sends the current draft back and gets a complete new one. A reply that was cut off or refused is shown as a failure, never as a shorter system, and the earlier draft stays. The instructions to Claude are in `src/miles/ai/context.py` and the logic in `src/miles/ai/design.py`.

### 2.5 Saving, and asking about it afterwards
Approval writes exactly the text on screen to a new file in `systems/designed/` under the private folder, named after the draft's title. If the name is taken, the new file gets a number. Approving the same text twice gives one file. Chat's search of the owner's files includes that folder, so a saved system can be asked about at once (`src/miles/ai/files.py`).

### 2.6 Compared with the plan
The plan first had a separate screen opened by a button or `Alt D`. The owner asked for the chat command on 2026-12-31, and the plan now says so. The rest was built as planned, with two additions from review: Claude is told when the list of the other systems' headings had to be cut, so that the draft says its conflict check was incomplete; and the spend line in Chat is read again after each paid step, because designs use the same budget.

### 2.7 The review rounds
- **Round 1** declined it for four faults, all fixed with tests: a typed answer that began like a suggestion lost its start; skipped answers were still sent with the first change; a cut list of headings was not mentioned; and discarding during a save still wrote the file.
- **Round 2** declined it with no fault in the feature: the branch conflicted with `main` and CI hadn't run.
- **Rounds 3 and 4** approved 04d72f4, then e6a97f3 after another merge of `main`.
- **The switch to `/design`** followed (0941786), then more merges of `main`.
- **Round 5** approved b781f42. CI, backend and frontend, passes on it.

## 3. Design decisions

### 3.1 MILES can create systems (asked for by the issue)
Component: Chat, which is core. Before, MILES could only answer from documents the owner wrote alone. Now it writes a new one with them. The result is a written document, not a set of rules that code can run.

### 3.2 The AI drafts and finds conflicts, the owner decides (asked for by the issue)
Component: the owner's systems, the core of the product. Claude lists the existing rules it thinks the draft contradicts, and is told never to settle a conflict itself. This isn't an exact check: Claude can miss one, and it sees only part of the documents. The planner chose to check only against what is sent (`ASSUMED:`), because the issue says to send only what the goal needs. The alternative, sending everything, costs more and shares more.

### 3.3 Designing reads more of the owner's documents
Component: what leaves the computer. A design sends the active system document as chat does, the headings of the other system documents, and up to 24,000 characters of their text (6,000 past the monthly cap). Notes, lists, goals and tickets are not sent. The issue asked for the work document to be left out; the planner chose to recognise it by the word `arro` in its file name (`ASSUMED:`), so renaming it without that word would send it.

### 3.4 A design is an entry in the conversation, started by a command (chosen by the owner)
Component: Chat. Before the owner's change, a design replaced the chat with its own screen. Now it sits among the messages and the owner can chat beside it, one design at a time. The cost is that nothing on screen offers it: there is no button, shortcut or palette entry, so the command has to be known.

The goal, questions and drafts are still not stored as chat messages (`ASSUMED:` by the planner). An unfinished design is kept only while MILES is open: it survives switching sections but not a reload. The alternative was to store drafts, which nothing asked for and which would keep more personal text.

### 3.5 Limits and models (`ASSUMED:` by the planner, except Sonnet for drafts)
Haiku asks the questions, at most four. Sonnet writes the drafts, as the issue asks. Past the monthly cap Haiku writes them too, and the entry says so.

## 4. Technical notes

### 4.1 Longer replies
A full system is much longer than a chat reply, so drafts have their own limit: 8,000 output tokens, or 6,000 past the cap. Any call allowed more than 2,000 waits up to 240 seconds instead of 60. If 8,000 is still too few, the owner sees that the reply was cut off and has paid for it.

### 4.2 Chat waits for a draft
Claude calls run one at a time. A chat message sent while a draft is being written waits until it is done, up to 240 seconds.

### 4.3 How a save avoids overwriting
The finished text goes to a temporary file, which is then hard-linked to its name. Linking fails if the name exists, while a rename could replace the file on some systems. The cost is that a disk without hard links, such as an exFAT one, can't be saved to. The owner then sees that the system couldn't be saved, and nothing is written.

### 4.4 No database change, no new dependency
The page holds the design and sends it with each request. The server stores only the usual cost row for each Claude call, with no text in it.

### 4.5 Known gaps
All were left by the reviewers as not blocking, and were checked against the current code. They are in `docs/TODO.md` under "Design a system (ML-42)". Two older gaps are gone: a goal that is too long now says so, and a new design can start straight after a save.

- If a draft arrives while the focus is in the chat box and a newer message sits below the design, the conversation scrolls to the draft's end, not its start. This was read from the code, not reproduced.
- A suggested answer can still be changed while the draft is being written. That draft ignores the change, but a later revision uses it.
- If no part of the other systems matches the goal and they are too long to send whole, parts are sent in document order, possibly unrelated ones.
- A draft from Claude that holds a broken character (half a surrogate pair) is lost with only "Something went wrong. Try again." Very unlikely.
- A work document named `ARRO.work.md` wouldn't be recognised and would be sent. `arro-work-system.md` is recognised.
- One style rule for the chat heading is left over from the removed button and has no effect.
- The scope of #146 still describes this PR's old screen and `Alt D`. It needs updating before #146 is built.

### 4.6 One slow test run
In one full local run, `test_a_thousand_files_are_searched_quickly` took 5.6 seconds against its limit of 5. This PR adds one fixed folder check to each search and nothing per file. Alone, the test takes 0.37 to 0.55 seconds on this branch and 0.46 to 0.66 on `main`. The cause wasn't established; load on the machine is likely. The limit wasn't loosened.

## 5. Check before merging

1. **Verify hasn't run on this code.** All browser and cli rows in §7 are pending.
2. **The real Claude needs another run.** Rows 16 to 18 passed on the old screen. The instructions to Claude haven't changed since, but the way a design is started and shown has.
3. **The name of your work document** must contain `arro` as a separate word, such as `arro-work-system.md`, or it will be sent (§3.3).

## 6. Docs updated

- `docs/architecture.md`: a "System design" part, a row in "Where code goes", the longer timeout and output limit, and the folder of designed systems among the files chat reads.
- `docs/design.md`: the look of a design in the conversation, as a proposal.
- `docs/conventions/backend.md` and `frontend.md`: designs go through `miles.ai.design`; a chat command can take text after it.
- `docs/manual-tests/design-system-chat.md` (new) and §73 of `docs/TESTING_AND_EVALUATION.md`: the rows of §7 and the script they use. Rows 22 to 25 are new in this update, and some steps are more exact.
- `docs/manual-tests/chat-other-files.md`: row 16 names the new folder.
- `docs/TODO.md`: the gaps of §4, what the owner should try and confirm, and two older entries corrected.
- `README.md`: the feature, and what a design sends to Claude.

## 7. Manual testing for this branch

The setup, the `start`, `stop`, `save`, `draft`, `sent` and `saved` commands, and what "send" and "draft a goal" mean are in [`docs/manual-tests/design-system-chat.md`](../manual-tests/design-system-chat.md). Rows 16 to 18 use one run of `npm run real-claude`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The whole flow by keyboard alone | `start`. In the Chat box type `/design polish more lanterns` and press Ctrl+Enter. Type `Strict, but not on Sundays`, press Tab, then Space. Press Ctrl+Enter. When the draft shows, press Tab, type `halve the time a day` and press Ctrl+Enter. When the new draft shows, press A. Then run `saved` and `sent` | The design shows in the conversation. The focus goes to `Your own answer` under `How strict should it be?`, which keeps every letter typed. Space picks a suggestion of the second question. The first draft says `20 minutes.` under `## Time per week` and the second `10 minutes.`, and each takes the focus. A gives `Saved to your designed systems as polishing-lanterns.md. You can ask MILES about it here.` and the focus is back in the Chat box. `saved` prints only that name. `sent` prints one `questions claude-haiku-5-5` line, then two `draft claude-sonnet-5-5 limit=8000` lines with `answers=True`, the last with `change=True` | browser | pending |
| 2 | The questions can be skipped | `start`. Send `/design polish more lanterns`, type `Strict` as the first answer, then activate `skip the questions`. Then run `sent` | A draft starting `# Polishing lanterns` shows. The last `sent` line is a `draft` with `answers=False` | browser | pending |
| 3 | A goal with nothing to ask | `start`. Send `/design nothing to ask about lanterns` | The draft shows with no questions before it | browser | pending |
| 4 | Discarding writes nothing | `start`. Draft a goal and press D. Run `saved` | The design leaves the conversation, the focus is in the empty Chat box, and `saved` prints `nothing saved` | browser | pending |
| 5 | `A` and `D` are letters while typing | `start`. Draft a goal, press Tab and type `add a day`. Run `saved` | `What should change?` holds `add a day`, the draft still shows, and `saved` prints `nothing saved` | browser | pending |
| 6 | The draft is plain text | `start`. Draft a goal | The draft shows `**one**` and `## Goal` exactly like that, with nothing bold and no real headings | browser | pending |
| 7 | A design is kept through Esc and other sections, but not a reload | `start --delay 8`. Send `/design polish more lanterns`, press Esc at once, click `home`, wait 10 seconds, click `chat` and send `/design`. Then reload and send `/design` | `MILES is reading your systems…` shows first. `/design` moves the focus to the finished questions. After the reload the design is gone, and `/design` stays in the box with `Say what the system is for, such as: /design a weekly review` | browser | pending |
| 8 | An ordinary message never starts a design | `start`. Send `design a system for polishing lanterns`, wait for the reply, then send `/designer lamps` | Each shows as a `you` row with the canned reply, and no design starts | browser | pending |
| 9 | Chatting beside a design, and one design at a time | `start`. Draft a goal. Send `hello` and wait for the reply. Send `/design trim the wicks`, then `/design` | `hello` gets the canned reply below the draft. The second design is refused with `A design is already under way. Type /design to go to it, then save or discard it.` and stays in the box. `/design` puts the focus on the draft, scrolled to its start | browser | pending |
| 10 | A cut-off or refused reply shows nothing of it | `start`. Send `/design nothing to ask, please cut lanterns`. Discard it, then send `/design nothing to ask, please refuse lanterns` | First `The reply was cut off, so none of it is shown. Ask for something shorter.`, then `Claude refused the request.`, both in orange below the goal, with the buttons `try again` and `draft without questions`. `Half a sys` never shows | browser | pending |
| 11 | Past the cap, the draft says that the smaller model wrote it | `start --spend 100`. Draft a goal, then run `sent` | `The monthly cap is reached, so the smaller Haiku model wrote this draft.` shows above the draft. The `sent` line says `claude-haiku-5-5 limit=6000` | browser | pending |
| 12 | No budget and no key are explained | `start --spend 100 --hard-stop`, send `/design polish more lanterns`, `stop`. Then `start --no-key`, reload the page, type the same and press Ctrl+Enter | `This month's Claude budget is used up.` Then, above the Chat box, a notice starting `MILES has no Claude key, so it can't send messages.` The command stays in the box, `send` is off and no design starts | browser | pending |
| 13 | A taken name is never overwritten, and a repeated save adds nothing | `start; save A; save A; save B; tail -n +1 "$W/app/private/systems/designed/"*; stop` | `{"file_name":"polishing-lanterns.md"} 200` twice, then `{"file_name":"polishing-lanterns-2.md"} 200`. The first file ends in `A` and the second in `B` | cli | pending |
| 14 | The ARRO work document isn't sent, other systems are | `start; draft "polish more lanterns"; sent; stop` | `200`, then one line with `marks=['ZQharbourZQ']` and no `ZQworkZQ` | cli | pending |
| 15 | The chat finds a saved system | `start`. Draft a goal and press A. Send `when do I polish lanterns?` in the Chat box | The canned reply's `from:` line, opened with `more` if it is cut, includes `Polishing lanterns` and shows no file name or folder | browser | pending |
| 16 | The real Claude asks, then drafts with every part | Start `npm run real-claude`. In `/chat` send `/design I want a system for watering the three ferns every single day`. If questions show, pick a suggestion for each and press Ctrl+Enter | At most 4 short questions, or none. Then a complete draft with the headings Goal, Rules and steps, When it runs, Time per week, How it fits with your systems, and Conflicts. It names at least one shape, such as schedule template or rotation, gives a rough time per week, and says how it fits the lighthouse handbook | browser | pending |
| 17 | The real Claude flags a conflict | With row 16's draft open, read its Conflicts section | It quotes or names the existing rule that the ferns are watered on odd days, says that daily watering clashes with it, and leaves the choice to the owner. It fails if it finds no conflict or settles it by itself | browser | pending |
| 18 | The real Claude revises, and the chat answers from the saved system | With row 16's draft open, press Tab, type `Add a step: say good morning to the ferns first` and press Ctrl+Enter. Press A. Send `What do I say to the ferns first?` | The new draft is complete again and has the step. The chat's reply says good morning, and its `from:` line includes the new system's name | browser | pending |
| 19 | A draft on the owner's own documents is worth using | In your own MILES, design a system you really want. It is billed to your key. Don't copy the draft anywhere public | It reads like your own documents, is simple, and misses no conflict you know of | human | 👤 human |
| 20 | The look fits the rest of MILES | `start`. Go through the questions, draft and saved line at 1280 x 800 and at 800 x 600 | It looks like the rest of Chat, and "Designing a system" in `docs/design.md` describes it | human | 👤 human |
| 21 | `/clear` keeps a design under way | `start`. Draft a goal, press Esc, send `hello` and wait for the reply, then send `/clear`. Send `/design`, press A, then send `/clear` | The first `/clear` removes the messages and keeps the draft. The second also removes the saved line | browser | pending |
| 22 | A goal that is too long is refused and kept | `start`. In the browser console run `copy('/design ' + 'x'.repeat(4001))`. Paste into the Chat box and press Ctrl+Enter. Run `sent`. Then press Backspace once and press Ctrl+Enter | First `The goal is too long. Keep it under 4,000 characters.` in orange, with the text still in the box, no design, and nothing from `sent`. With one letter less, the design starts and the questions show | browser | pending |
| 23 | A draft that arrives while the focus is in the chat box doesn't take it | `start --delay 8`. Draft a goal and press Esc at once. Type `hello` in the Chat box. When the draft shows, about 16 seconds after the start of the design, type `dad` without clicking anywhere. Then run `saved` | The draft shows and stays. The focus is still in the Chat box, which holds `hellodad`. `saved` prints `nothing saved` | browser | pending |
| 24 | `/design` with no design asks for a goal, and a new design can follow a save | `start`. Send `/design`. Draft a goal and press A. Send `/design` again, then `/design polish more lanterns` | Both times `/design` alone stays in the box, with `Say what the system is for, such as: /design a weekly review` in orange. The last command starts a design straight away: its questions replace the saved line | browser | pending |
| 25 | A design that fails to start can be tried again | `start`. Send `/design please fail, then polish lanterns`. When the error shows, press Ctrl+Enter | First `Claude couldn't be reached. Check your internet connection.` in orange below the goal. Ctrl+Enter asks again and the questions show | browser | pending |

### Verification run
- Skipped (--skip-verify: cloud run; Verify runs later on the laptop)
- History only: a run on 2026-12-31 passed on 90da765, before the switch to `/design`. It tested the old screen and doesn't cover this code.

## 8. Ready to merge?

**Not yet.** The code is approved, includes `main` as of b781f42, and passes CI. What remains is to run Verify on the laptop, including rows 16 and 17, and to do the formal review in §1.1.

No further changes are suggested before merging. The gaps in §4.5 can wait.

## Cloud handoff
Issue: #220
PR: #410
Branch: feat/issue-220-design-system-chat
Base: main
Plan: plan/issue-220-design-system-chat.md
Reviewed: b781f426416139b5ff984802f4158eafc6d6f68f
Needs Verify: 16, 17
