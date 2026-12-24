# Shared form parts, their styles and the form part of `docs/design.md`

Issue #116 (epic #3, task T8). Scope: `plan/epics/issue-3-systems-framework/scope.md` §2.5, §3.9 ("Editors", "Keyboard-first", "Look"), §4 items 6 to 8, §6.6 items 27 and 30, §6.7 item 46.

## Problem statement

The app has no form, field or button building blocks. `frontend/src/styles.css` holds only the shell, `.card`, `h1` and the Home status styles, and `docs/design.md` says nothing about text fields, selects, field errors or forms. The Systems section (T9 onwards) needs eleven editors with nested, reorderable lists, and hard rule 7 requires every action, reordering included, to work from the keyboard.

This task adds the shared parts once, in `frontend/src/forms/`, so that:

- every later page and editor uses the same controls, and
- the look, which the owner hasn't seen (§6.7 item 46), lives in one place and can be reworked there after the owner sees the screenshots.

### State of `main` and work in flight (checked 2026-12-18)

- `origin/main` (`3efc81a`) has no form styles and no `frontend/src/forms/`. Neither #17 nor #6 has added any. The outline and line colours are still marked "later" in `docs/design.md` and aren't in `styles.css`.
- **#115 (T7)** is being built at the same time on `feat/issue-115-frontend-foundations`. It changes `frontend/src/api/client.ts`, `registry.ts`, `App.tsx`, `Shell.tsx`, their tests, `README.md` ("Frontend conventions"), `docs/architecture.md` ("UI sections", "API client") and `docs/TODO.md` (entries under "Core platform (ML-01)"). This plan touches none of those files except `docs/TODO.md`, and there only under a different heading.
- The owner settled the error body on 2026-12-18 as `{detail: "<sentence>", code, errors?}`, with `errors[]` entries `{loc, msg, type}`. The parts here take plain strings (a field takes one message, the form error line takes a list), so they fit that shape without importing `ApiError`. Mapping `loc` to a field is T10's work.

## Requirements

### Functional

1. **Five fields.** `TextField`, `TextArea`, `NumberField`, `SelectField` and `Checkbox`. Each renders one native control (`<input type="text">`, `<textarea>`, `<input type="number">`, `<select>`, `<input type="checkbox">`) and a visible `<label>` tied to it with `htmlFor` and an id from `useId()`.
2. **Controlled, with typed values.** Each takes `label`, `value` and `onChange(value)`. The value is a `string` for the text field, text area and select, `number | null` for the number field (`null` when empty or not a number) and `boolean` for the checkbox (`checked`). `SelectField` takes `options: readonly { value: string; label: string }[]`.
3. **Native attributes pass through.** Other native attributes (`disabled`, `placeholder`, `min`, `max`, `step`, `rows`, `ref`, …) are passed to the control. `value`, `onChange`, `type`, `id`, `aria-invalid` and `aria-describedby` are set by the part and can't be passed. `ref` matters: T10 moves focus to the first field with an error.
4. **Field error line.** Each field takes an optional `error` string. With one, the control has `aria-invalid="true"` and the line shows the text. The line's element is always rendered, the control's `aria-describedby` always names it, and it's `aria-live="polite"`, so the message is read both when it appears and when the field gets focus. Without an error it's empty and takes no room.
5. **Form error line.** `FormError` takes `messages: readonly string[]`. It renders one region with `role="alert"` that stays mounted. No messages: the region is empty and takes no room. One or more: each message is shown, as a list when there are several.
6. **Button.** `Button` renders a native `<button>`, `type="button"` unless told otherwise, with `variant` `"main"` or `"other"` (default `"other"`) and `size` `"normal"` or `"small"` (default `"normal"`). Other native attributes pass through.
7. **Ordered-list editor.** `ListEditor<T>` is controlled: it takes `label`, `itemLabel`, `items`, `getKey`, `createItem`, `renderItem` and `onChange`, and never keeps its own copy of the items. It shows the label, the rows in order, and an add button. Each row shows what `renderItem` returns, then three buttons: move up, move down and remove.
8. **Add.** The add button calls `onChange` with the items plus `createItem()` at the end. Focus then goes to the new row's first field.
9. **Remove.** A row's remove button calls `onChange` without that item. No confirmation is asked (§3.9: archive is the only action that asks). Focus goes to the row that took its place (the next row), or to the add button when the removed row was the last one.
10. **Move by button.** Move up swaps the row with the one above, move down with the one below. Focus stays on the button that was pressed, in the moved row. The first row's move up and the last row's move down are marked `aria-disabled="true"` and do nothing, but stay focusable, so a row that reaches the edge keeps focus.
11. **Move by Alt+Up and Alt+Down.** While focus is anywhere inside a row (a field, or one of its buttons), Alt+Up moves the row up and Alt+Down moves it down. Focus stays on the same element, in the moved row. At the edge nothing moves. The keys are only handled with Alt alone (no Ctrl, Shift or Meta).
12. **Nesting.** `renderItem` may render another `ListEditor`. The keys act on the innermost row that holds focus and go no further: that row handles the key, calls `preventDefault()` and `stopPropagation()`, also at the edge, so an outer row never moves because of a key pressed in an inner one. Focus rules apply within each list on its own.
13. **Accessible names.** The list is a group named by its label. Row buttons are named from `itemLabel` and the row's position, for example "Move item 2 up", "Move item 2 down", "Remove item 2"; the add button is "Add item". The visible text ("up", "down", "remove", "add item") is part of each name.
14. **Tokens.** `styles.css` gains `--color-outline: #62676b` and `--color-line: #3a3d40` in `:root`, and a control radius token (12px). (All three reached `main` first; the merge keeps one copy.)
15. **Form styles.** `styles.css` gains the styles for all parts, as in "Look" below.
16. **`docs/design.md`.** The two "(later)" rows of the colour table get their token names, and a new part, "Forms", describes the look. It's marked as a first draft the owner hasn't seen.
17. **Preview.** A dev-only page shows every part in every state with invented text, for the screenshots and for reworking the look later. It isn't in the production build, the registry or the navigation.
18. **Screenshots.** The PR shows screenshots of the parts taken from the preview, for the owner.

### Non-functional

- **Hard rule 7 (keyboard-first, fast).** Every action is a focusable native control, reached with Tab and worked with Enter or Space. Reordering also works with Alt+Up and Alt+Down from inside the row, so a row moves several places without leaving the field being edited. Focus is never lost to `<body>` after an add, a remove or a move. No shortcut is global and nothing is registered anywhere, because the action registry (#49) isn't built. This task adds no manual step for the owner other than looking at the screenshots.
- **Hard rule 8 (design).** `docs/design.md` is followed: no raw colours outside `:root`, no shadows, gradients, glows, card borders, filled buttons, decorative icons or extra accent colours. Orange is used only for errors. Controls are at least 44px high and text at least 15px. Lower case is CSS only: the markup says "Add item", "Remove".
- **Accessible (§4 item 7).** Every field has a visible label tied to it. Errors are tied to their field and announced. Text contrast is at least 4.5:1 and the focus outline at least 3:1.
- **No new dependency.** `frontend/package.json` and `frontend/package-lock.json` aren't in the diff. No drag and drop, no form library.
- **Privacy.** Invented text only in tests, the preview, the screenshots and `docs/design.md` (for example "Sample household", "Kitchen", "Hallway"). Text fields set `autoComplete="off"` by default, so the browser doesn't keep typed system and rule names in its own form history.
- **No coupling.** Nothing in `frontend/src/forms/` imports from `api/`, `sections/` or `shell/`, and nothing calls the backend.
- `npm run check` passes.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `frontend/src/forms/fields.tsx` | New. The five fields and a private wrapper shared by them (label, control, error line). |
| `frontend/src/forms/FormError.tsx` | New. |
| `frontend/src/forms/Button.tsx` | New. |
| `frontend/src/forms/ListEditor.tsx` | New. |
| `frontend/src/forms/fields.test.tsx`, `FormError.test.tsx`, `Button.test.tsx`, `ListEditor.test.tsx` | New tests (below). |
| `frontend/src/forms/preview/FormsPreview.tsx`, `frontend/src/forms/preview/main.tsx`, `frontend/forms-preview.html` | New. The dev-only preview. |
| `frontend/src/forms/preview/FormsPreview.test.tsx` | New. One smoke test, so the preview can't rot. |
| `frontend/src/styles.test.ts` | New. Reads `styles.css` as text and checks the design rules a text check can hold. |
| `frontend/src/styles.css` | Form styles, added after the existing rules. The tokens and the base `.button` rules are now `main`'s (merged from #68 and others); `.button` gained only the `Button` part's selectors. `main`'s `.field` is a page's own labelled field, so the parts use `.field-box`. |
| `docs/design.md` | Colour table rows, the "Buttons" bullet, the new "Forms" part. |
| `docs/TODO.md` | New entries under a `## Systems framework (ML-02)` heading (created before "Chat core (ML-16)" if `main` doesn't have it by then). |
| `plan/issue-116-form-parts-screenshots/*.png` | Screenshots for the PR. Disposable, like this plan. |

Not changed: `README.md`, `docs/architecture.md`, `frontend/src/api/`, `sections/`, `shell/`, `App.tsx`, `fonts.ts` (no new weight is needed), `frontend/package.json`, `vite.config.ts`.

### Fields (`fields.tsx`)

```ts
interface FieldProps {
  label: string;
  error?: string;
}

type TextFieldProps = FieldProps & { value: string; onChange: (value: string) => void }
  & Omit<ComponentProps<"input">, "value" | "onChange" | "type" | "id" | "aria-invalid" | "aria-describedby">;
// TextArea: the same over ComponentProps<"textarea">.
// NumberField: value: number | null; onChange: (value: number | null) => void.
// SelectField: value: string; options: readonly { value: string; label: string }[].
// Checkbox: checked: boolean; onChange: (checked: boolean) => void.
```

- One private `Field` wrapper lays out label, control and error line, so the structure exists once. It makes the two ids with `useId()`.
- Markup for a field: a `div.field-box` holding `label.field-label`, the control with class `field-control`, then `div.field-error`. The checkbox differs: `div.field-box.checkbox` holds the input, then the label beside it, then the error line.
- The error line is a `<div>`, not a `<p>`: the existing rule `.card p` would turn a `<p>` muted. The same goes for `FormError`.
- `NumberField` reads `event.target.valueAsNumber` and passes `null` when it's `NaN`. It shows `""` for `null`. A half-typed number such as `-` reports an empty value, so the field passes `null` and React leaves the typed text alone.
- React 19 passes `ref` as an ordinary prop, so no `forwardRef`.

### `FormError.tsx` and `Button.tsx`

- `FormError`: `<div role="alert" className="form-error">`, always rendered. One message is plain text in a `<div>`; several are a `<ul>`.
- `Button`: `<button type="button" className="button" data-variant={variant} data-size={size} {...rest}>`. `data-*` attributes carry the variants, as `data-state` does in the Home status styles.

### `ListEditor.tsx`

```ts
interface ListEditorProps<T> {
  /** Names the list; shown above it. */
  label: string;
  /** Singular noun for the buttons' names, e.g. "item". */
  itemLabel: string;
  items: readonly T[];
  /** A stable key for each item. T10 generates item ids; they are never shown. */
  getKey: (item: T) => string;
  createItem: () => T;
  renderItem: (item: T, onItemChange: (item: T) => void, index: number) => ReactNode;
  onChange: (items: T[]) => void;
}
```

- Markup: `div.list-editor` with `role="group"` and `aria-labelledby` the label's id; the label; `ol.list-editor-rows` with one `li.list-editor-row` per item, keyed by `getKey`; then the add button. A row holds `div.list-editor-item` (the result of `renderItem`) and `div.list-editor-controls` (three small `Button`s).
- `onItemChange` replaces that one item and calls `onChange`.
- **Focus.** The parent owns the items, so the DOM changes one render after `onChange`. Each action stores what should have focus afterwards in a ref, and a `useLayoutEffect` applies it and clears it after every render:
  - move: the element that had focus (kept by reference). It's focused again if it's still in the document and isn't the active element. Browsers may drop focus when React moves a row's DOM node; jsdom may not, so this is also checked by hand.
  - add: the first focusable control in the row whose key is `getKey` of the new item.
  - remove: the first focusable control in the row now at the removed index, or the add button when there's none.
  "First focusable control" is the first `input`, `select`, `textarea` or `button` in the row that isn't disabled. The item's own controls come before the row's buttons in the DOM, so a row with no field falls back to its move-up button.
- **Keys.** One `onKeyDown` on each row's `li`. It acts when `event.altKey` is set, no other modifier is, and the key is `ArrowUp` or `ArrowDown`. It always calls `preventDefault()` and `stopPropagation()` for those keys. `preventDefault()` matters in two controls: it stops a number field from stepping its value, and it stops a `<select>` from opening (Alt+Down opens a select in Chromium on Windows).
- **Edge buttons** use `aria-disabled="true"` and return early in the click handler. They aren't `disabled`, which would drop focus when a moved row reaches the edge and would change the number of Tab stops.

### Preview

- `frontend/forms-preview.html` is a second HTML file beside `index.html`. It repeats `index.html`'s dark first paint and loads `src/forms/preview/main.tsx`, which imports `fonts.ts` and `styles.css` and renders `FormsPreview`.
- It's reached only under the Vite dev server, at `http://localhost:5173/forms-preview.html` (`npm run dev:ui`). `vite build` has `index.html` as its only entry, so the file isn't in `frontend/dist` and the backend never serves it.
- `FormsPreview` shows, inside `.card`s with short headings: each field empty, filled, with an error and disabled; the checkbox on and off; `FormError` with one and with three messages; the four buttons (main and other, normal and small) and a disabled one; a list editor with three rows; an empty list editor; a list editor nested two deep. The state is local `useState`, so the lists can be worked.
- If the URL has a hash that is the id of an element, `main.tsx` focuses it after the first render, so a focus state can be captured. The preview gives a few elements fixed ids for this.

### Screenshots

Taken from the preview with the real stylesheet and fonts, using a headless Chromium browser that's already installed (no dependency), for example:

```
msedge --headless --screenshot=<file>.png --window-size=1280,2400 http://localhost:5173/forms-preview.html
```

At least: the whole preview at 1280 wide; the whole preview at 800 wide (the window's smallest width); a field with focus; a field with an error and focus; a button with focus. The files go in `plan/issue-116-form-parts-screenshots/` and the PR description shows them through raw links pinned to the commit, so the links keep working after the files are removed at merge.

### Look (first draft)

All values are tokens or `rem`. The owner hasn't seen any of this.

| Part | Look |
|---|---|
| Label | Muted Geist, 15px, above the control with 8px between. |
| Text field, number field, select | 48px high, fill `--color-bg` (darker than the card), 1px `--color-outline` border, 12px radius, 16px padding left and right. Main text colour, Geist 16px, as typed (never lower-cased). Placeholder in muted. The select keeps the browser's own arrow and dark menu. |
| Text area | The same, with 12px padding above and below, three rows by default, resizable downwards only. |
| Width | A field fills its container up to 36rem. A number field is 12rem. |
| Checkbox | The browser's own box, 20px, `accent-color: var(--color-highlight)`, in a row at least 44px high. Its label sits to the right in main text, Geist 16px, because the label is what marks the control. |
| Focus | The existing highlight outline (2px, 4px offset). The form rules keep each control's own radius: the global `:focus-visible` rule sets a 2px radius, which would flatten a field's corners. |
| Error | The line is `--color-attention`, Geist 15px, 8px below the control. The control's border is `--color-attention`. |
| Form error line | `--color-attention`, Geist 16px. |
| Disabled | Muted text, `--color-line` border. Also for a move button marked `aria-disabled`. |
| Button | As `docs/design.md`: 1px outline, no fill, 12px radius, 52px high, lower-case JetBrains Mono 16px, 20px padding left and right (as `main`'s `.button`). Main: highlight outline and text. Other: `--color-outline` outline, main text. Hover: pointer cursor, and an "other" button's outline turns the main text colour. |
| Small button | The same at 44px high, 15px, 16px padding. Used by the list editor. |
| List editor | The label as a field label. Rows are divided by a 1px `--color-line` line, with 16px above and below. The item's fields fill the row; the three buttons sit to the right at the top and wrap below the fields when the row is narrow. The add button is below the last row. A nested list is inset by 24px, with no box around it. |

New class names start with `field` (the wrapper is `field-box`), `checkbox`, `form-error`, `button` or `list-editor`.

### Tests

All use `@testing-library/user-event` with the keyboard only (`tab()`, `keyboard()`); no test clicks. A small stateful wrapper in the test holds the items. Rows hold a `TextField` labelled "Name"; items are `{ id, name }` with invented names.

`fields.test.tsx`

- Each of the five is found by its label (`getByLabelText`) with the right role.
- Typing calls `onChange` with a string; the number field gives a number, and `null` when cleared; the select gives the chosen option's value; Space on the checkbox toggles it.
- With `error`: the control is `aria-invalid`, has the error as its accessible description, and the line is `aria-live="polite"`. Without: not invalid, and the description is empty. The line is the same element before and after an error appears.
- Two fields with the same label text get different ids.
- A passed `ref` reaches the control, and `disabled` and `placeholder` pass through.
- A text field has `autocomplete="off"` unless told otherwise.

`FormError.test.tsx`

- The `role="alert"` region is there with no messages and is empty; it's the same element after messages arrive; one message is shown; three are list items.

`Button.test.tsx`

- `type="button"` by default and `type="submit"` when passed; the variant and size attributes; Enter and Space call `onClick`; a disabled button doesn't.

`ListEditor.test.tsx`

- The group has the label as its name; rows appear in order; every button has the expected name.
- Add: Enter on the add button appends, and focus is on the new row's "Name" field. Also from an empty list.
- Remove a middle row: focus is on the "Name" field of the row that took its place. Remove the last row: focus is on the add button. Remove the only row: focus is on the add button.
- Move down by button: the order changes and focus is on the same row's move-down button. Move up likewise. Moving a row to the edge leaves focus on the pressed button, which is now `aria-disabled`; pressing it again changes nothing.
- Alt+Down and Alt+Up from the "Name" field: the order changes, focus is on the same input and its value is unchanged. Also from one of the row's buttons.
- Alt+Up on the first row and Alt+Down on the last: `onChange` isn't called and focus stays.
- Ctrl+Alt+Up and plain ArrowUp don't move anything.
- Alt+Down from a number field in a row moves the row and doesn't change the number.
- Nested: Alt+Down in an inner row moves the inner row only; at the inner edge the outer list doesn't change. Add, remove and move by button inside the inner list follow the same focus rules. Removing an outer row moves focus to the first field of the next outer row.

`FormsPreview.test.tsx`

- It renders, and shows one of each part.

`styles.test.ts`

- Reads `styles.css` as text (as the title test reads `index.html`). Hex colours appear only inside the `:root` block. `rgb(`, `hsl(`, `box-shadow`, `text-shadow`, `gradient` and `filter` don't appear. `--color-outline` and `--color-line` have the values in `docs/design.md`.

### Checks by hand (for the PR's manual testing table)

On the preview, in a real Chromium browser:

1. Tab through the whole page: every control is reached, in visual order, and each shows the highlight outline with its own corner radius.
2. In the three-row list, press Alt+Down twice in the first row's field, then Alt+Up: the row moves, the caret stays in the field, typing continues.
3. Alt+Down on a select inside a row moves the row and doesn't open the menu; Space opens it.
4. Move, add and remove with Enter on the buttons: focus lands as in requirements 8 to 10.
5. The same in the nested list.
6. Run in the page: every `input`, `select`, `textarea` and `button` has a height of at least 44px (the checkbox is measured by its row), and no element's computed font size is under 15px.
7. At 800 x 600 nothing overflows sideways.

### Alternatives rejected

- **A form library or a drag-and-drop library.** The issue rules out both, and §4 item 11 keeps the stack unchanged.
- **`disabled` on the edge move buttons.** A row moved to the edge would lose focus to `<body>`, breaking "focus follows the moved row".
- **`role="alert"` on each field error.** A save that fails on five fields would interrupt five times. A polite region per field reads them in turn, and the form error line is the one alert.
- **Rendering the error line only when there's an error.** A live region that's inserted together with its text often isn't read.
- **The list editor keeping its own items.** T10's draft store must own the definition, so a second copy would drift.
- **Index keys for rows.** React would reuse a row's DOM for another item, so typed text and focus would stay behind when a row moves.
- **A throwaway preview that isn't committed.** The look is expected to be reworked after the owner sees it (§6.7 item 46), and T9 to T26 each need the parts shown; rebuilding a harness each time costs more than one small dev-only file.
- **A preview section in the registry.** That would put a developer page in the owner's navigation and in the build.
- **Uploading screenshots as PR attachments.** The `gh` CLI can't attach images.
- **A frontend-conventions bullet and an `architecture.md` paragraph.** #115 was editing both at the same time (the conventions have since moved to `docs/conventions/frontend.md`). `docs/design.md` is the permanent home for this, and holds the "use these parts" rule.

## Acceptance criteria

- [ ] `frontend/src/forms/` exports `TextField`, `TextArea`, `NumberField`, `SelectField`, `Checkbox`, `FormError`, `Button` and `ListEditor`, as in requirements 1 to 13.
- [ ] Every field is found by its visible label in a test.
- [ ] A field with an error is `aria-invalid`, has the error as its description, and the error line is a live region that was already mounted.
- [ ] `FormError`'s alert region stays mounted with no messages.
- [ ] Component tests cover every add, remove and reorder path with the focus rules, flat and nested, using the keyboard only.
- [ ] Alt+Up and Alt+Down in an inner row never change the outer list.
- [ ] `styles.css` has `--color-outline` and `--color-line`, no raw colour outside `:root`, and no shadow, gradient or filled button. `styles.test.ts` holds this.
- [ ] On the preview, every control is at least 44px high and no text is under 15px (hand check 6).
- [ ] The preview opens under `npm run dev:ui` and isn't in `frontend/dist` after `npm run build`.
- [ ] `docs/design.md` has the token names and the "Forms" part, marked as a first draft the owner hasn't seen.
- [ ] `docs/TODO.md` has the entries listed under "Documentation".
- [ ] The PR description shows the screenshots, with invented text only.
- [ ] `frontend/package.json`, `frontend/package-lock.json`, `README.md`, `docs/architecture.md`, `frontend/src/api/`, `sections/`, `shell/` and `App.tsx` aren't in the diff.
- [ ] Tests written and passing, `npm run check` passes, and CI is green.
- [ ] Permanent documentation is updated (`docs/design.md`, `docs/TODO.md`).

## Design notes

### Documentation

`docs/design.md`:

- Colour table: `main` now has the `--color-outline` and `--color-line` rows. The uses gain "field borders" and "dividers between list rows, disabled controls".
- `main`'s "Fields (#68)" bullet and the `--color-line` row ("the border of a text field") describe the Lapse log and Chat fields, which differ from these parts (48px, filled, outline border). The "Forms" part has to say which is which.
- "Parts for later screens", "Buttons": add that it's built as `Button` in `frontend/src/forms/`, and the small size.
- New part "Forms", placed before "Don't", opening with: "First draft, built without a mockup. The owner hasn't seen it yet (see the screenshots in PR #<n>)." It holds the "Look" table above in the document's own style, plus three rules: use the parts in `frontend/src/forms/` and don't style a control anywhere else; reordering is by the move buttons and Alt+Up and Alt+Down inside a row; the preview's address, and that a screen with a new control adds it there.

`docs/TODO.md`, under "Systems framework (ML-02)":

- **Owner to review the form look.** It was built without a mockup. Screenshots are in PR #<n>; changes go in `styles.css` and the "Forms" part of `docs/design.md`.
- **The outline colour is faint as a field border.** By calculation it's about 3.0:1 against the field's fill and about 2.7:1 against the card. The label and the darker fill also mark a field. Decide with the look whether fields need a lighter border.
- **A moved row isn't announced.** Focus stays on the same control, so a screen reader says nothing after Alt+Up or Alt+Down. Add a status message if it's wanted.
- **Alt+Up and Alt+Down are local to list rows.** When the action registry (#49) is built, check they don't clash with a global shortcut and list them in its help.
- **Remove this section's "first draft" marks** once the owner has approved the look.

### Data shapes

No stored data and no API shape. The only contracts are the component props above. A field's `error` is meant for one `errors[].msg`, and `FormError`'s `messages` for `detail` or the messages that match no field; T10 decides which.

### Edge cases

- **Empty list.** The label and the add button only.
- **One row.** Both move buttons are `aria-disabled`. Removing it moves focus to the add button.
- **The parent ignores `onChange`.** The stored focus target is cleared on the next render either way, so a later unrelated render can't move focus.
- **The focused element is in a nested list inside a moved outer row.** The move was asked for on the inner row, so the outer one doesn't move (requirement 12). When the outer row is moved from its own field or buttons, the same "focus the element that had focus" rule applies.
- **A row whose `renderItem` shows no control.** Focus after an add or remove falls back to that row's move-up button.
- **Two list editors on one page.** Ids come from `useId()`, and row lookups stay inside the editor's own element, and for a nested editor inside its own rows only (direct children of its own `ol`), so an inner row with the same key as an outer one isn't picked.
- **Number field.** `1e3`, `-` and an empty field: whatever the browser reports as not a number becomes `null`. Whether a kind takes whole numbers only is that editor's choice through `step`; the server is the only validator.
- **Wheel over a focused number field.** The browser would step the value, so scrolling could change a number unnoticed. `NumberField` prevents it with a non-passive native `wheel` listener that acts only while the field is focused (React's `onWheel` is passive, so it can't). Decided in the PR #154 revision. Blurring the field instead was rejected: the page would scroll, but the caret would be lost, and with it typing and Alt+Up and Alt+Down (hard rule 7). The cost is that the page doesn't scroll while the pointer is over the focused field, which was already so when the wheel stepped the value. The caller's `ref` still reaches the control.
- **A long error message** wraps under the field and never widens it.
- **Text scale.** Heights are minimums (`min-height`), so larger text grows a control instead of clipping.

### Hazards

- **jsdom isn't a browser.** jsdom loads no stylesheet and may keep focus where a browser drops it when a DOM node moves. Hand checks 2 to 5 cover the browser; the layout effect restores focus whenever the active element differs.
- **`.card p` is muted.** Any `<p>` inside a card takes the muted colour. The parts use `<div>`, `<label>` and `<li>` for their text.
- **The global focus rule sets a radius.** See "Focus" in the look table.
- **`tests/test_api_ui.py`** requires the "UI not built" page's colours to be in `styles.css`. Don't rename or remove them.
- **A directory named `state`** is ignored by git anywhere in the tree, so nothing under `frontend/src/forms/` is called that.

## Open Questions

None block the work. Decisions the owner can overturn:

- ASSUMED: the look in the "Look" table is the first draft, shown by screenshots in the PR in place of a mockup beforehand (because an unattended run can't show the owner a mockup; scope §7 assumes the same). **(review)**
- ASSUMED: a dev-only preview page is committed (`frontend/forms-preview.html` and `frontend/src/forms/preview/`), outside the build and the navigation (because the screenshots need the parts rendered with the real stylesheet, the issue excludes any app page, and the look will be reworked after review). **(review)**
- ASSUMED: buttons get a small size, 44px high and 15px, for the list editor's row buttons (because three 52px buttons beside every 48px field would crowd each row; `docs/design.md` gives only the 52px button). **(review)**
- ASSUMED: fields are 48px high, fill their container up to 36rem, and typed text is Geist in the case it was typed (because `docs/design.md` sets only the 44px minimum, and lower case is for what the owner operates, not for names the owner writes). **(review)**
- ASSUMED: the first row's move up and the last row's move down stay focusable and are marked `aria-disabled` (because a truly disabled button would lose focus when a moved row reaches the edge).
- ASSUMED: after a removal, focus goes to the first field of the row that took the removed row's place, not to its remove button (because the issue says "the next row", and landing on a remove button would let a held Enter delete several rows with no confirmation).
- ASSUMED: after removing the last row, focus goes to the add button even when rows remain above it (because the issue says "the next row or the add button").
- ASSUMED: Alt+Up and Alt+Down are always taken by the innermost row, also at its edge and also on a select, which then opens with Space instead (because an outer row moving for a key pressed in an inner one would be a surprise, and the scope fixes these keys for any focus inside a row).
- ASSUMED: a field's error line is a polite live region that stays mounted, and the form error line is the only `role="alert"` (because "announced" has to hold when several fields fail at once without several interruptions).
- ASSUMED: no hint or help text, no required mark, no list-level error line and no "moved" announcement are built (because the issue lists none of them; hard rule 3). T10 adds what its editors turn out to need.
- ASSUMED: `NumberField` gives `number | null` and leaves `min`, `max` and `step` to each editor (because the definitions hold JSON numbers and the scope doesn't fix one number format for every kind).
- ASSUMED: text fields default to `autoComplete="off"` (because system and rule names are private and shouldn't land in the browser's form history).
- ASSUMED: screenshots are committed under `plan/issue-116-form-parts-screenshots/` and removed at merge together with this plan (because `gh` can't attach images to a PR, and links pinned to a commit keep working). The merge step's list of disposable files names only the plan file, so it has to be told about this folder.
- ASSUMED: the frontend conventions (now `docs/conventions/frontend.md`) and `docs/architecture.md` aren't changed by the build, and the "use these parts" rule lives in `docs/design.md` (because #115 was editing the same places at the same time).
- ASSUMED: the outline colour `#62676b` is used as the field border as the scope says, although it's close to the 3:1 line (because the owner approved the palette, and the label and darker fill also mark a field). It's listed in `docs/TODO.md` for the look review.
