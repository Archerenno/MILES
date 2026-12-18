# The numbered one-key choice list (issue #231, T9 of epic #68)

Base: `origin/main` at `213dd07`. Branch: `feat/issue-231-choice-list`. Scope: `plan/epics/issue-68-activity-history/scope.md` (§2.6, §2.7, §3.6, §3.7, §4).

## Problem statement

Two parts of ML-30 pick one option from a short numbered list with one key: the reason prompt (T10, #232, four reasons) and the lapse log (T11, #233, six causes). They are built in parallel. If each built its own list, MILES would get two versions of the same control and two sets of the same styles in `frontend/src/styles.css`.

This task builds the list once, with its styles, its key helpers and its `docs/design.md` entry, so T10 and T11 only use it. Nothing is mounted in the shipped UI by this task.

It serves the #1 goal through rule 7: answering a prompt or naming a lapse cause costs one key press.

## Requirements

### Functional

1. **Component.** `ChoiceList` in `frontend/src/activity/` shows a labelled group of numbered options. Each option shows its number (1, 2, ...) and its label. The parent owns the choice: it passes `value` (or `null` for none) and gets `onChange(value)`.
2. **Real controls.** Each option is a native radio input, so the group is reached by Tab, arrow keys move the choice between options, Space chooses the focused option, and Enter submits a surrounding form. The component adds no key handling of its own for these.
3. **Accessible name and chosen option.** The group has `role="radiogroup"` and is named by its visible label. The chosen option is exposed as the checked radio. A `role="status"` line inside the group, which stays mounted, says which option is chosen (`Chosen: <label>`), so a choice made by digit while focus is elsewhere is still announced. It is empty while nothing is chosen.
4. **Digit handler.** `digitHandler(options, onPick)` returns a key handler the parent attaches where it wants: as a React `onKeyDown` (the lapse log, on its dialog) or as a `keydown` listener on `document` (the prompt, only while it shows). On a digit `1` to `9` that matches an option, it calls `preventDefault()` and `onPick(value)`. On `0`, a digit beyond the list, any other key, or a key the ignore helper rejects, it does nothing and doesn't call `preventDefault()`.
5. **Ignore helper.** `shouldIgnoreKey(event)` returns true when Ctrl, Alt or Meta is held, or when the event's target is a text field, a `select`, a `textarea` or inside an editable (`contenteditable`) element. Otherwise it returns false. An `input` counts as a text field unless its type is `radio`, `checkbox`, `button`, `submit`, `reset`, `image`, `range`, `color` or `file`. So a digit typed in a date, time or number input is ignored, and a digit pressed on one of the list's own radios is not. Shift alone doesn't make it true.
6. **The component doesn't listen to the page.** `ChoiceList` adds no listener to `document` or `window` and no `onKeyDown` for digits. Digits do nothing unless a parent attaches the handler.
7. **Focus follows a pick only inside the group.** When `value` changes while focus is inside the group, focus moves to the chosen option, so arrow keys continue from it. When focus is outside the group, the component never moves it (the prompt must not take focus, scope §3.6).
8. **Styles.** In `frontend/src/styles.css`: outlined options at least 44px high, a visible focus state, a visible chosen state, wrapping so options never scroll sideways at 800 x 600.
9. **Design entry.** `docs/design.md` describes the part under "Parts for later screens".

### Non-functional

- **Keyboard first (rule 7).** Everything works without the mouse: Tab to the group, arrows or Space to choose, or one digit through the parent's handler. No shortcut is registered anywhere, because #49's action registry doesn't exist. No app-wide shortcut, action registry or page-level listener is added here.
- **Look (rule 8, `docs/design.md`).** Tokens only, no raw colours. No fill, shadow, glow or gradient. Text at least 15px. Contrast at least 4.5:1 for text and 3:1 for the focus outline. The chosen state doesn't rest on colour alone. The owner sees a screenshot before the look is settled.
- **Accessibility.** Named group, native radios, checked state, mounted status line, focus always visible.
- **Privacy.** Tests use synthetic labels only (for example "Alpha", "Bravo"). The component and helpers write nothing to the console. `private/` and `.env` are never opened.
- **Stack.** No new dependency, setting, worker or backend change. `frontend/package.json` and the lockfile don't change. No API call.
- **Size.** Small: two source files, two test files, one style block, two doc edits.

## Proposed implementation

### State of the base

`frontend/src/forms/` (#154), `frontend/src/ui/` (#216) and the write helper (#102) have **not** merged into `origin/main` at `213dd07`. So this task adds only the minimal styles and copies none of their components. If #154 has merged when the build starts, see "If #154 merges first" below.

### Files

| File | Change |
|---|---|
| `frontend/src/activity/keys.ts` | New. `shouldIgnoreKey`, `digitHandler`, the `Choice` type |
| `frontend/src/activity/keys.test.ts` | New |
| `frontend/src/activity/ChoiceList.tsx` | New. The component |
| `frontend/src/activity/ChoiceList.test.tsx` | New |
| `frontend/src/styles.css` | Two tokens and one block of `.choice-*` rules at the end of the file |
| `docs/design.md` | One bullet under "Parts for later screens"; the "Outline (later)" row names its token |
| `docs/architecture.md` | One row in the "where code goes" table for `frontend/src/activity/`, naming the choice list and the key helpers |

Nothing else changes. `Shell.tsx`, `App.tsx`, the registry and `Home.tsx` are not touched.

### `keys.ts`

```ts
export interface Choice<T extends string = string> {
  value: T;
  label: string;
}

/** The parts of a key event the helpers read. Both React's and the DOM's event fit. */
export interface KeyLike {
  key: string;
  ctrlKey: boolean;
  altKey: boolean;
  metaKey: boolean;
  target: EventTarget | null;
}

export function shouldIgnoreKey(event: KeyLike): boolean;

export function digitHandler<T extends string>(
  options: readonly Choice<T>[],
  onPick: (value: T) => void,
): (event: KeyLike & { preventDefault(): void }) => void;
```

- `shouldIgnoreKey` reads `event.target`, not `document.activeElement`, so it works the same on a React handler and a `document` listener. A target that isn't an `Element` gives false.
- Editable check: `target.closest("[contenteditable]")` with a value other than `"false"`. Don't rely on `isContentEditable`, which jsdom doesn't implement.
- The digit is read from `event.key` (so the number row and the number pad both work). Only a single character `1` to `9` counts.

### `ChoiceList.tsx`

```ts
interface ChoiceListProps<T extends string> {
  label: string;
  options: readonly Choice<T>[];
  value: T | null;
  onChange: (value: T) => void;
}
```

Markup:

```html
<div class="choice-list" role="radiogroup" aria-labelledby="{id}-label">
  <p class="choice-list-label" id="{id}-label">{label}</p>
  <div class="choice-list-options">
    <label class="choice">
      <input class="choice-input" type="radio" name="{id}" value="..." checked? />
      <span class="choice-face"><span class="choice-key" aria-hidden="true">1</span>{option label}</span>
    </label>
    ...
  </div>
  <p class="choice-list-status" role="status">Chosen: {label}</p>
</div>
```

- `useId` gives the radio `name` and the label id, so two lists on a page don't share a radio group.
- The number is `aria-hidden` and the radio's accessible name is `"1 {label}"` through `aria-label`, so a screen reader hears the key with the option.
- The radio input is visually hidden but stays focusable. The visible control is `.choice-face`, styled from the input's state with sibling selectors (`.choice-input:checked + .choice-face`, `.choice-input:focus-visible + .choice-face`). No `:has()` is needed.
- Requirement 7 is one effect on `value`: if the group contains `document.activeElement` and a radio is checked, focus that radio.
- At most 9 options get a digit. The type doesn't enforce it; both real lists have 4 and 6.

### Styles

Added to `:root`, with the same names and values #154 uses, so the later merge keeps one copy:

- `--color-outline: #62676b` (the "Outline (later)" value in `docs/design.md`)
- `--radius-control: 0.75rem` (the 12px button radius)

Rules (all new class names start with `choice`, which no open PR uses):

- `.choice-list`: a column with `--space-1` gaps. `.choice-list-label`: muted, `--font-size-small`.
- `.choice-list-options`: `display: flex; flex-wrap: wrap; gap: var(--space-1)`. Options wrap onto more rows and never scroll sideways.
- `.choice-face`: `min-height: 2.75rem` (44px), 1px `--color-outline` border, `--radius-control`, no background, `--color-text`, JetBrains Mono, `--font-size-small`, lower case by CSS, `overflow-wrap: anywhere`, pointer cursor. Hover: border in `currentcolor`.
- `.choice-key`: muted, with a small gap before the label.
- Chosen (`:checked + .choice-face`): highlight border and text, and the border is 2px (padding reduced by 1px so nothing shifts), so the state isn't shown by colour alone.
- Focus (`:focus-visible + .choice-face`): the app's focus outline (2px highlight, 4px offset) with `--radius-control` corners.
- `.choice-input` and `.choice-list-status`: visually hidden (1px clipped box, `position: absolute`), scoped to these two classes. No global utility class is added.

### Docs

- `docs/design.md`, "Parts for later screens": **Choice list (#68):** a muted label, then outlined options in a wrapping row, 44px high, 15px lower-case JetBrains Mono, each led by its key number in muted text; the chosen option has a 2px highlight outline and highlight text; used where one key picks one of a few options.
- `docs/design.md`, colour table: "Outline (later)" becomes `--color-outline`.
- `docs/architecture.md`: the row for `frontend/src/activity/`, saying a parent attaches `digitHandler` itself and that any plain-key handling before #49 uses `shouldIgnoreKey`.

### Tests

All with `@testing-library/user-event`, keyboard only, synthetic options. A small test wrapper holds the state and attaches `digitHandler`, once as `onKeyDown` on a wrapping element and once as a `document` listener, because those are the two ways the parents use it.

`ChoiceList.test.tsx`:
- The group is found by `getByRole("radiogroup", { name })`.
- Tab reaches the group; an arrow key moves the checked radio; Space chooses the focused one.
- A digit checks the matching radio (both attachment styles), and the status line reads `Chosen: <label>`.
- A digit beyond the list, and `0`, change nothing.
- With no handler attached, a digit changes nothing (requirement 6).
- A digit typed into a text field next to the list changes nothing and the character lands in the field.
- A digit pressed while a radio of the list has focus picks, and focus moves to the chosen radio; a digit pressed with focus outside the group leaves focus where it was.
- Two lists on one page keep separate choices.
- Nothing is written to the console (spy on `console` methods).

`keys.test.ts`:
- `shouldIgnoreKey` is true for a focused text input, date input, `textarea`, `select`, an element inside `contenteditable`, and for Ctrl, Alt and Meta each.
- It is false for `body`, a button, a link, a radio, a checkbox, `contenteditable="false"`, and Shift alone.
- `digitHandler` calls `preventDefault` only when it picks.

Stylesheet check (same approach as the background-colour test in `App.test.tsx`, reading `src/styles.css` from disk): the `.choice-face` rule has `min-height: 2.75rem` and `.choice-list-options` has `flex-wrap: wrap`. jsdom has no layout, so the real 800 x 600 check is the screenshot below.

**Verify early:** the arrow-key test relies on `user-event`'s emulation of native radio arrow keys with a controlled React radio. If it doesn't drive `onChange`, check the behaviour in the real browser first; only if the browser also fails, add an explicit arrow handler on the group. Don't add one just to satisfy jsdom without recording why.

### Screenshot for the owner

Mount two lists (four and six synthetic options, one with a choice made, one focused) in a local harness, for example temporarily in `Home.tsx` under `npm run dev:ui`, at an 800 x 600 window. Attach the screenshot to the PR, then discard the harness. **The harness is never committed**, and the PR diff must show no change to `Home.tsx`.

### If #154 merges first

Re-check `origin/main` when the build starts. If `frontend/src/forms/` is there: drop the two token additions (they exist), keep the `.choice-*` rules, and reuse its tokens. `Button` is not used for the options, because they are radios; nothing else from `forms/` is needed. If #154 merges after this PR, the only conflict is the two identical token lines and the design table row.

### Alternatives rejected

- **Buttons with `role="radio"` and a hand-written roving tabindex.** More code and more ways to get arrow keys, Space and announcements wrong than native radios, which give them for free and submit a form on Enter (the lapse log's "digit, Enter").
- **Plain buttons that act on click.** Fits the prompt's "answer at once", but not the lapse log, where a digit only picks and Enter saves. A controlled choice serves both: the prompt sends from its own digit handler.
- **The component listens for digits itself.** The issue forbids it; the two parents need different scopes, and #49 will own page-level keys (hazards 28, 37).
- **A hook such as `useChoiceKeys` that attaches to `document`.** That is the prompt's page-level listener, which belongs to T10.
- **A global `.visually-hidden` class.** Likely to be added by another open PR too; scoped rules avoid the duplicate.
- **52px options, as the design's buttons.** Six causes plus a day, a time, a note and two buttons must fit a 600px-high window, and the prompt is a slim strip. 44px is the design's minimum for controls.
- **Waiting for #154.** No merge date (hazard 13).

## Acceptance criteria

- [ ] `ChoiceList`, `digitHandler`, `shouldIgnoreKey` and `Choice` are exported from `frontend/src/activity/`.
- [ ] A digit picks the matching option through an attached handler; a digit beyond the list and `0` do nothing; arrow keys move the choice; the chosen option is a checked radio and is named in a mounted `role="status"` line.
- [ ] `shouldIgnoreKey` is true for a focused text field, a `select`, a `contenteditable` element and each of Ctrl, Alt, Meta, and false otherwise (cases listed under Tests).
- [ ] The group has an accessible name.
- [ ] With no handler attached, digits do nothing; the component adds no `document` or `window` listener.
- [ ] Focus is never moved when it is outside the group.
- [ ] Options are at least 44px high, outlined, with visible focus and chosen states, using tokens only; they wrap and don't scroll sideways at 800 x 600 (screenshot at that size attached to the PR).
- [ ] Nothing is mounted in the shipped UI; the PR diff has no harness and no change to `Shell.tsx`, `App.tsx`, `Home.tsx` or the registry.
- [ ] No change to `frontend/package.json`, the lockfile, the backend or any setting.
- [ ] Tests are keyboard only, use synthetic labels, are written and passing; `npm run check` passes; CI is green.
- [ ] Permanent docs updated: `docs/design.md` (the part and the token) and `docs/architecture.md` (the directory).

## Design notes

**Data shapes.** `Choice<T> = { value: T; label: string }`. `value` is what the parent stores or sends; `label` is what is shown. The digit is the option's position, starting at 1, not part of the data.

**How the two parents use it** (for T10 and T11, not built here):

| | Lapse log (T11) | Reason prompt (T10) |
|---|---|---|
| Handler attached | `onKeyDown` on the dialog | `keydown` on `document`, only while the prompt shows |
| `onPick` | sets the cause; Enter saves | sends the reason at once and closes |
| Ignore rule | the same `shouldIgnoreKey`, built into `digitHandler` | the same; T10 also uses it for `N` and `Esc` |

**Edge cases.**
- `value` not among the options: no radio is checked and the status line is empty.
- Empty `options`: the group renders with its label and no options.
- More than 9 options: the tenth onward shows its number but has no key.
- Shift plus a digit gives a symbol in `event.key`, so it never picks.
- A held digit repeats the same pick, which is harmless for a controlled value.
- A digit while a radio of the list has focus picks, because a radio isn't a text field.
- `StrictMode` double effects: the focus effect is idempotent.
- Long labels wrap inside the option (`overflow-wrap: anywhere`).

**Hazards carried from the scope.** 29: no automated test covers appearance, so the look rests on the screenshot and the owner's review. 28 and 37: #49 will replace the digit handling; keeping it in two small exported functions makes that a small change.

## Assumptions

Marks: **[behaviour]** changes what the owner sees or does. None changes security, permissions or stored data.

1. **[behaviour]** ASSUMED: options are native radios in a `radiogroup`, so the group is one Tab stop and arrow keys both move and choose (because that is the standard keyboard pattern, and the issue asks for real focusable controls and arrow keys).
2. **[behaviour]** ASSUMED: options are 44px high in a wrapping row, not 52px buttons in a column (because both parents must fit small spaces at 800 x 600, and 44px is the design's minimum).
3. **[behaviour]** ASSUMED: the chosen option has a 2px highlight outline and highlight text, and options are 15px lower-case JetBrains Mono with a muted number (because they are controls the owner operates, and colour must not be the only sign). The owner's screenshot review may change it.
4. **[behaviour]** ASSUMED: "announced" means the checked radio plus a visually hidden `role="status"` line reading `Chosen: <label>` (because a pick by digit from outside the group changes an unfocused control, which a screen reader wouldn't otherwise report).
5. **[behaviour]** ASSUMED: a pick moves focus to the chosen option only when focus is already inside the group (because the prompt must never take focus, while arrow keys should continue from the chosen option).
6. **[behaviour]** ASSUMED: date, time, number and every other typing input count as text fields for the ignore helper; only radio, checkbox, button-like, range, colour and file inputs don't (because digits are typed into the lapse log's day and time fields).
7. **[behaviour]** ASSUMED: only `1` to `9` pick, `0` never does, and Shift isn't a modifier for the helper (because the issue names Ctrl, Alt and Meta, and the lists have 4 and 6 options).
8. ASSUMED: the digit handler always applies the ignore helper, for both parents (because scope §3.6 and §3.7 both leave keys in text fields alone; "from anywhere on the page" describes where the prompt attaches it).
9. ASSUMED: `digitHandler` calls `preventDefault()` when it picks and never stops propagation (because the digit is consumed, and #49 may later listen above it).
10. ASSUMED: #154 hasn't merged, so two tokens are added with #154's names and values and none of its components is copied (because of scope assumption 35 and hazard 13).
11. ASSUMED: the visually hidden rules are scoped to the component's classes (because a global utility would likely collide with another open PR).
12. ASSUMED: `docs/architecture.md` gets one row for the new directory and `README.md` isn't changed (because T10 documents the hook there, and this task ships nothing a section calls yet).
13. ASSUMED: the part is described under "Parts for later screens" without a "not yet confirmed" heading (because the issue names that section; the PR's screenshot is the owner's review).

## Open Questions

None blocks the build. For the owner's look review on the PR: is the 44px wrapping row with a 2px highlight outline for the chosen option the right look (assumptions 2 and 3)?
