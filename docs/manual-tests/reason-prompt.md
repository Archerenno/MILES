# Manual Reason Prompt Testing (dev/test-only)

Covers the reason prompt in the shell (PR #279, issue #232). No feature calls it yet, so the browser rows open it from the browser console. The route that stores the answer is covered in [`activity-reason.md`](activity-reason.md).

**Setup.** Start only the UI dev server ("Local verification setup" in `docs/TESTING_AND_EVALUATION.md`), with **no backend**: every answer then fails with a 502, so nothing is stored. The browser's own network errors in the console are expected. For each browser row, load `/` afresh, open the browser's Network panel, and run this in its console:

```js
const main = document.querySelector("main");
let fiber = main[Object.keys(main).find((k) => k.startsWith("__reactFiber"))];
while (typeof fiber.memoizedProps?.value !== "function") fiber = fiber.return;
window.ask = fiber.memoizedProps.value;
const box = document.createElement("input");
box.type = "text";
box.setAttribute("aria-label", "Test box");
main.append(box);
```

It adds an empty **Test box** at the end of the page and the function `ask(id)`, which shows the prompt for an entry id. After calling `ask`, click an empty part of the page before pressing keys, unless the row says otherwise. "A reason request" means a `POST` to `/api/activity/<id>/reason`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Automated tests | `npm --prefix frontend test -- --run src/activity/ReasonPrompt.test.tsx` | Exit code 0, and every test passes | cli |
| 2 | Nothing shows until asked | Load `/`, wait for the page, then press `1` and `n` | No "Why?" strip appears, and no reason request is sent | browser |
| 3 | The prompt appears without taking focus | Click into **Test box**, then run `setTimeout(() => ask(7), 3000)` in the console and click back into **Test box** within 3 seconds | A strip appears at the bottom: "Why?", options 1 no time, 2 not feeling it, 3 wrong timing, 4 the rule is wrong, then the buttons "add a note" and "dismiss". **Test box** still has focus | browser |
| 4 | A digit answers at once | Run `ask(7)`, click an empty part of the page, press `2` | The strip closes. Exactly one reason request, to `/api/activity/7/reason`, with body `{"reason":"not_feeling_it"}` | browser |
| 5 | A failed send is silent | Look at the page and console after row 4 | The request failed with 502. The page shows no error, and the console holds only the browser's own network error, with no reason in it | browser |
| 6 | Typing is left alone | Run `ask(7)`, click into **Test box**, type `12n` | **Test box** holds `12n`, the strip stays, and no reason request is sent | browser |
| 7 | Modifiers are left alone | Run `ask(7)`, click an empty part of the page, press `Alt+1` | The strip stays, and no reason request is sent | browser |
| 8 | A note alone | Run `ask(7)`, click an empty part of the page, press `n`, type `Too tired`, press Enter | `n` opens an empty **Note** field with focus. Enter closes the strip and sends one reason request with body `{"note":"Too tired"}` | browser |
| 9 | Arrow keys choose but don't send | Run `ask(7)`, click into **Test box**, press Tab until an option has focus, press the right arrow, then Enter | The arrow outlines an option and shows the "send" button, with no request yet. Enter closes the strip and sends one reason request with the outlined reason | browser |
| 10 | `Esc` dismisses | Run `ask(7)`, click an empty part of the page, press `Esc`. Repeat, but press `n` and type `x` before `Esc` | The strip closes both times, and no reason request is sent | browser |
| 11 | The 30-second limit | Run `ask(7)`, click an empty part of the page and wait 31 seconds | The strip disappears by itself, and no reason request is sent | browser |
| 12 | The time stops while focus is inside | Run `ask(7)`, click an empty part of the page, press `n` and wait 40 seconds | The strip is still there | browser |
| 13 | A newer prompt replaces the old one | Run `ask(7)`, click **add a note**, type `old`, then run `ask(8)`, click an empty part of the page and press `1` | One strip shows, with no note field. One reason request, to `/api/activity/8/reason`, with body `{"reason":"no_time"}` | browser |
| 14 | No id, no prompt | Run `ask(null)` | No strip appears | browser |
| 15 | It outlives a section change | Run `ask(7)`, then click **Calendar** in the navigation | Calendar opens, and the strip is still at the bottom | browser |
| 16 | The look | Run `ask(7)` at 1280 x 800 and 800 x 600, then press `n` | The strip fits the MILES style in `docs/design.md` and looks clean, with and without the note | human |
| 17 | Holding `N` opens an empty note | Run `ask(7)`, click an empty part of the page and hold `n`. Release it, then type `nn` | The **Note** field opens, has focus and is still empty when `n` is released. After typing it holds `nn` | browser |
| 18 | Holding `N` to go back to the note adds nothing | Run `ask(7)`, click an empty part of the page, press `n`, type `plan`, click the option `no time`, then hold `n` | Focus returns to the **Note** field, which still holds `plan`. No reason request is sent | browser |
| 19 | Holding Enter on "add a note" doesn't send | Run `ask(7)`, click the option `no time`, press Tab until "add a note" is outlined, then hold Enter | The **Note** field opens empty, the strip stays, and no reason request is sent | browser |
| 20 | A key held to type in the note still repeats | Run `ask(7)`, click an empty part of the page, press `n`, then hold `x`. Then hold Backspace | Several `x`s appear, then several are deleted | browser |
