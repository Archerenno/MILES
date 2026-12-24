# Shared UI pieces: row grid hook, StatusMessage and date helpers (#194, T16 of epic #6)

Epic scope: `plan/epics/issue-6-tasks-core/scope.md` (§2.4, §3.4, §3.10, §3.11, §4.4, §6.5 item 22). Task entry: `plan/epics/issue-6-tasks-core/tasks.md`, T16.

## Problem statement

Every Tasks screen (T20 to T28) needs the same three things: rows that work as one keyboard grid, a region that announces "added", "saved" and errors, and a way to show and compare `YYYY-MM-DD` dates without a time zone. None of them exists on `main` (checked at `31e75d5`: `frontend/src/` has only `api/`, `sections/`, `shell/`), and no open PR delivers them (#153 changes the API client and section routes; #154 adds `frontend/src/forms/`). If each screen task built its own, the screens would behave differently and the keyboard model of scope §3.10 would be implemented several times.

This PR builds the three pieces once, in a new folder `frontend/src/ui/`, each with its own test, and nothing else. No screen uses them yet.

## Requirements

### Functional

**Row grid hook (`useRowGrid`)**

1. A set of rows is **one `Tab` stop**: at any time exactly one control in a grid with rows has `tabIndex` 0 and every other control has -1. `Tab` enters on that control and `Tab` / `Shift+Tab` leave the grid.
2. The tab stop starts on the first row's first control (scope §3.10: "focus starts on done").
3. `Up` / `Down` move focus to the previous / next row, **keeping the column**. If the target row has fewer controls, focus goes to its last control, and the column the owner was in is remembered: moving on to a row that has that column returns to it. `Left` / `Right` set the remembered column.
4. `Left` / `Right` move between the controls of the focused row. They don't wrap and don't change row.
5. `Home` / `End` go to the first / last row, keeping the column as in 3.
6. At an edge (first row and `Up`, last control and `Right`, and so on) focus stays where it is.
7. `Enter` on a focused control that is a checkbox toggles it, exactly as a click does. A held `Enter` acts once: its key repeats do nothing. Buttons already act on `Enter` and `Space`, and a checkbox on `Space`, so the hook does nothing for those.
8. The hook acts on a key **only** when all of these hold; otherwise it does nothing and doesn't call `preventDefault`:
   - the event target is one of the grid's controls;
   - no `Alt`, `Ctrl`, `Meta` or `Shift` is held;
   - the event wasn't already `defaultPrevented` (so T22's move mode can take `Up`/`Down` on its control first);
   - the target isn't a text-entry control (`textarea`, `select`, a content-editable element, or an `input` that takes typing, or a range slider). The modifier and typing checks are `shouldIgnoreKey` from `frontend/src/actions/shortcuts.ts`.
   For a key it does act on, it calls `preventDefault` (also at an edge, so the page doesn't scroll).
9. It handles no letter key, no modifier combination, nothing on `Ctrl+K` or `?`, and `Esc` is left alone.
10. Focusing a control by any other means (a click, a script) makes that control the tab stop.
11. **Focus repair.** When the row that holds the tab stop is no longer in the rows:
    - the tab stop moves to the next row that is still there (in the order before the change), else the nearest earlier row still there, else the first row of the new set;
    - the column is kept as in 3;
    - if focus was in the grid on that row and has been lost (the active element is the page body), focus moves with the tab stop;
    - if no row is left and focus was lost the same way, focus moves to the **fallback element the caller names**;
    - if focus is on some other element (for example the quick-add field), focus isn't taken from it. Only the tab stop moves.
12. If the control that holds the tab stop disappears while its row stays (a row loses its last control), the tab stop moves to that row's last control, with focus under the same rule as 11.
13. Whenever the hook moves focus, and whenever the focused row changes position among the rows, the row is scrolled into view with `scrollIntoView({ block: "nearest" })`. Where the browser lacks `scrollIntoView` (jsdom), nothing happens.
14. **Screen reader.** The hook gives the container `role="grid"`, each row `role="row"` and each control's cell `role="gridcell"`. The caller gives the grid an accessible name and each control an accessible name.
15. The hook's only event handlers are React props on the grid element. It adds no listener to `document`, `window` or any other element.

**`StatusMessage`**

16. Renders one `role="status"` region that is always in the DOM, also with no message, so a screen reader hears each message arrive (as `Home.tsx` does).
17. Shows one message at a time: a text with a tone, `info` (confirmations) or `error`.
18. A message shown again with the same text (two tasks added in a row, both "Added to inbox") is announced again.
19. A message stays until the caller replaces or clears it. There is no timer.
20. The tone is never the only sign of an error: the text carries the meaning, and the tone only changes the colour.
21. A small hook, `useStatusMessage`, holds the current message for a screen and returns it with `show(text, tone?)` and `clear()`.

**Date helpers (`dates.ts`)**

22. `shortDate(date, today)` returns the display text for a `YYYY-MM-DD` string: weekday, day and month, such as `Fri 18 Dec`, with the year added (`Fri 18 Dec 2027`) only when it differs from the year of `today`. `today` is the server's `today` string. Names are fixed English, written with capitals in the string (lower case, where wanted, is CSS only, per `docs/design.md`).
23. `daysBetween(from, to)` returns the whole number of days from `from` to `to`: positive when `to` is later, 0 when equal, negative when earlier. Days overdue is `daysBetween(due, today)`.
24. Both throw a `RangeError` naming the value when a string isn't a real date in the form `YYYY-MM-DD` (`2026-02-30`, `2026-2-3`, `""`, a date with a time).
25. No time zone is involved: the module never uses `Date` or `Intl` at all, only integer arithmetic on the three numbers.

### Non-functional

- **Keyboard first (hard rule 7).** The grid is the keyboard model of the Tasks rows: one `Tab` press reaches the rows, and completing a run of tasks is `Enter`, `Down`, `Enter`, with focus repaired so the owner never has to find their place again. Nothing here needs the mouse. No shortcut is registered: the hook has no actions of its own, and it leaves letter keys, modifier combinations, `Ctrl+K` and `?` free for #49's action registry (ML-28) to add its layer later.
- **Accessibility (scope §4.4).** Rows and controls are exposed as grid, row and gridcell. The status region is polite and stays mounted. Focus is always on a visible element after a row disappears. State isn't shown by colour alone.
- **Design (hard rule 8).** The only new style is the status message. It uses existing tokens only (`--color-muted`, `--color-attention`, `--font-size-base`, `--line-height`, spacing tokens), no raw colour, shadow, gradient, border or icon, and text of at least 15px. It must also pass #154's `styles.test.ts` when that lands (raw colours only in `:root`).
- **No new dependency.** `frontend/package.json` and `frontend/package-lock.json` don't change.
- **Determinism.** The date helpers are pure functions of their arguments. Nothing in this PR reads the clock.
- **Privacy.** Tests use invented row names and dates only.
- **Performance.** The hook does DOM lookups only on a key press, a focus change or a change of rows. No timers, no observers.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `frontend/src/ui/useRowGrid.ts` | New. The hook. |
| `frontend/src/ui/useRowGrid.test.tsx` | New. Drives a small test list with `user-event`. |
| `frontend/src/ui/StatusMessage.tsx` | New. The component and `useStatusMessage`. |
| `frontend/src/ui/StatusMessage.test.tsx` | New. |
| `frontend/src/ui/dates.ts` | New. The calendar-day arithmetic and names, `shortDate`, `daysBetween`. |
| `frontend/src/calendar/dates.ts` | Takes the day arithmetic and names from `ui/dates.ts` (see "Revision after merging `main`"). |
| `frontend/src/ui/dates.test.ts` | New. Values, bad input, `TZ` runs and the source scan. |
| `frontend/src/styles.css` | Add `.status-message` rules **directly after the `.status-line[data-state="error"]` rule**, not at the end of the file: #154 appends at the end and adds tokens in `:root`, so this keeps the two PRs in separate hunks. |
| `docs/conventions/frontend.md` | Gains one bullet, "Shared UI pieces", naming `frontend/src/ui/` and the three pieces, with the rules a caller must follow (see "Docs"). |
| `docs/architecture.md` | The "where things live" table gains a row for `frontend/src/ui/`. |
| `docs/design.md` | A new heading before "Don't": "Proposed in #6, not yet confirmed by the owner", with one entry for the status message. If the heading already exists when this is built, add the entry under it. |

Not changed: `Home.tsx` (see "Rejected"), `App.tsx`, `registry.ts`, `Shell.tsx`, `client.ts`, anything under `frontend/src/forms/`, any backend file.

### Row grid hook

```ts
interface RowGridOptions {
  /** Keys of the visible rows, top to bottom. Stable and unique, never an index. */
  rowKeys: readonly string[];
  /** Gets focus when the focused row disappears and no row is left. */
  fallbackRef: RefObject<HTMLElement | null>;
}

interface RowGrid {
  /** Spread on the container. The caller adds aria-label or aria-labelledby. */
  gridProps: { ref; role: "grid"; onKeyDown; onFocus; onBlur };
  /** Spread on each row's element. */
  rowProps(rowKey: string): { role: "row"; "data-grid-row": string };
  /** Spread on the element around each control. */
  cellProps: { role: "gridcell" };
  /** Spread on each control. `column` counts from 0 with no gaps within a row. */
  controlProps(rowKey: string, column: number): { tabIndex: 0 | -1; "data-grid-column": number };
}

function useRowGrid(options: RowGridOptions): RowGrid;
```

Approach:

- **Roving `tabIndex` from state.** The hook keeps the active position (`rowKey`, `column`) in state, so `controlProps` gives `tabIndex` in the render. The remembered column and "focus is in the grid" live in refs.
- **Controls are found in the DOM** when a key is pressed, through the `data-grid-row` and `data-grid-column` attributes under the grid's ref. The caller therefore doesn't declare how many controls a row has, and a row with fewer controls needs no special input. Compare `dataset` values in code; don't build a selector from a key.
- **Keys** are handled in the grid's `onKeyDown`, which React calls after a control's own handler. That ordering is what lets a control (move mode in T22) call `preventDefault` to keep a key for itself.
- **Moving focus** is `control.focus({ preventScroll: true })`, then `row.scrollIntoView?.({ block: "nearest" })`, so scrolling is the same in every browser. The grid's `onFocus` then sets the active position, which is also how a click moves the tab stop (requirement 10).
- **Focus repair** runs in a `useLayoutEffect` that compares the previous `rowKeys` (kept in a ref) with the new ones, so focus is restored before the browser paints. See "Design notes" for how it decides that focus was lost.
- **`Enter` on a checkbox** calls `preventDefault` and `target.click()`, so the caller's `onChange` runs as for a click.

### `StatusMessage`

```ts
type StatusTone = "info" | "error";

interface StatusContent {
  text: string;
  tone: StatusTone;
  /** Changes with every show(), so the same text shown twice is a new node. */
  id: number;
}

function StatusMessage(props: { message: StatusContent | null }): JSX.Element;

function useStatusMessage(): {
  message: StatusContent | null;
  show(text: string, tone?: StatusTone): void; // tone defaults to "info"
  clear(): void;
};
```

Markup: `<div role="status" className="status-message">` always rendered, holding `<p key={id} data-tone={tone}>{text}</p>` when there is a message. The `key` makes React replace the paragraph on each `show`, which is what makes a repeated text announce again.

Style (`.status-message`): one line of height is reserved (`min-height` of one line at `--line-height`), so the rows below don't jump when a message appears or goes. Text is `--font-size-base` in Geist, `--color-muted` for `info` and `--color-attention` for `error` (an error is a warning, the use `docs/design.md` allows, and `Home.tsx` and #154's field errors do the same). Long text wraps (`overflow-wrap: anywhere`). The selector must set the colour itself (`.status-message p[data-tone=…]`), because `.card p` is muted by default.

### Date helpers

```ts
function shortDate(date: string, today: string): string;
function daysBetween(from: string, to: string): number;
```

`parseDate` checks the form with `/^(\d{4})-(\d{2})-(\d{2})$/`, then the month (1 to 12) and the day against the month's length with the Gregorian leap rule; `shortDate` and `daysBetween` throw `RangeError` when it returns null. `toDayNumber` turns year, month and day into a day number (the "days from civil" integer formula), and `daysBetween` subtracts two of them. The weekday is the day number modulo 7. The short names are the first three letters of the full ones.

## Revision after merging `main` (2026-12-24)

- **One date implementation, in `ui/dates.ts`.** `main` had gained `calendar/dates.ts` with its own parsing, month lengths, day numbers, weekdays and month names. All of the arithmetic (`parseDate`, `isRealDate`, `addDays`, `weekday`, the two day-number conversions) and the names now live in `ui/dates.ts`, and `calendar/dates.ts` imports them and re-exports what its callers used. Reason: shared code mustn't depend on a feature folder, and the calendar's code already had the inverse conversion `addDays` needs, so it was the version kept. The calendar's behaviour and tests are unchanged.
- **`formatDate` renamed to `shortDate`** in `ui/dates.ts`, because the calendar's exported `formatDate` means the `YYYY-MM-DD` form.
- **The grid uses `shouldIgnoreKey`** (#49, `actions/shortcuts.ts`) for modifiers and typing targets, as `docs/architecture.md` asks of a key handler that isn't a registry action, instead of its own copy. Range sliders are still left alone. One difference: the arrows now move on from a colour or file input, where they did nothing before.
- **No equivalent of `StatusMessage` or `useRowGrid` on `main`.** The `role="status"` regions of Calendar, Chat, Home, Hours, the lapse log, the choice list and the command palette are each written into their screen, and the palette's arrow keys move a selection in a listbox, not focus in rows. Left as they are; no screen is migrated.

### Tests

All with vitest, globals off (`describe`, `it`, `expect` imported), queries by role, `fetch` not needed.

`useRowGrid.test.tsx`, on a test component with three or four rows of buttons and one checkbox, one row with fewer controls than its neighbours, a named fallback input and a button outside the grid:

- one tab stop: after render and after every step below, exactly one control has `tabindex="0"`; `Tab` from outside lands on it and a second `Tab` leaves the grid;
- `Down`, `Up`, `Left`, `Right`, `Home`, `End`, each moving focus as required, and each doing nothing at its edge;
- the short row: `Down` from column 2 lands on the short row's last control, and `Down` again returns to column 2;
- `Enter` on the checkbox toggles it; `Enter` and `Space` on a button call its handler once (no double activation);
- a key with `Alt`, `Ctrl`, `Meta` or `Shift` held, a letter key and `Escape` move nothing and aren't default-prevented;
- a control whose own `onKeyDown` calls `preventDefault` on `ArrowDown` keeps focus;
- a text input placed as a control keeps its arrow keys;
- keys pressed while focus is on the outside button change nothing in the grid;
- clicking a control makes it the tab stop;
- focus repair, each case: a middle row removed (focus on the next row, same column); the last row removed (focus on the previous); the only row removed (focus on the fallback input); the active row removed while focus is in the outside input (focus stays there, the tab stop moves); several rows removed at once;
- the control with the tab stop removed while its row stays;
- scrolling: with `Element.prototype.scrollIntoView` stubbed by `vi.fn()` (restored afterwards), a move calls it on the row with `{ block: "nearest" }`, and reordering the rows under the focused row calls it again; without the stub nothing throws;
- screen reader: `getByRole("grid", { name })` exists, `getAllByRole("row")` has one entry per row, and every control is inside a `gridcell` and has an accessible name;
- no outside listener: the hook's source (imported with `?raw`) contains no `addEventListener`.

`StatusMessage.test.tsx`: the region exists with no message and is the same element after a message is shown and after it is cleared; the text and `data-tone` are right for both tones; `show` with the same text twice gives a different paragraph element; `clear` empties the region; `show` without a tone gives `info`.

`dates.test.ts`:

- `daysBetween`: same day, one day, across a month end, a year end, 29 February in 2028, 2100 (not a leap year) and 2000 (a leap year), negative when `to` is earlier, and across the US and EU clock changes of 2026;
- `shortDate`: known weekdays (2026-12-18 is a Friday), the year shown only when it differs from `today`'s, 1 January and 31 December;
- bad input throws `RangeError` for each kind in requirement 24, in either argument;
- `TZ`: the same table of cases runs under `UTC`, `Pacific/Kiritimati`, `Pacific/Pago_Pago` and `America/New_York` by setting `process.env.TZ` in the test and restoring it. The test first checks, with a `Date` of its own, that the zones give different offsets, so that it can't pass on a platform that ignores `TZ`;
- scan: the source of `ui/dates.ts`, which holds all the arithmetic (imported with `?raw`, comments included) has no match for `/\bDate\b/` and none for `/\bIntl\b/`.

### Docs

- **`docs/conventions/frontend.md`:** a bullet "Shared UI pieces" saying: parts that more than one section uses live in `frontend/src/ui/` (form parts in `frontend/src/forms/` once #116 lands); check there before building one. `useRowGrid`: one `Tab` stop for a set of rows, arrows, `Home`/`End`, focus repair; give the grid a name; use `aria-disabled`, never `disabled`, on a control in a grid, because a disabled control can't take focus. `StatusMessage` with `useStatusMessage`: the one status region of a screen, always mounted. `dates.ts`: dates stay `YYYY-MM-DD` strings, today comes from the server, and no date string is passed to `new Date(...)`.
- **`docs/architecture.md`:** the table row.
- **`docs/design.md`:** the proposed status message look, under the "proposed in #6" heading. No sentence may say the owner approved it.
- `docs/TESTING_AND_EVALUATION.md`: no new manual section. Nothing in this PR is on a screen; T20 adds the browser rows for the grid, scrolling and the status region.

### Alternatives considered and rejected

- **Callers register each control with a ref** instead of DOM attributes. More code in every row and a registry to keep in step; the DOM already holds the order.
- **`aria-activedescendant` on the grid** instead of roving `tabIndex`. Real focus on the control keeps native `Enter` and `Space`, the browser's focus outline and scrolling, and it's what scope §3.10 describes.
- **A plain list with `role="list"`.** With arrow-key navigation in two directions, `grid` is the role that tells a screen reader to pass the arrow keys through.
- **`treegrid` for subtasks.** Opened subtasks are ordinary rows in §3.10; the parent's toggle button carries `aria-expanded` (T20). Not needed here.
- **Wrapping at row ends, `PageUp`/`PageDown`, `Ctrl+Home`.** Not in the scope's key list.
- **`Date.UTC(...)` for the day difference.** It would be correct, but "the module never mentions `Date`" is a simpler rule to test and to keep than "never with a string".
- **`Intl.DateTimeFormat` for display.** It needs a `Date` and its output depends on the machine's locale.
- **Returning the input or `NaN` for a bad date.** That would hide a contract break between the backend and the frontend; the backend types these fields as dates.
- **Rewriting `Home.tsx` to use `StatusMessage`.** Home's region holds a details list, not a message, and its tests pin its markup. Out of scope.
- **An auto-clearing message (timer).** Timers make tests and behaviour depend on timing, and a message that vanishes can be missed.
- **A preview page like #154's.** It would add a second HTML entry for parts with almost no look. The real-browser checks come with the first screen (T20).

## Acceptance criteria

- [ ] `frontend/src/ui/` holds `useRowGrid.ts`, `StatusMessage.tsx` and `dates.ts`, each with its own test file.
- [ ] Grid tests use `@testing-library/user-event` on a small test list and cover each key, a row with fewer controls than its neighbour, and each focus-repair case (next, previous, fallback, focus elsewhere).
- [ ] After every step of the grid tests, exactly one control has `tabindex="0"`.
- [ ] The grid is found by `role="grid"` with a name; rows by `role="row"`; each control is in a `gridcell` and has an accessible name.
- [ ] Modifier combinations, letter keys and `Escape` are neither acted on nor default-prevented; the hook's source has no `addEventListener`.
- [ ] `Enter` toggles a checkbox control; a button's handler runs once per `Enter` or `Space`.
- [ ] `scrollIntoView` is called with `{ block: "nearest" }` when the hook moves focus, and the hook works where `scrollIntoView` doesn't exist.
- [ ] `StatusMessage` keeps the same `role="status"` element mounted with and without a message, and a repeated text produces a new node.
- [ ] `shortDate` and `daysBetween` give the expected values, throw `RangeError` on bad input, and give the same results under four different `TZ` values.
- [ ] The source of `dates.ts` contains neither `Date` nor `Intl` as a word.
- [ ] `styles.css` gains only `.status-message` rules, placed after the `.status-line` rules, using existing tokens only.
- [ ] `frontend/package.json` and `frontend/package-lock.json` are unchanged.
- [ ] `docs/conventions/frontend.md` (which replaced README "Frontend conventions") names the folder and the three pieces; `docs/architecture.md` and `docs/design.md` are updated as listed, and no document says the owner approved the look.
- [ ] Tests are written and pass; `npm run check` passes locally; CI is green.

## Design notes

**How a screen will use the grid (for the test component, and for T20):**

```tsx
const grid = useRowGrid({ rowKeys: tasks.map((task) => String(task.id)), fallbackRef: quickAddRef });

<div {...grid.gridProps} aria-labelledby={headingId}>
  {tasks.map((task) => {
    const key = String(task.id);
    return (
      <div key={key} {...grid.rowProps(key)}>
        <div {...grid.cellProps}>
          <input type="checkbox" aria-label={`Done: ${task.title}`} {...grid.controlProps(key, 0)} />
        </div>
        <div {...grid.cellProps}>
          <button type="button" {...grid.controlProps(key, 1)}>{task.title}</button>
        </div>
      </div>
    );
  })}
</div>
```

**Deciding that focus was lost.** When a focused element is removed, browsers move focus to the body, and not all of them send a blur event first. So the hook can't rely on blur alone:

- `onFocus` on the grid sets "focus is in the grid".
- `onBlur` clears it only when `relatedTarget` is an element outside the grid (the owner moved somewhere else on purpose). A blur with no `relatedTarget` (the window lost focus, or the element was removed) leaves it set.
- Repair moves focus only if the flag is set **and** the active element is the body (or none). If the active element is anything else, the flag is cleared and only the tab stop moves.

Known edge: after the owner clicks an empty part of the page (focus on the body, flag still set), a later removal of the active row moves focus into the grid. That is in line with "focus never falls back to the page" and is accepted. The executor may refine the mechanism as long as the tested cases hold.

**Order of the repair search.** Given the old order `[a, b, c, d]` with the tab stop on `b`: new rows `[a, c, d]` give `c`; `[a]` gives `a`; `[x, y]` (nothing survives) gives `x`; `[]` gives the fallback.

**Empty grid.** With no rows there is no tab stop. The caller may leave the grid element mounted or not; both work. When rows appear again, the tab stop is the first row's first control.

**Columns are positions, not meanings.** Column 2 is "move" in one row and may be "triage" in a row without "move". Keeping the column means keeping the position.

**`disabled` controls.** A natively disabled control can't take focus, so a grid control that is unavailable uses `aria-disabled="true"` and ignores activation, as #154's list editor does. The hook doesn't skip or check for it.

**Focus outline.** The global `:focus-visible` rule draws the outline. After a keyboard action the browser shows it on a control focused by script. After a mouse click that removes a row, the browser may not show the outline on the row focus moves to; that matches how it treats the click itself.

**Nested grids** aren't supported: a grid's rows are every `data-grid-row` element under it.

**Status message and the form error of #154.** `FormError` (`role="alert"`, inside a form) is for errors of a form being filled in. `StatusMessage` (`role="status"`) is a screen's one line for confirmations and for errors of actions outside a form. They don't replace each other.

**Dates.** Years 0001 to 9999 in the proleptic Gregorian calendar. The weekday formula must be checked against known dates in the tests, including one before 1970 and one after 2038.

**Work in flight.** #153 (issue #115) touches `App.tsx`, `registry.ts`, `Shell.tsx`, `client.ts`; this PR touches none of them. #154 (issue #116) adds `frontend/src/forms/`, appends to the end of `styles.css`, adds `styles.test.ts`, and still owes `docs/design.md` a "Forms" part. This PR depends on neither. Possible small merge conflicts: `docs/design.md` near "Don't", and `docs/conventions/frontend.md` if both add a bullet at the same place. Both are resolved by keeping both texts.

## Open Questions

None block the work. Assumptions made in place of questions (pipeline mode); **[BEHAVIOUR]** marks those that change what the owner sees or does. None changes stored data.

- ASSUMED: `Enter` on a checkbox control toggles it, handled in the hook (because scope §3.10 says "`Enter` or `Space` activates the focused control" and makes "done" a checkbox, and a native checkbox ignores `Enter`; without this, `Enter`, `Down`, `Enter` wouldn't complete tasks). **[BEHAVIOUR]**
- ASSUMED: a held `Enter` on a checkbox acts once, while the arrow keys, `Home` and `End` keep repeating (because completing a row moves focus to the next one, so key repeat would complete the rows after it too). **[BEHAVIOUR]**
- ASSUMED: moving to a row with fewer controls lands on its last control and the earlier column is remembered for the next row (because "keeping the column" otherwise drifts left for good after one short row). **[BEHAVIOUR]**
- ASSUMED: `Left`/`Right` and `Up`/`Down` stop at the edges and don't wrap; `Home`/`End` keep the column (because the scope lists no wrapping, and says `Home`/`End` go to the first and last *row*). **[BEHAVIOUR]**
- ASSUMED: when the active row disappears while focus is on another element, focus stays there and only the tab stop moves (because taking focus from the quick-add field mid-typing would lose keystrokes). **[BEHAVIOUR]**
- ASSUMED: when the active row disappears and none of the old rows survive but new rows exist, the tab stop goes to the first new row (because the issue's "next, else previous, else fallback" doesn't cover a full replacement, and the fallback is for an empty view). **[BEHAVIOUR]**
- ASSUMED: the hook leaves every key alone while a text field, text area or select inside the grid has focus (because arrows, `Home` and `End` mean something else there, scope §6.5 item 22; the rows the scope describes hold only a checkbox and buttons).
- ASSUMED: the hook skips events that are already `defaultPrevented` (because T22's move mode "builds on the grid" and must be able to take `Up`/`Down` without changing the hook).
- ASSUMED: the grid uses the ARIA roles `grid`, `row` and `gridcell`, and the caller supplies the names (because that is the standard pattern for two-way arrow navigation and satisfies §4.4 item 1; a view's heading is the natural name and only the caller knows it).
- ASSUMED: grid controls use `aria-disabled` instead of `disabled`, as a documented rule the hook doesn't enforce (because a disabled control can't hold focus, and #154 made the same choice).
- ASSUMED: `shortDate` shows `Fri 18 Dec`, adding the year only when it differs from today's, in fixed English (because the scope gives no format, a due list reads fastest with the weekday, and a fixed format doesn't depend on the machine's locale). **[BEHAVIOUR]**
- ASSUMED: `shortDate` takes the server's `today` as its second argument (because the frontend never works out today, and the year rule needs it).
- ASSUMED: a string that isn't a real `YYYY-MM-DD` date throws `RangeError` (because the server types these fields as dates, so a bad one is a bug that should be loud; until T18's `ErrorBoundary` exists such a throw during render blanks the page).
- ASSUMED: the date module uses no `Date` at all, which is stricter than "no date string passed to `new Date(...)`" (because it is simpler to scan for and makes the time-zone guarantee hold by construction).
- ASSUMED: a status message stays until replaced or cleared, with no timer (because nothing in the scope asks for it to disappear, and timed messages can be missed). **[BEHAVIOUR]**
- ASSUMED: errors in `StatusMessage` use `role="status"` (polite), not `role="alert"` (because the issue defines the piece as one `role="status"` region for confirmations and errors).
- ASSUMED: the same text shown twice is announced twice, by replacing the node (because quick add announces "Added to inbox" for every task). **[BEHAVIOUR]**
- ASSUMED: `useStatusMessage` ships with the component (because every screen would otherwise write the same counter-and-state lines to get the repeat behaviour).
- ASSUMED: the status region reserves one line of height when empty, with muted text for confirmations and the attention colour for errors, recorded in `docs/design.md` as a proposal the owner hasn't confirmed (because rows that jump when a message appears look unpolished, and `docs/design.md` requires the owner to see new looks). **[BEHAVIOUR]**
- ASSUMED: this PR creates the "Proposed in #6, not yet confirmed by the owner" heading in `docs/design.md` if it isn't there yet (because scope §3.10 puts every new control under it and this is the first task of the epic with a look).
- ASSUMED: `Home.tsx` keeps its own status region (because it holds a details list, not a message, and the issue only cites it as the pattern).
- ASSUMED: no preview page and no manual browser rows in this PR (because nothing here is on a screen; T20's rows cover the grid, scrolling and the status region in a real browser). Scrolling "nearest" is therefore checked only by a stubbed call until T20.
- ASSUMED: nested grids, wrapping, `PageUp`/`PageDown` and type-ahead are not built (because the scope's key list doesn't include them).
