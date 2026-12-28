# Issue #327: collapse the chat's sources, show spend only near the cap

## Source
GitHub issue #327 (depends on #325). Look: "Chat" in [`docs/design.md`](../docs/design.md).

## Acceptance criteria
From the issue, word for word:

- **Sources:** under a reply, show only the first few words of the sources on one line, cut off with an ellipsis. A toggle opens the full list and closes it again. It's closed by default for every reply, and works with the keyboard and a screen reader.
- **Spend:** show the spend line and its meter only from 80% of the monthly cap, which is any budget state other than `normal`. Below that, show nothing in its place.
- **Updated time:** when the spend line shows, add when the figure was last read, e.g. "updated 7:12 am". Today it's read when Chat opens and after each reply. Don't add polling.
- A reply with many sources takes one line for them until it's opened. Opening one reply's sources leaves the others closed.
- At 79% no spend line is shown, and at 80%, at the cap and past it, it is, with the updated time. The time changes after a reply.
- The notice that MILES is paused at the hard stop still shows.
- `docs/design.md` and the manual test rows match, and the PR has a screenshot of both states of the sources.
- `npm run check` passes.

The words "and a screen reader" are skipped: CLAUDE.md hard rule 10 (no accessibility work) overrides them. The keyboard part stands.

Out of scope: what the chat reads, how spend is worked out, and a spend page.

## Approach
- `frontend/src/sections/ChatSources.tsx` (new): the sources line. The list is cut in code at a word boundary, so the toggle only appears when something is hidden and tests can check the cut. A new file keeps the diff in `Chat.tsx` small.
- Opening scrolls the list into view, since the newest reply's list would otherwise open below the fold.
- `ChatSpend.tsx`: renders nothing while the state is `normal`, and adds the time.
- `Chat.tsx`: keeps the time of each budget read beside the figure.
- `docs/design.md` and the Chat rows of `docs/TESTING_AND_EVALUATION.md` change on this branch, because the issue asks for it.

## Assumptions
- ASSUMED: "first few words" is at most 48 characters of the list, cut at a word boundary (because it stays on one line at 800 px).
- ASSUMED: a list that fits in that has no toggle (because there is nothing more to open).
- ASSUMED: the time is written like every other time in MILES, "updated 07:12", not "7:12 am" (because the issue gives "7:12 am" as an example and the app uses the 24-hour clock).
- ASSUMED: the time has no date (because Chat reads the figure afresh each time it opens).
- ASSUMED: a reply picked up by the re-read of a waiting message leaves the figure and its time as they were (because that read carries no budget, and the time still says truthfully when the figure was read).
