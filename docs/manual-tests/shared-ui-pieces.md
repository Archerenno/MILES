# Manual Shared UI Pieces Testing (dev/test-only)

Covers the row grid, the status message and the date helpers in `frontend/src/ui/` (PR #216, issue #194), the write queue and the error helper there (PR #345, issue #195), the dialog there, and the error message around every section (PR #348, issue #196). No screen uses the row grid, the write queue or the error helper yet, so there is nothing to try by hand for those three; the first Tasks screen (#198) adds those rows. The Systems pages use the status message: section 64 of [`TESTING_AND_EVALUATION.md`](../TESTING_AND_EVALUATION.md) covers it. Calendar uses the day arithmetic: sections 40, 55 and 56 of [`TESTING_AND_EVALUATION.md`](../TESTING_AND_EVALUATION.md) cover it.

Run the `cli` rows in Git Bash from the worktree root, after `npm run setup`. They need no server. For the `browser` rows, start the UI as in "Local verification setup" in that file. No backend is needed.

**The dialog setup.** No screen uses the dialog yet, so a script shows the real one. Open `/forms-preview.html` afresh and run this in the page. It returns `ready` and puts an **Open it** button at the top. Reload the page before each dialog row.

```js
(async () => {
  const dep = (n) => performance.getEntriesByType('resource').map((e) => e.name).find((u) => u.includes('/deps/' + n + '.js'));
  const { default: React } = await import(dep('react'));
  const { default: DOM } = await import(dep('react-dom_client'));
  const { Dialog } = await import('/src/ui/Dialog.tsx');
  const { DateField } = await import('/src/forms/fields.tsx');
  const { Button } = await import('/src/forms/Button.tsx');
  const h = React.createElement;
  function Demo() {
    const [open, setOpen] = React.useState(false);
    const [date, setDate] = React.useState('');
    const cancel = React.useRef(null);
    const shut = () => setOpen(false);
    return h('div', null, h(Button, { onClick: () => setOpen(true) }, 'Open it'),
      open && h(Dialog, { title: 'Delete this list?', initialFocus: cancel, onClose: shut },
        h(DateField, { label: 'Until', value: date, onChange: setDate }),
        h('div', { className: 'dialog-actions' }, h(Button, { onClick: shut }, 'Delete'), h(Button, { ref: cancel, onClick: shut }, 'Cancel'))));
  }
  const box = document.createElement('div');
  document.body.prepend(box);
  DOM.createRoot(box).render(h(Demo));
  return 'ready';
})()
```

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | The shared pieces pass their tests | `npm --prefix frontend run test -- src/ui; echo "exit $?"` | Every test in 7 files passes (117 at the time of writing) and the last line is `exit 0` | cli |
| 2 | Dates show and compare the same in any time zone, and a date that doesn't exist is refused | `for z in UTC Pacific/Kiritimati Pacific/Pago_Pago; do ZONE=$z node -e "process.env.TZ=process.env.ZONE;import('./frontend/src/ui/dates.ts').then(d=>{console.log(d.shortDate('2026-12-18','2026-12-18'), d.shortDate('2027-12-18','2026-12-18'), d.daysBetween('2026-12-18','2027-01-02'));try{d.shortDate('2026-02-30','2026-12-18')}catch(e){console.log(e.name+': '+e.message)}})"; done` | The same two lines, three times: `Fri 18 Dec Sat 18 Dec 2027 15`, then `RangeError: Not a real YYYY-MM-DD date: "2026-02-30"` | cli |
| 3 | The write queue keeps its promises: one write at a time in order, one "empty" after the last, a failure drops the rest, nothing is reported after the view closes | `npm --prefix frontend run test -- src/ui/useWriteQueue.test.tsx --reporter=verbose; echo "exit $?"` | 12 passed tests, no failed or skipped ones and no `Unhandled` error. They include `starts each write only after the one before it settles, in queued order`, `says it is empty once, after the last write`, `reports a failed write once, with its details, and drops the rest` and `handles a write that fails after an unmount, and drops the rest`. The last line is `exit 0` | cli |
| 4 | A failed call is turned into the right messages: under a field, in the status line, or the fixed sentence | `npm --prefix frontend run test -- src/ui/showError.test.ts --reporter=verbose; echo "exit $?"` | 15 passed tests and no failed or skipped ones. They include `puts each entry under the field with the same loc, and nothing in the status` and `shows the fixed sentence for a network failure`. The last line is `exit 0` | cli |
| 5 | The frontend conventions describe the write queue and the error helper | `grep -oE -e 'useWriteQueue\(\{' -e 'showError\(error, fieldLocs\)' docs/conventions/frontend.md` | Two lines: `useWriteQueue({`, then `showError(error, fieldLocs)` | cli |
| 6 | The dialog opens on the control the caller chose | Do the dialog setup. Focus **Open it** and press Enter | A dialog headed `Delete this list?` opens over a dimmed page, and **Cancel** has the focus | browser |
| 7 | `Tab` and `Shift+Tab` stay inside the dialog, and every part of the date field is reachable | Do the dialog setup. Focus **Open it**, press Enter, then press Tab seven times. Then press Shift+Tab seven times | Tab: four stops in the **Until** date field (its three parts and the calendar button), then **Delete**, **Cancel**, and the date field again. Shift+Tab gives the same stops backwards, ending on **Cancel**. Focus never reaches the page behind or the browser's toolbar | browser |
| 8 | `Esc` closes the dialog and focus returns | Do the dialog setup. Focus **Open it**, press Enter, then Esc | The dialog is gone and **Open it** has the focus | browser |
| 9 | Closing with a button returns focus too | Do the dialog setup. Focus **Open it**, press Enter, then Enter again on **Cancel** | The dialog is gone and **Open it** has the focus | browser |
| 10 | The dialog's controls are at least 44px high with text at least 15px | Do the dialog setup and open the dialog. Run in the page: `JSON.stringify([...document.querySelectorAll('dialog input, dialog button')].map(e=>[e.getBoundingClientRect().height,parseFloat(getComputedStyle(e).fontSize)]))` | Returns `[[48,16],[52,16],[52,16]]` | browser |
| 11 | A section that can't be shown gives a message, and the rest of the window stays | Open `/chat` at 800 x 600. Run in the page: `window.real = window.fetch; window.fetch = async () => new Response('null')`. Click `home`. Then run: `(()=>{const e=document.querySelector('main .reload-link');return e.getBoundingClientRect().height+' '+getComputedStyle(e).fontSize})()` | In place of Home: `Something went wrong`, `This page couldn't be shown.` and the link `Reload the page`. The navigation and the bottom line are still there. The script returns `44 16px` | browser |
| 12 | The section links still work after a failure, and the failed section is tried again | Directly after the row above, without reloading, run `window.fetch = window.real` in the page. Move to `hours` with Tab and press Enter. Then click `home` | Hours opens with its heading (without a backend also `Couldn't load hours.`, `Couldn't load days off.` and `Couldn't load the checklist.`). Home then shows its card again, without `Something went wrong` | browser |
| 13 | The reload link recovers the page | Do the row before last again, then click `Reload the page` | The page loads again and Home shows its card | browser |
| 14 | The look suits the owner, and the date order is the one the owner expects | Look at the **Date field** card on `/forms-preview.html` in the desktop window's browser engine (Edge on Windows), and at the screenshots in PR #348 | The owner approves the date field, the dialog and the message, or lists changes. The date shows in the order of the owner's own browser language | human |
| 15 | A held Enter opens the dialog once and presses nothing in it | Do the dialog setup. Focus **Open it**, hold Enter for 2 seconds, then release it. Then press Enter once | While Enter is held the dialog opens and stays open, with the focus on **Cancel**. The single press then closes it, and **Open it** has the focus | browser |
