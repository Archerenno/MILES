# Manual Calendar Week Structure Testing (dev/test-only)

Covers the boxed week and day views (#394). The rest of Calendar is in sections 55 to 57 of [`TESTING_AND_EVALUATION.md`](../TESTING_AND_EVALUATION.md).

Set up as in section 55 of that file (the fake calendars, whose events all fall in the current week).

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Each day is its own box with a distinct header | Open `/calendar` | Seven equal columns, Monday to Sunday, 8px apart, each with a thin grey border and rounded corners down to the bottom of the card. Each header has the weekday in grey over the day number in wide letters, above a divider | browser |
| 2 | Today is clear at a glance | Open `/calendar` | Today's header is filled green with dark text and says `· today`, and its whole box has a green border. No other box is green | browser |
| 3 | A week without today highlights nothing | Open `/calendar?date=2031-04-01` | No header is filled, no box has a green border and every day says `No events` | browser |
| 4 | All-day events span their days in a shared strip | On `/calendar`, look between the headers and the timed events | `Harbour inspection visit` is one grey bar from Tuesday to Thursday. Bars that overlap are on separate lines. A divider closes the strip across all seven columns | browser |
| 5 | Timed events are solid blocks, and free ones are dashed | On `/calendar`, look at `Lamp room stand-up` and `Held for brass polishing` | The first is a dark block holding its time, title and `work`. The second has a dashed outline, no fill and a grey title, and says `free` | browser |
| 6 | Long titles wrap in a block and are cut in a bar | Set the window to 800 x 600 and open `/calendar` | The title starting `Quarterly review of the lighthouse` wraps in full. A title too long for its bar ends in an ellipsis. Nothing scrolls sideways | browser |
| 7 | A day that doesn't fit scrolls | At 800 x 600, scroll to the bottom of `/calendar` | Every event can be reached, the boxes grow with the longest day, and the command line stays in view | browser |
| 8 | The source status has its own panel | Open `/calendar` | A small outlined panel at the bottom left, below the boxes, with one line per source | browser |
| 9 | The day view matches | Open `/calendar?view=day` | One box with today's green header and border, the all-day events as grey blocks above a divider, then the timed blocks with every detail | browser |
| 10 | A day opens from anywhere on its header | Open `/calendar`, then press Tab to a day header and press Enter | The focus outline goes around the whole header, today's included, and Enter opens that day | browser |
| 11 | The look matches the approved design | Open `/calendar` and `/calendar?view=day` at your usual window size and at 800 x 600 | You're happy with the boxes, the today highlight, the bars, the blocks and the panel | human |
