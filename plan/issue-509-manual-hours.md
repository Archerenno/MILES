# Add or correct work time and off-task time by hand (#509)

## Source
Issue #509. Builds on the focus timer and productive hours (ML-38, see "Focus timer (ML-38)" in `docs/architecture.md`) and on minutes lost with a lapse (#434, landed). #440 has not landed, so the buttons go on the Hours page.

## Acceptance criteria
From the issue, word for word:

1. With the timer idle, adding 90 minutes raises today and the week by 90 minutes.
2. Adding 90 minutes with 20 off task gives 70 on task and 20 off task.
3. Correcting a finished block's end or off-task minutes updates every total and the history.
4. Overlapping, future and too-much-off-task entries are refused and change nothing.
5. All of it works by keyboard alone.
6. `npm run check` passes.

From "In scope", also binding:

7. Added and corrected blocks are marked as entered by hand.
8. Off-task minutes typed as a number are placed at the end of the block.
9. Off-task time already logged by a pause or a lapse with minutes lost is never counted twice.
10. An added block is recorded like a stopped one.
11. A refusal says why and keeps what was typed.
12. A block that crosses midnight is split between the two days.

## Approach
- **Storage.** An added block is an ordinary `work_run` (`end_kind` `stopped`) with its off-task time as `work_pause` rows, so `read_hours` needs no change. A new nullable `work_run.by_hand_at` marks it. A new column needs only `ADD COLUMN`; a new `end_kind` would rebuild the table and its hand-written index.
- **Service** `miles/timer/manual.py`: recent blocks, add, correct. Takes the timer's write lock before reading, as the timer's actions do, so an overlap check can't race a start.
- **Off-task number** is the block's whole off-task time: logged lapses inside it (outside need pauses) count toward it, and only the rest becomes pauses, filled backwards from the end into free time.
- **Correction** sends only what changed, so untouched times keep their seconds. Need pauses are clipped to the new range. With the number untouched, the block keeps its own off-task pause time (clipped, and topped up at the end if the new range cut some off), so moving a block doesn't lose it.
- **History.** The `work_run` entry is updated in place, in the same transaction as the run (`miles/activity/corrections.py`). A second entry would leave the old length showing. This is the second allowed update of the history, and the append-only guard test names exactly it. A missing entry is added.
- **API** in `api/hours.py`: `GET` and `POST /api/hours/blocks`, `POST /api/hours/blocks/{id}`. Refusals are 422 with a fixed message.
- **UI** `frontend/src/timer/ManualWork.tsx`, mounted by the shell so both palette actions work from any screen; buttons on the Hours page; `Alt A` adds.

- **Docs.** The issue asks for `docs/architecture.md` and the manual tests to be updated, so they are part of this build: the rows are in `docs/manual-tests/manual-hours.md`.

## Assumptions
- ASSUMED: added and corrected blocks are marked as entered by hand, so they can be told apart from timed ones (from the issue). The mark is stored, not shown on the totals; the block picker shows it.
- ASSUMED: off-task minutes typed as a number are placed at the end of the block, because their real times aren't known (from the issue).
- ASSUMED: off-task time already logged by a pause or a lapse with minutes lost is never counted twice (from the issue). A lapse logged after the block was entered is a new fact and counts where it is logged.
- ASSUMED: in a correction, an untouched off-task number keeps the block's own off-task time even if the new times cut through it (because the dialog shows that number, and saving it should give it).
- ASSUMED: an off-task number below the lapse time logged inside a block is refused in a correction (because a lapse can't be edited, so the number couldn't take effect). When adding, the lapse time counts and nothing more is added.
- ASSUMED: a block is at most 24 hours, and no day before 2000 (because longer or older is a typing error).
- ASSUMED: "recent" means the 20 finished blocks that ended last.
- ASSUMED: the open run, flagged or not, occupies everything from its start, so a block that reaches into it is refused.
- ASSUMED: only adding has a shortcut (`Alt A`); correcting is rare and is in the palette.
