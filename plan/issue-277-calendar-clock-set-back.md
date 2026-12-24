# Calendar pulls after the clock is set back

## Source
Issue #277. Current behaviour: `docs/TODO.md`, "Owner to confirm two scheduler choices" (PR #266).

## Acceptance criteria
- A source whose stored success and attempt times are both in the future is due.
- If only one of them is in the future, the other still applies as it does now.
- The one-hour and 15-minute limits don't change for times in the past.
- A refused sign-in still stops automatic pulls.
- The `docs/TODO.md` entry is updated.

## Approach
- `miles/calendar/due.py`: a time holds a pull back only if its age is from zero up to its limit, so a future one counts as absent.
- `miles/calendar/service.py`: `pull_due` takes the later of the stored and in-memory attempts. Drop future ones before that, or a future stored time would hide a past in-memory one and the source would be pulled every minute.
- Read the clock after the attempt times, so a run that begins during the check doesn't look like it's in the future.
- Tests go through `pull_due` with the fake clock and provider. `docs/TODO.md` keeps only the refused-password half of the entry.

## Assumptions
- ASSUMED: any time later than now counts as future, with no tolerance (because the issue asks for that, and a small step back costs one extra pull, which rewrites the times).
- ASSUMED: the in-memory attempt time follows the same rule as the stored ones (because a restart must not be needed to recover).
