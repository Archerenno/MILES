# T18: DateField, Dialog and the app-wide error boundary

## Source

Issue #196 (epic #6). `plan/epics/issue-6-tasks-core/scope.md` §2.4, §3.10 ("Look"), §3.11,
§4.4, §6.5 item 25 and §6.7 item 42.

## Acceptance criteria

From the issue:

1. Keyboard tests: `Esc` closes the dialog and focus returns; `Tab` stays inside it.
2. A section that throws while rendering shows the message, and the section links still work.
3. Controls are at least 44px high with text at least 15px, tokens only (checked by hand; the PR includes screenshots of each state at 800 x 600).
4. README "Frontend conventions" names the pieces; the `docs/TODO.md` error boundary entry is updated.

From the issue's description:

5. `DateField` in `frontend/src/forms/`: the browser's date input, built like #116's fields (visible label, field error line). Its value is a `YYYY-MM-DD` string or empty and never passes through `Date`.
6. `Dialog` lets the caller choose the first focused control.
7. Styles are in `styles.css`, and `docs/design.md` has entries under "proposed in #6, not yet confirmed by the owner".

## Approach

- **Error boundary:** `shell/ErrorBoundary.tsx` is already on `main`, so no second component is
  built. Only Calendar, Hours and the timer line use it, so `Shell.tsx` wraps the `Outlet` in it,
  with `resetKey={pathname}` so that another section shows normally after a failure.
- **`DateField`:** in `forms/fields.tsx`, because it reuses the private `Field` layout there. It
  hands `event.target.value` to the caller unchanged.
- **`Dialog`** (`ui/Dialog.tsx`): open for as long as it is mounted. The caller stops rendering it
  in `onClose`, or after its own button. Opening and closing are in a layout effect, so `close()`
  runs while the element is still in the page and the browser gives focus back on every path.
- **Tab:** a modal `<dialog>` lets `Tab` leave for the browser's own controls, so a hidden focus
  guard at each end sends focus to the other end. Checking the key on the first or last control
  was tried first and failed in Chromium: a date input's month, day and year are one
  `activeElement`, so it was left part way through.
- **First focus:** an `initialFocus` ref. `autoFocus` can't work, because React focuses before
  the dialog is shown.
- **Keys:** plain keys don't bubble out of the dialog, as in the lapse log's dialog. `Esc` is left
  to the browser.
- **Held keys (from review):** `Dialog` uses `ui/useHeldKeyGuard` (#311), because a held `Enter`
  on the opener otherwise pressed the dialog's first focused button over and over.
- **Tests and jsdom:** jsdom has no `showModal`, so tests use `standInForModalDialogs`
  (`test-dialogs.ts`), which opens, closes on `Esc`, returns focus and fires `close`. It doesn't
  trap `Tab`, so the trap tests exercise the part's own code. A real Chromium run by hand checks
  what the stand-in only imitates.
- **Keyboard (hard rule 7):** `Esc` closes, `Tab` cycles, the caller picks the first control. The
  date input is the browser's own, so digits and arrows work. No new shortcut.
- **Look:** the dialog and the error message use styles already in `styles.css`. The date field
  adds only a width. `DateField` joins the form preview.

## Assumptions

- ASSUMED: the existing `shell/ErrorBoundary.tsx` is "#117's component", unchanged and not moved (because the issue says to use it, and a move would be churn).
- ASSUMED: its "Reload the page" link counts as the reload button (because it does the same job and is 44px high).
- ASSUMED: "README Frontend conventions" means `docs/conventions/frontend.md` (because CLAUDE.md says the rules live there now).
- ASSUMED: the date field is at most 12rem wide, like a number field (because a date is short).
- ASSUMED: the lapse log and command palette dialogs keep their own code (because the issue doesn't ask to move them).
