# Manual Calendar Shortcut Testing (dev/test-only)

Covers Calendar's keys in the action registry, the palette and the `?` help (#313). The buttons themselves are covered in section 56 of [`TESTING_AND_EVALUATION.md`](../TESTING_AND_EVALUATION.md).

Set up as in section 55 of that file (the fake calendars). "Press" means a real key press. Use only the keyboard unless a row says to click. Rows 6 and 7 open the reason prompt with the `ask(id)` function from [`reason-prompt.md`](reason-prompt.md): run that page's console script on `/calendar` instead of `/`.

A script that sends keys must wait about 50 ms after Enter in row 1, because a key sent before Calendar has rendered is ignored.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | The keys work straight after the palette opens Calendar | Open `/`. Press Ctrl+K, type `go to cal`, press Enter. Press `d`, then `w` | Calendar shows today, then this week, with `week` marked | browser |
| 2 | The help lists them on Calendar | Open `/calendar` and press `?` | After `show keyboard shortcuts`: `show the day` `D`, `show the week` `W`, `show the previous day or week` `P`, `show today` `T`, `show the next day or week` `N`, `refresh the calendar` `R` | browser |
| 3 | No other screen lists or runs them | Open `/`, press `?`, press Esc, then press `d`. Do the same on `/chat` (without clicking the text box), `/hours` and `/nowhere` | None of the six rows is listed, and `d` changes nothing | browser |
| 4 | The palette runs them | Open `/calendar`, press Ctrl+K, type `next`, press Enter | The next week shows, as with the `next` button | browser |
| 5 | Nothing runs behind a dialog or while typing | Open `/calendar`, press `L`, then `n` and `d`. Move to the note field and type `dwptnr`. Press Esc | The week doesn't change. The note field holds `dwptnr` | browser |
| 6 | The reason prompt's `N` wins | Open `/calendar`, run `ask(7)`, click the `week` button, press `n` | The prompt's **Note** field opens with focus, and the week doesn't change | browser |
| 7 | Calendar's `n` comes back afterwards | After row 6, press Esc, then `n` | The prompt closes, then the next week shows | browser |
| 8 | The help fits a small window | Set the window to 800 x 600, open `/calendar` and press `?` | Every row can be reached, and `close` is visible or reachable by scrolling. Esc closes the dialog | browser |
| 9 | A held key acts once | Open `/calendar?view=week&date=2031-04-16`, hold `n` for 2 seconds, then release it | The heading becomes `21 to 27 April 2031` and stays there | browser |
| 10 | The automated tests pass | `npm --prefix frontend run test -- CalendarControls CalendarSources Commands` | Every test passes | cli |
