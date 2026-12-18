# PR #237: the numbered one-key choice list

Issue #231 (T9 of epic #68). Plan: `plan/issue-231-choice-list.md`. Review: approved in round 1, nothing declined.

## 1. Criticality
Criticality: med

- Technical risk: med. The layout criterion (no sideways scroll at 800 x 600) and the visible focus and chosen states have no automated test that measures them, because the test environment has no layout; the tests only read two style rules. The code is otherwise small, isolated and well tested. No screen uses it, it stores and sends nothing, and reverting the PR would put everything right.
- Design decisions: low. Nothing the owner can see or do changes yet (§3).
- Considered higher: no.
- Criteria resting only on testing-table rows: 9, 10, 12, 13

## 2. What was built

### 2.1 The problem
Two coming features ask the owner to pick one option from a short list with one key: the prompt that asks for a reason (T10, #232) and the form that records a lapse and its cause (T11, #233). They will be built at the same time. Without a shared part, MILES would get two slightly different versions of one control. This PR builds it once. No screen shows it until those tasks land.

### 2.2 The list
The owner will see a muted question or label, then a row of outlined options that wraps when space runs out, each led by its number. One option can be chosen, shown by a thicker green outline and green text. Tab enters the list, arrow keys move the choice and Space chooses. Enter submits the form around it. Screen readers get a named group, and a hidden line says `Chosen: ...` even when the choice was made from elsewhere on the page. It's built on the browser's own radio buttons, so this keyboard behaviour isn't hand-written (`ChoiceList` in `frontend/src/activity/ChoiceList.tsx`).

### 2.3 The digit keys
The two features need digits in different places: the form only while it's open, the prompt anywhere on the page. So the list never listens for digits itself. Each feature attaches a ready-made handler where it needs it (`digitHandler` in `frontend/src/activity/keys.ts`). The handler leaves a key alone when the owner is typing in a field or holding Ctrl, Alt or the Windows key. That check is also available separately (`shouldIgnoreKey`), so the prompt can use it for its other keys.

### 2.4 Compared with the plan
The code matches the plan. The two permanent doc edits are still owed and are drafted in §6; they belong to the merge stage.

## 3. Design decisions
None takes effect in this PR, because nothing is mounted. These planner choices (`ASSUMED:`) will shape the reason prompt and lapse log, both new and not yet core:

1. **Arrow keys move and choose in one step**, and the whole list is one Tab stop. This is how browser radio buttons work. Separate buttons were rejected as more code with more ways to go wrong.
2. **Options are 44px high in a wrapping row**, not the design's 52px buttons in a column, so six causes fit the smallest window beside the other fields.
3. **The chosen option has a 2px green outline and green text**; text is 15px lower-case JetBrains Mono with a muted number. The thicker outline means colour isn't the only sign.
4. **A choice is announced** by the checked radio and the hidden `Chosen: ...` line.
5. **A pick moves focus only if focus was already in the list**, so a prompt never pulls the owner away from their work.
6. **Digits typed in any typing field, including date, time and number fields, go to that field.** Radio buttons, checkboxes, buttons, sliders, colour and file pickers don't block digits.
7. **Only 1 to 9 pick; 0 never does.** Shift isn't treated as a modifier. An option after the ninth would show a number that has no key; the planned lists have four and six.

## 4. Technical notes

- **For T10 (#232): a held digit repeats the pick.** That is harmless here because it sets the same choice again. The prompt sends on a pick, so it must guard against sending twice, or one answer could be recorded more than once.
- **For T10 (#232): don't send from `onChange`.** Arrow keys also call it, so the prompt would send the first option an arrow key reaches. Send from the digit handler, and decide separately how a keyboard choice is confirmed.
- **The handler consumes a digit only when it picks**, and never stops the event from travelling on, so the later shortcut system (#49) can still listen above it.
- **Small conflict with PR #154.** Both add `--color-outline` and `--radius-control` with the same names and values. Whichever merges second keeps one copy.
- The hidden-text styles apply only to this component, to avoid clashing with other open PRs. `README.md` doesn't change.
- No new dependency, setting, backend change or stored data.

## 5. Anything the human should check before merging

1. **The look review is still open.** Is a wrapping row of 44px options with a 2px green outline on the chosen one right? The screenshots are in the PR description. Merging first is safe, since no screen shows the list, but the answer is best settled before #232 and #233 use it.

## 6. Proposed doc changes (for the merge stage)

### 6.1 `docs/design.md`
In the colour table, replace the `Outline (later)` row with:

```markdown
| `--color-outline` | `#62676b` | Outline of secondary buttons and choice-list options. Too faint to be the only sign of a control, so the label stays in main text |
```

Under "Parts for later screens", add after **Buttons**:

```markdown
- **Choice list (#68):** for picking one of a few options with one key. A muted label, then outlined options in a wrapping row: 44px high, 12px radius, 15px lower-case JetBrains Mono, each led by its key number in muted text. The chosen option has a 2px highlight outline and highlight text.
```

### 6.2 `docs/architecture.md`
In the "where code goes" table, add after the `frontend/src/api/` row:

```markdown
| Parts of the activity history UI (#68) | `frontend/src/activity/`: the numbered choice list (`ChoiceList.tsx`) and its key helpers (`keys.ts`). The list doesn't listen for digits: the parent attaches `digitHandler`. Until #49, any other plain-key handling checks `shouldIgnoreKey` first |
```

### 6.3 `docs/TESTING_AND_EVALUATION.md`
Add a new section, "Manual Choice List Testing (dev/test-only)", at the next free number, with its contents entry. Use the helper and rows 1 to 11 from §7. Leave out rows 12 to 14, which are about this PR only. No existing rows are replaced, and the local setup section needs no change.

### 6.4 Files to remove
`plan/issue-231-choice-list.md` and `plan/issue-231-choice-list-screenshots/`. The PR description's image links point at a fixed commit, not the branch.

## 7. Manual testing for this branch

Start the app as in "Local verification setup", with no backend. Home's failed `/api/health` request is expected. No screen shows the list, so rows 1 to 10 use a helper that puts it on the page with invented text. Open `/` and run this in the page (DevTools console or the browser tool's JavaScript runner). Run it again after a reload. It should return `ready`:

```js
const src = await (await fetch('/src/main.tsx')).text();
const dep = (name) => src.match(new RegExp('"([^"]*/deps/' + name + '\\.js[^"]*)"'))[1];
const { createRoot } = await import(dep('react-dom_client')).then((m) => m.default ?? m);
const listSrc = await (await fetch('/src/activity/ChoiceList.tsx')).text();
const React = await import(listSrc.match(/"([^"]*\/deps\/react\.js[^"]*)"/)[1]).then((m) => m.default ?? m);
const { ChoiceList } = await import('/src/activity/ChoiceList.tsx');
const { digitHandler } = await import('/src/activity/keys.ts');
const h = React.createElement;
const options = ['Alpha', 'Bravo', 'Charlie', 'Delta', 'Echo', 'A longer synthetic label'].map((label) => ({ value: label, label }));
window.__mount = async (attach, width = '100%') => {
  window.__root?.unmount();
  if (window.__onKey) document.removeEventListener('keydown', window.__onKey);
  window.__onKey = undefined;
  document.body.innerHTML = '<div id="probe" style="padding:24px"></div>';
  function Probe() {
    const [value, setValue] = React.useState(null);
    const onKey = digitHandler(options, setValue);
    React.useEffect(() => {
      if (attach !== 'document') return;
      window.__onKey = digitHandler(options, setValue);
      document.addEventListener('keydown', window.__onKey);
    }, []);
    return h('div', { id: 'box', style: { width, display: 'grid', gap: 16 }, onKeyDown: attach === 'element' ? onKey : undefined },
      h('button', { type: 'button' }, 'Before'),
      h(ChoiceList, { label: 'Synthetic choice', options, value, onChange: setValue }),
      h('input', { 'aria-label': 'Note' }),
      h('input', { 'aria-label': 'Day', type: 'date' }));
  }
  window.__root = createRoot(document.getElementById('probe'));
  window.__root.render(h(Probe));
  await new Promise((r) => setTimeout(r, 100));
  return 'ready';
};
window.__state = () => {
  const a = document.activeElement;
  return JSON.stringify({
    chosen: document.querySelector('.choice-input:checked')?.value ?? null,
    status: document.querySelector('[role=status]').textContent,
    focus: a === document.body ? 'page' : a.getAttribute('aria-label') ?? a.textContent,
  });
};
window.__layout = () => {
  const faces = [...document.querySelectorAll('.choice-face')].map((f) => f.getBoundingClientRect());
  const box = document.querySelector('.choice-list-options');
  return JSON.stringify({
    options: faces.length,
    minHeight: Math.min(...faces.map((f) => f.height)),
    rows: new Set(faces.map((f) => Math.round(f.top))).size,
    sidewaysScroll: box.scrollWidth > box.clientWidth || document.documentElement.scrollWidth > innerWidth,
  });
};
window.__look = (n) => {
  const s = getComputedStyle(document.querySelectorAll('.choice-face')[n - 1]);
  return [s.borderTopWidth, s.borderTopColor, s.color, s.backgroundColor, s.outlineStyle].join(' | ');
};
'ready'
```

"Run" below means run in the page. `__mount` replaces the page with a fresh copy: a `Before` button, the list, a Note field and a Day date field. After each `__mount`, click nothing unless the row says so, and send key presses to the page itself. Run `cli` rows in Git Bash from the worktree root.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| 1. A named, numbered list with nothing chosen | Run `await __mount('none')` in the page, then `__state()` and `__look(2)` | Under the muted label `Synthetic choice` are six outlined options in lower-case monospace, each led by a muted number: `1 alpha` to `6 a longer synthetic label`. `__state()` returns `{"chosen":null,"status":"","focus":"page"}`. `__look(2)` returns `1px \| rgb(98, 103, 107) \| rgb(236, 236, 232) \| rgba(0, 0, 0, 0) \| none` | browser | ✅ auto: nothing chosen, focus on page, `__look(2)` exact; six numbered options `1 alpha` to `6 a longer synthetic label` seen; 0 console errors |
| 2. Tab, Space and arrow keys work without any digit handler | Run `await __mount('none')`. Press Tab twice, Space, Right arrow, Left arrow, Tab. Run `__state()` after each step from the second Tab on | Focus is `1 Alpha` with nothing chosen; Space chooses `Alpha`; Right chooses and focuses `Bravo`; Left goes back to `Alpha`. The last Tab leaves the whole list: focus is `Note` and `Alpha` stays chosen | browser | ✅ auto: all five steps as described; last Tab gives focus `Note`, `Alpha` still chosen |
| 3. Digits do nothing unless a parent attaches the handler | Run `await __mount('none')`. Press `2`, Tab, `2`. Run `__state()` | `{"chosen":null,"status":"","focus":"Before"}` | browser | ✅ auto: nothing chosen, focus `Before` |
| 4. A digit picks from elsewhere on the parent, without moving focus; `0` and a digit beyond the list do nothing | Run `await __mount('element')`. Press Tab, `2`, run `__state()`. Press `0`, then `7`, run `__state()` again | Both times `{"chosen":"Bravo","status":"Chosen: Bravo","focus":"Before"}` | browser | ✅ auto: both states exact: `Bravo` chosen, focus `Before` |
| 5. A digit picks with nothing focused when the parent listens on the page | Run `await __mount('document')`. Without clicking or pressing Tab, press `3`. Run `__state()` | `{"chosen":"Charlie","status":"Chosen: Charlie","focus":"page"}` | browser | ✅ auto: `Charlie` chosen, focus `page` |
| 6. Inside the list, focus follows a pick, so arrows continue from it | Run `await __mount('element')`. Press Tab twice, then `5`; run `__state()`. Press Right arrow; run `__state()` | First chosen `Echo` with focus `5 Echo`, then chosen `A longer synthetic label` with focus `6 A longer synthetic label` | browser | ✅ auto: `Echo` with focus `5 Echo`, then `A longer synthetic label` with focus `6 A longer synthetic label` |
| 7. Digits typed in a text or date field stay there | Run `await __mount('element')`. Press Tab three times (to the Note field), then `3`. Run `__state()` and `document.querySelector('[aria-label=Note]').value`. Press Tab, then `1`, and run `__state()` | Nothing is chosen either time (`"chosen":null`). The Note field holds `3`. Focus is `Note`, then `Day` | browser | ✅ auto: nothing chosen either time; Note holds `3`, focus `Note` then `Day` |
| 8. The mouse works too | Run `await __mount('none')`. Click the option `4 delta`. Run `__state()` | `{"chosen":"Delta","status":"Chosen: Delta","focus":"4 Delta"}` | browser | ✅ auto: `Delta` chosen by a real click, focus `4 Delta` |
| 9. Chosen and focused options are visibly different | Run `await __mount('element')`. Press Tab twice, then `5`. Run `__look(5)` and `__look(1)` | Option 5: `2px \| rgb(140, 196, 160) \| rgb(140, 196, 160) \| rgba(0, 0, 0, 0) \| solid`, with a second green outline around it. Option 1: `1px \| rgb(98, 103, 107) \| rgb(236, 236, 232) \| rgba(0, 0, 0, 0) \| none` | browser | ✅ auto: both `__look` values exact; second green outline seen around option 5 |
| 10. Options are 44px high and wrap instead of scrolling sideways | Run `await __mount('none', '700px')` then `__layout()` (700px is less than the room inside an 800px window). Then `await __mount('none', '300px')` and `__layout()` | `{"options":6,"minHeight":44,"rows":2,"sidewaysScroll":false}`, then the same with `"rows":4` | browser | ✅ auto: 700px gives 2 rows, 300px gives 4; 44px high, no sideways scroll |
| 11. The automated cases pass, including Ctrl, Alt, Meta, selects, editable text, two lists on one page, and Enter submitting a form | `npm --prefix frontend run test -- src/activity --reporter=verbose` | 2 test files and 44 tests pass; none fail | cli | ✅ auto: 2 files and 44 tests passed, 0 failed |
| 12. The shipped app is unchanged on screen | Open `/` without the helper. Run `document.querySelectorAll('[role=radiogroup]').length` | Home looks as before and the result is `0` | browser | ✅ auto: result `0`; Home shows only its expected backend error (502 on `/api/health`), 0 console errors |
| 13. Nothing is mounted and no dependency, backend or setting changes (this PR only) | `git diff --name-only origin/main...HEAD -- . ':!plan' ':!docs'` | Exactly: `frontend/src/activity/ChoiceList.test.tsx`, `frontend/src/activity/ChoiceList.tsx`, `frontend/src/activity/keys.test.ts`, `frontend/src/activity/keys.ts`, `frontend/src/styles.css` | cli | ✅ auto: exactly the five listed files |
| 14. The look suits MILES | Open the two screenshots in the PR description | The owner is happy with a wrapping row of 44px options and a 2px green outline on the chosen one | human | 👤 human |

### Verification run
- Commit: 1416c5d · Date: 2026-12-19 · Result: PASS
- ✅ 13 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)
- No GIFs were exported, because saving one is a file download that needs the owner's approval. The evidence is the recorded page state and the screenshots viewed during the run.

## 8. Ready to merge?

Yes, once Verify passes rows 1 to 13 and the docs in §6 are applied. No further changes are suggested on this branch. The two T10 notes in §4 belong in #232.
