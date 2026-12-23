# The lapse log (#233, T11 of epic #68)

## Source

Issue #233. `plan/epics/issue-68-activity-history/scope.md` §2.6, §2.7, §3.5 (lapse route), §3.7, §4, hazards 18, 28, 29, 38, 39 and assumptions 14, 24 to 28, 32, 35. `docs/design.md`. The route is on `main` (#227), and so is the choice list (#231).

## Acceptance criteria

- Tab to the button, Enter, a digit, Enter sends one request with only the cause.
- An earlier day, with and without a time, and a note are sent in the body when given.
- Enter with no cause sends nothing. `Esc` and Cancel send nothing and return focus to the button.
- A failed save keeps the dialog, the chosen cause and the typed note, and shows the fixed error.
- Nothing about the entry is written to the console.

Delivered with them:

- A "Log a lapse" button in the shell header, after the section links.
- A modal dialog on the native `<dialog>` element, with a label. In tab order: the six causes (`1` to `6` pick while focus isn't in a text field), a native date input (today by default), a native time input (empty), a single-line note field, Save and Cancel.
- A digit only picks; Enter saves; nothing is saved without a cause.
- On success the dialog closes, focus returns to the button and a mounted `role="status"` region says the lapse was logged.
- `docs/design.md`, a manual test and `docs/TODO.md`.

Added:

- One Save sends one request, also on a double or held Enter.
- A digit pressed in the dialog reaches no listener on the page, such as the reason prompt's (#232).

## Approach

- `frontend/src/api/lapses.ts`: `logLapse` over `apiWrite`. Its own file, so that #232 can't collide with it.
- `frontend/src/activity/LapseLog.tsx`: the button, the status line and the dialog. The dialog mounts only while open, so each opening starts empty. `Shell.tsx` only renders it.
- A save that ends after the dialog was closed is reported in the header's status line, so MILES never reopens the dialog.
- `frontend/src/styles.css`: dialog and field styles; the outlined `.button` is already there. #154 and #196 haven't merged.
- Tests in `LapseLog.test.tsx`, with a small `showModal` stand-in, because jsdom has none.

## Assumptions

- ASSUMED: the manual test is `docs/manual-tests/activity-lapse-log.md`, not section 26 (because section 26 is now another feature's, and newer features have a file each).
- ASSUMED: the date field takes 2000-01-01 to today, so the browser refuses a mistyped year or a future day (because an entry can't be removed).
- ASSUMED: Enter with no cause shows "Choose a cause." (because silence would look broken).
- ASSUMED: "Lapse logged" stays in the header until the dialog is next opened (because no timing is stated).
- ASSUMED: every failed save shows one fixed text, which suggests checking the day and time (because a time later today is the likely refusal, and no server text is shown).
- ASSUMED: the header button is 44px high, not the usual 52px (because it sits in the navigation row; 44px is the stated minimum).
