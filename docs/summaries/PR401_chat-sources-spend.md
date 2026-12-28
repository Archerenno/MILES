# PR #401: collapse the chat's sources, show spend only near the cap

Issue: [#327](https://github.com/Archerenno/MILES/issues/327). Plan: [`plan/issue-327-chat-sources-spend.md`](../../plan/issue-327-chat-sources-spend.md).

## 1. Criticality
Criticality: med
Rated: f6f2883e4bc57190788e39460dfbe825cc7f195b

- Technical risk: low. The change is confined to how the Chat screen displays data it already had. It stores nothing, sends nothing and doesn't touch how spend is counted or capped. The worst mistake would be a warning that doesn't show or a source list that won't open, and reverting the PR would fully undo either. Every behaviour has an automated test, and it was approved in one review round.
- Design decisions: med. Spend disappears from Chat for most of a normal month (§3.1), and each reply's sources are closed until opened (§3.2). Both are contained changes to a core screen that the owner will notice but won't have to rethink.
- Considered higher: high for design, because Chat is core. It doesn't apply: what Chat does, what it reads and how the cap works are unchanged.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Sources under a reply
MILES can now send the whole system document with a question, so the "from:" list under each reply could run to many lines and push the conversation out of view. A list over 48 characters is now cut at a word, with an ellipsis and an underlined "more". Clicking the line, or reaching it with Tab and pressing Enter or Space, shows the whole list with "less" at the end. Each reply opens and closes on its own, and all start closed, also after Chat is reopened. Opening one scrolls it into view, because the newest reply's list would otherwise open below the visible part. This lives in the new `ChatSources.tsx`.

### 2.2 Spend near the cap
The spend figures and bar used to show all month, although they matter only when the cap is close. Now nothing shows until 80% of the cap. From there the orange line and its bar appear, followed by a muted "updated 07:12". The three messages (close to the cap, shorter replies, paused until next month) are unchanged. The time is when this screen last received the figure: on opening Chat, and again with each reply or retry. There is no polling. The display is in `ChatSpend.tsx`; `Chat.tsx` keeps the time beside the figure.

### 2.3 Compared with the plan
Built as planned, with no divergence. The issue's "and a screen reader" was skipped, as `CLAUDE.md` rule 10 requires.

## 3. Design decisions

### 3.1 Spend is hidden until it matters
Component: the Chat heading, a visible but secondary part of a core screen. Before, the month's spend was always there. After, a blank space means "below 80%", and no other screen shows the figure. If the first status read fails, there is no spend line either, but "Couldn't check MILES's status." shows. Chosen by the issue, which leaves a spend page out of scope.

### 3.2 Sources are one line until opened
Component: every reply in Chat, a core screen. Before, every heading was listed in full. After, seeing them all takes one key press or click. Chosen by the issue. The planner filled in the details as `ASSUMED:`: 48 characters at most, so that it fits one line at 800 px, and no toggle on a list that already fits.

### 3.3 The time uses the 24-hour clock and has no date
The issue's example was "7:12 am". The planner assumed "07:12", like every other time in MILES, and no date, because Chat reads the figure again each time it opens. A Chat left open overnight therefore shows yesterday's time without saying so.

## 4. Technical notes

- **The time can lag behind the newest reply.** A reply that finished while Chat was closed can appear through a background re-read, which carries no spend figure. The old figure and time then stay until the next send, retry or reopening. The time is still truthful about the figure beside it. This gap existed before and is in `docs/TODO.md`.
- **Late answers don't win.** If the status read made on opening arrives after a reply has brought a newer figure, it is ignored, time included. Otherwise the owner could see spend go backwards.
- **The cut is made in code, with CSS as a backstop.** Code decides whether anything is hidden, so "more" appears only when there is more to see. CSS keeps the closed list on one line in a narrow window.
- **A long list adds a Tab stop.** From the text box, Shift+Tab reaches the newest reply's list before older replies and "clear chat".

## 5. What to check before merging

- **The closed line may say little.** Each heading carries its full path, so with a long document title the 48 characters can be mostly that title. With the invented document it reads "from: The lighthouse keeper's handbook (invented), The…". Decide whether that is useful enough with the real document's title.
- **A very long open list can jump to its end.** The thorough review opened a 120-heading list from the bottom of the chat, then made the window 10 px shorter, and the view scrolled from the top of the list to its end. From the code, a question arriving would do the same. Nothing is lost and scrolling back fixes it. It is in `docs/TODO.md`.
- **The manual rows haven't been run.** The screenshots cover only the closed and open list at 80% spend, 800 x 600.
- **`npm run check` exits 1 in the cloud session** on two iCloud calendar tests, `test_without_the_stand_in_the_suite_guard_stops_the_real_client` and `test_configured_icloud_is_pulled_by_the_real_provider`. They also fail there on unmodified main, because the session's proxy intercepts the connection. Everything else passes (4875 Python tests, 1225 frontend tests, lint, build), and the reviewer reports CI's backend and frontend checks green on f6f2883. A run on the laptop would confirm it.

## 6. Docs updated

- `docs/architecture.md`: when the spend line shows, and that it carries a time.
- `docs/TODO.md`: the closed list in the whole-document note, the title problem from §5 in the note on Chat's look, the time in the missed-reply note, and the jump of a very long open list.
- `docs/design.md`: the look of the closed list and the spend line (changed with the code, as the issue asks).
- `docs/TESTING_AND_EVALUATION.md`: rows S2, S22 and N1 to N3 in §51 (changed with the code).

## 7. Manual testing for this branch

Setup: run `npm run build`, start the command in the row (plain `npm run fake-claude` if it names none), and open `http://127.0.0.1:8765/chat`. Start afresh for each row and stop it with Ctrl+C. To use the UI dev server at `http://localhost:5173/chat` instead, add `--port 8775` to the command (`npm run fake-claude -- --port 8775` if it has no options). "Send" means type it in the text box and press Ctrl+Enter. Row names match §51 of `docs/TESTING_AND_EVALUATION.md`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| S2 | Ctrl+Enter sends; the reply is marked advisory, with its sources cut | Type `what gear am I in?` and press Ctrl+Enter | The box empties. A `you` row with the time appears, then a `miles` row with `advisory` beside the name, the canned reply and a `from:` line naming the handbook, cut with `…` and ending in `more`. The focus stays in the box. The advisory label's description reads `Reasoned from your rules text, not checked by the rules engine.` | browser | ✅ auto: box emptied and kept focus, advisory description as written, `from:` cut with `…` and `more`, 0 console errors (UI dev server, gif 401-rowS2-send-advisory.gif) |
| S19 | The heading, spend line and clear button share a row | `npm run fake-claude -- --spend 80`. Send `hello`. Look at the top of the card with the window at 1280 x 800, then at 800 x 600 | At both sizes `Chat`, the orange spend line with its bar, and `clear chat` are in one row in that order, with the button at the far right. Nothing overlaps or is cut off; the spend text may wrap onto more lines | browser | ✅ auto: one row at both sizes, `clear chat` far right, no overlap; text wraps to two lines at 800 wide. The Chrome window would not resize, so measured in frames with 1280 x 800 and 800 x 600 viewports (gif 401-rowS19-heading-row.gif) |
| S22 | A long source list opens and closes by keyboard | Send `one`, then `two`. Look at both `from:` lines. Press Shift+Tab once and press Enter, then press Space | Each reply's list takes one line, ending `The…` and `more`. Enter opens the newer one only: every heading shows, through `Ferns`, in view, with `less` and the green outline. Space closes it again. The older one stays closed throughout | browser | ✅ auto: Enter opened only the newer list, all headings through `Ferns` in view with `less` (at the right of the first line) and green outline; Space closed it (gif 401-rowS22-sources-keyboard.gif) |
| N1 | No spend line below 80% of the cap | `npm run fake-claude -- --spend 14`. Send `hello` | Nothing about spend shows: no figures, bar or time, before or after the reply. No notice above the text box | browser | ✅ auto: no figures, bar, time or notice before or after the reply at 14% (gif 401-rowN1-no-spend-below-80.gif) |
| N2 | The warning from 80%, with when it was read | `npm run fake-claude -- --spend 80`. Note the time shown, wait for the minute to change and send `hello` | To the right of `Chat`: `NZ$24.00 of NZ$30 this month (estimated). Close to the cap: 80% used.` in orange, then a muted `updated` and the time Chat was opened, over a thin bar. The meter is named `Claude spend this month` with the value 80. The time stays until the reply arrives, then reads that minute | browser | ✅ auto: text as written, meter `Claude spend this month` value 80; time stayed 20:02 while sending and read 20:03 with the reply (gif 401-rowN2-warning-80.gif) |
| N3 | The cap, then the hard stop | `npm run fake-claude -- --spend 100`, then again with `--hard-stop` added | Orange with a muted `updated` time, over a full bar: first `Cap reached: replies are shorter.`, then `Cap reached: MILES is paused until next month.` | browser | ✅ auto: `Cap reached: replies are shorter.` then `…paused until next month.`, orange, muted `updated` time, full bar (gif 401-rowN3-cap-and-hard-stop.gif) |
| N8 | The automated cases pass | From the worktree root: `npm --prefix frontend test -- Chat` and `uv run pytest -q tests/test_api_chat.py tests/test_fake_claude_server.py` | Both end with everything passed and nothing failed | cli | ✅ auto: frontend 277 passed (4 files); pytest 129 passed, 1 deprecation warning |

### Verification run
- Commit: f07046d · Date: 2026-12-28 · Result: PASS
- ✅ 7 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- Browser rows ran on the UI dev server (`localhost:5173`, fake Claude on 8775), because port 8765 was already in use.

## 8. Recommendation

Ready to merge once the table in §7 has been run on the laptop. Suggested further changes: none required. If the closed source line proves unhelpful (§5), leaving the document's title out of it would be a small follow-up.

## Cloud handoff
Issue: #327
PR: #401
Branch: feat/issue-327-chat-sources-spend
Base: main
Plan: plan/issue-327-chat-sources-spend.md
Reviewed: 3b911b2ba6eb94a26961db14d067406af02612f9
Needs Verify: none
