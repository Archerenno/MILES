# MILES visual design

Dark, technical and very clean, with lots of empty space. The owner cares a lot about this: polish is worth extra work. Every screen follows these rules. Show the owner a mockup or screenshot before settling a new screen's look.

## Colour

One dark theme. Use the custom properties in `frontend/src/styles.css`, never raw values.

| Token | Value | Use |
|---|---|---|
| `--color-bg` | `#1a1b1d` | The page. Repeated in `frontend/index.html` |
| `--color-card` | `#232527` | Cards, and the command line |
| `--color-text` | `#ecece8` | Main text |
| `--color-muted` | `#a0a3a5` | Secondary text, labels, times, inactive sections |
| `--color-highlight` | `#8cc4a0` | Current section, the block after the wordmark, progress, main button, focus outline, prompt |
| `--color-attention` | `#f08a4b` | Warnings and debt only, never decoration |
| `--color-outline` | `#62676b` | Outline of secondary buttons and choice-list options, field borders. Too faint to be the only sign of a control, so the label stays in main text, or above the field |
| `--color-line` | `#3a3d40` | Dividers inside cards and between list rows, empty parts of meters, outlines of disabled controls, the border of Chat's text field |

The "UI not built" page in `src/miles/api/ui.py` is the exception: it repeats the values and uses system fonts, because the stylesheet and the bundled fonts are in the missing build. A backend test fails if its colours aren't in `styles.css`.

Text needs a contrast ratio of at least 4.5:1, and focus outlines 3:1.

## Type

- **JetBrains Mono, lower case:** what the owner operates: the wordmark, navigation, buttons and command line. Also clock times standing on their own, so digits line up, and the timer's label. Key names such as `Ctrl K` keep their capitals.
- **Michroma:** what MILES says: page headings, tile headings and big numbers. It has one weight and is very wide, so never use it for lists of task names or running text.
- **Geist:** everything else, including task names in lists.
- Body is 16px and nothing is under 15px. Page headings are 24 to 34px, tile headings 15px, big numbers 42px or more. Import only the weights in use, in `frontend/src/fonts.ts`. The fonts are bundled (`@fontsource/*` packages), so nothing loads from the internet. The build holds every language subset, but the browser fetches only what a page needs.
- Lower case is CSS only. Write "MILES", "Home" and "Mark done" in the markup.

## Layout

- Sections run along the top. Content sits in cards (`.card`) with a 16px radius.
- 24px around the page, 16px between cards, 24 to 40px inside them. When in doubt, leave more space.
- A lone card fills the window, even with little in it.
- The wordmark isn't a link, because Home is already first in the navigation and a link would add a Tab press. The block after it doesn't blink.
- Controls are at least 44px high.

## Desktop window

- The title is `MILES`. The window opens at 1280 x 800 and can't be smaller than 800 x 600, so every screen must work at that size.
- Its background is the value of `--color-bg`, so it's dark before the page appears. `src/miles/desktop.py` repeats the value, and a test fails if the two differ.
- Windows draws the frame and the title bar. The bar follows the Windows setting for apps, light or dark, so it's light above the dark page when Windows apps are set to light. The window, taskbar and shortcut icon is `frontend/assets/miles.ico`, drawn from `miles.svg` beside it: the navbar's green block on a dark rounded tile. The owner hasn't decided yet on a dark bar (see `docs/TODO.md`).
- No script makes `miles.ico`. If the logo, `--color-bg` or `--color-highlight` changes, redraw both files; `tests/test_app_icon.py` fails until they match. Each size (16 to 256 px) is drawn on whole pixels so the bar stays sharp. The tile is there because the green alone is too faint on a light taskbar. A browser tab shows no MILES icon: that was left out of #362 as an assumption.

## Parts for later screens

From the mockup the owner approved on 2026-12-14. The owner called it a first draft, so expect small refinements.

- **Main card:** a small highlight line in Geist, such as "Now, until 11:00", then the current task as a page heading in Michroma.
- **Buttons** (`.button`): a 1px outline with no fill, 12px radius, 52px high, 16px lower-case JetBrains Mono. The main action has a highlight outline and text. Others have the outline colour and main text. A pressed toggle (`aria-pressed`) has a 2px highlight outline and highlight text. A single-key shortcut is shown after the label in muted text (`.button-key`). Built as `Button` in `frontend/src/forms/`, which also has a small size (44px high, 15px text) for the buttons in list rows and beside 44px fields.
- **Choice list (#68):** for picking one of a few options with one key. A muted label, then outlined options in a wrapping row: 44px high, 12px radius, 15px lower-case JetBrains Mono, each led by its key number in muted text. The chosen option has a 2px highlight outline and highlight text.
- **Dialog (#68):** the native `<dialog>`, modal, opened only by the owner. A card with no border over a page dimmed with the background colour, at most 42rem wide, 24px inside. A Michroma heading (18px), the fields 16px apart, then the buttons in a row, the main action first. An error is a line in the attention colour above the buttons. `Esc` closes it and focus returns to what opened it.
- **Fields (#68), in the lapse log and the days off card only:** a muted 15px label above an outlined native input: 44px high, 12px radius, no fill. Say "(optional)" in the label of a field that may be left empty.
- **Header button (#68):** "Log a lapse" follows the sections: a `.button` cut to the 44px and 15px of the navigation beside it, with a muted line after it that says what came of the last save.
- **Prompt strip (#68):** how MILES asks something without stopping the owner, such as why something was skipped. A slim card along the bottom of the window, under the section, held in view over long content with a strip of page above it. Inside: a choice list, then the buttons at the right, 44px high like the options: `add a note` `N`, `dismiss` `Esc`, and `send` `Enter` (the main action) once there is something to send. A note opens as a full-width field, 44px high with a 1px outline, under a muted label. The strip never takes focus, isn't modal, and goes away after 30 seconds unless focus is inside it.
- **Tiles:** a muted Michroma heading, then a big Michroma number, then an optional small meter or note.
- **Timer:** a ring of 60 thin ticks, with the time left in highlight and the rest in the line colour. The minutes sit in the middle in Michroma (64px), with a muted JetBrains Mono label below.
- **Lists:** a muted JetBrains Mono time, then the task name in Geist, with line-coloured dividers.
- **Command line (#49):** a slim card along the bottom of every screen, 44px high, with a green `>` prompt and a muted `Ctrl K` hint. It stays in view over long content.
- **Timer line (#293, not yet confirmed by the owner):** a card of the same height to the left of the command line, on every screen, in small lower-case JetBrains Mono. Muted "timer idle" with "Alt S start", or "timer unavailable"; or the on-task minutes and seconds in text colour, then the state in muted words. From 15 minutes the time and "15 min reached" are in highlight. A run left going is one line in the attention colour with when it began and "Alt S fix". A failed action adds a muted "timer action failed", which takes the place of when a flagged run began. Key names keep their capitals.
- **Checklist before a work block (#295, not yet confirmed by the owner):** a Dialog headed "Before you start", with a checkbox for each item, then "Start" and "Cancel", each showing its key. A long list scrolls inside the dialog, so the heading and buttons stay in view, and long words wrap.
- **Timer warning (#341, not yet confirmed by the owner):** a card near the top of the window, at most 28rem wide, with a strip of page colour around it. Unlike a Dialog it opens by itself, takes no focus and dims nothing. The heading and the time left are Michroma in the attention colour. Only its `close` button or `Alt W` closes it.
- **Command palette and shortcut help (#49):** dialogs. The palette sits near the top: a `>` field over a list of 44px lower-case JetBrains Mono rows, each with its shortcut muted at the right, and the selected one outlined in highlight. The help is the same rows with dividers, and a `close` button.

## Chat (proposed in #17, not yet confirmed by the owner)

The owner hasn't approved this look. It was merged as a proposal, to adjust after using it.

- **Layout:** one card filling the window, with the page heading, the conversation and the text box at the bottom. Only the conversation scrolls, and it opens at the newest message.
- **Message row:** not a bubble. A muted lower-case JetBrains Mono line with the speaker and the time, then the text in Geist with line breaks kept. Rows are separated by space, not fills. Plain text only.
- **Advisory label:** "advisory" in muted lower-case JetBrains Mono beside "miles", with the description "Reasoned from your rules text, not checked by the rules engine." Not in the attention colour.
- **Headings used:** one muted line under a reply, "from: ...". A list over 48 characters is cut at a word with an ellipsis, and the line is then a toggle ending in an underlined "more" in JetBrains Mono. Open, it shows the whole list on as many lines as it needs and ends in "less". Every reply starts closed. A long list adds one Tab stop, so from the text box Shift+Tab reaches the newest reply's list before older replies and "clear chat". If files were skipped, a second muted line follows the list, closed or open, or stands alone on a reply with no sources: "2 files left out: ...".
- **Waiting reply:** a muted "MILES is thinking…" line above the text box. A failure takes its place in the attention colour.
- **Text field:** Geist 16px, no fill, a 1px line-colour border with a 12px radius, two lines high, with a visible label and the highlight focus outline. Ctrl+Enter sends, or takes words for an answer; Enter starts a new line.
- **Button:** "send" is the main outlined button ("Buttons" above), to the right of the text field. Disabled, it has a line-colour outline and muted text. With no key it stays usable while the box holds an answer, as answering needs none. It reads "next" while the box holds one of several answers, and is greyed out while the box is off.
- **Spend line:** shown only from 80% of the cap, with nothing in its place below that. To the right of the heading, small Geist in the attention colour: "NZ$24.00 of NZ$30 this month (estimated). Close to the cap: 80% used.", then a muted "updated 07:12", the time the figure was last read. At the cap it says replies are shorter, or that MILES is paused until next month.
- **Meter:** 4px high and 12rem wide under the spend line, highlight for the used part and line colour for the rest, with an accessible name and value.
- **Notices:** plain lines in main text above the text field, not pop-ups: no key, a key that looks wrong, and a system document MILES can't use.
- **Waiting question (#107):** one panel directly above the text field, after a line-colour divider, showing one question at a time, the oldest first. No other waiting question shows anywhere. A JetBrains Mono line has "waiting for your answer" in the highlight colour and, with several, "question 1 of 3" at the right; then the prompt in Geist. Below the choices or the prompt is one footer: small "previous question" and "next question" buttons (with several), and beside them a muted line of the keys that work right now, on as many lines as it needs.
- **Choices (#107):** one to a line, each led by its position in square brackets, such as `[1] 2 blocks`, and written the same way everywhere. The last is always "Other". When they don't all fit, only the list scrolls, and it keeps the highlighted one in sight. The highlighted one has a `›` mark and a 1px highlight outline (2px while the list has focus), so colour is never the only sign. A chosen but unsent one says "picked, not sent" at the right, and "Other" says "words taken, not sent".
- **Keys (#107):** Up and Down move the highlight and Enter chooses; a number chooses at once. While choices show, the text field is off: one line, dashed. "Other" turns it on with the focus; Up from the very start of the field goes back. With several questions, Left and Right go back and forward, in the field only when the caret can't move that way. Esc writes to MILES, and Esc again on an empty field returns. In the field, whatever it holds, Ctrl+Enter sends or takes the words and Enter only starts a new line, so the keys line there names Ctrl+Enter. An Enter that began outside the field, or is pressed twice quickly after a choice or a button, adds no line to it. On the choices and the check a held key chooses, moves or sends only once. Keys pressed while an answer is on its way, and the second click of a double click, do nothing; a number held since it chose types nothing into the field. With words in the field the keys line says where the caret must be: "at the start: ↑ choices, ← previous · at the end: → next". While paused the choices are muted; after Esc a click still chooses. When a dialog closes and nothing has the focus, it goes to the choices, the check or the field, whichever the keys act on. Page Up and Page Down still scroll the conversation. Paused, a question that doesn't all show ends the keys line with "Shift+Tab reads the question." "Try again" and "clear chat" keep the focus when a question arrives.
- **Check before sending (#107):** with several questions, the panel then lists each prompt with "Your answer: ...", "Your own answer: ..." or "No answer, so it stays waiting.", with "send 2 answers" (main) and "back". Only the list scrolls. For half a second after it comes up, Enter and "send" do nothing.
- **Field label (#107):** "Message to MILES" in muted text; otherwise in the highlight colour, cut to one line: "Answering: " or "Your own answer to: " and the question, "Choose an answer above", "Check your answers above", or "No longer waiting, so nothing is sent: " and the question.
- **Resolved question (#107):** a row among the messages: "miles", the time, the prompt, then "Your answer: ...", "Your own answer: ..." or "Timed out, so the default was used: ...". An answer of several lines keeps them. A question that stops waiting unanswered also gets a plain line above the panel saying so.
- **Fitting (#107):** the question, the buttons and the keys line stay in sight. The conversation gives up its room first, then the list of choices or answers scrolls, and the panel itself only if even that isn't enough. A question over 6 lines (3 under 700px high), or with no room to show, scrolls by itself from its top; Shift+Tab reaches it, Up and Down then scroll it, and the keys line says so. While the focus is in a conversation that has no room left, it takes 4rem back from the list, enough for "try again".
- **Small windows (#107):** under 700px high the card's and the panel's padding and gaps tighten, the heading is 20px, the keys line is set closer and the text field is one line while it takes an answer. That one line keeps the caret's line in view; two lines push the keys line out of sight with no key, several questions and a two-line question.
- **Secondary buttons:** "try again" and "clear chat" have the outline colour, 44px high, 15px.
- **Failed message:** under it, a line in the attention colour, "MILES couldn't reply." and the reason in plain words, then "try again".
- **Clear chat:** at the far right of the heading row, after the spend line when that shows, only when there are messages. Its dialog ("Dialog" above) says that the messages leave the screen and stay saved, then has "clear" and "cancel". It opens with the focus on "cancel", and neither button is the main one. Typing `/clear` as the whole message and sending it clears at once, without the dialog.
- **Older messages:** they load on reaching the top, and what was in view stays put. A failed load is a line in the attention colour above the text box.

## Designing a system (proposed in #220, not yet confirmed by the owner)

- **Starting it:** `/design` and a goal, sent in the chat box. There is no button and no separate screen. `/design` alone goes back to the design under way.
- **Layout:** one entry in the conversation, placed by when it last changed: the command as typed under "you" and the time, then the questions, the draft or the saved line. Below those are a status or error line and one row of 44px buttons, the main action first. The conversation scrolls, not the entry. `Esc` goes to the chat box.
- **Focus:** the entry takes it when `/design` is sent, and each new part starts at the top of the conversation's view. It never takes it from the chat box.
- **Questions:** each is a line of main text, its suggestions as radio buttons in a wrapping row, then a field for an own answer.
- **Draft:** plain text as written, with line breaks kept and Markdown not rendered, at its full length. It takes the focus. Below it is the field "What should change?". A line of text above the draft says when the smaller model wrote it.

## Calendar (proposed in #5, not yet confirmed by the owner)

The week and day views at `/calendar`. No approved design covers a calendar, so this follows the rules above until the owner has seen it.

- A time-ordered list for each day, not an hour grid.
- A Michroma page heading for the week or the day, then one row of buttons: `day`, `week` (the current one pressed), `previous`, `today`, `next`, `refresh` (the main action), each with its key.
- The week is Monday to Sunday. A day's heading is in Geist, such as "Tuesday 1 April": muted, except today's, which is in main text and adds "today". It links to the day view, and underlines on hover. A day without events says "No events".
- The day view has one list with full detail, nothing cut: start and end time, title, location, then calendar name, workspace and the other marks. It says "today" in muted text above today's list.
- While another range loads, a muted "Loading…" line shows over the old one, in space that is always kept.
- All-day events come first, with `all day` where the time would be. In the week view a timed event shows its start, or "until 02:00" on each later day it touches. The day view shows start and end, and adds the end's date when the event ends on a later day than the one shown, such as "until 14:00 on Thursday 3 April".
- An event row is a muted JetBrains Mono time, the title in Geist cut to two lines ("(no title)" when empty), then small muted JetBrains Mono marks: `work` or `personal`, `free`, `tentative`, `not answered`. A free event's title is muted. Nothing is told by colour alone.
- At 1100px wide or more the days are seven columns with aligned dividers, and each time sits above its title. Below that the days stack and the time sits beside the title.
- A failed load is a line in the attention colour, and the events already loaded stay.
- Under the buttons, one small muted JetBrains Mono line per source, such as `work · google · updated 08:12`, with the date when that wasn't today. A source that needs attention has its line in the attention colour, with the reason in words. A muted line says when some of the dates shown haven't been fetched. When no source is set up, "No calendar is connected" and what is missing replace the lists.

## Proposed in #6, not yet confirmed by the owner

- **Status message:** one line of 16px Geist that confirms an action or gives an error. Confirmations are muted and errors use the attention colour. The words always say what happened, so the colour is never the only sign. The line keeps its height when empty, so nothing below it jumps. A message stays until the next one replaces it or the screen clears it.
- **Date field:** the browser's own date input, built like the other fields under "Forms" and at most 12rem wide like a number field. The order of day, month and year and the calendar popup are the browser's.
- **Shared dialog:** the look of "Dialog" above, centred. A confirmation opens with its cancel button focused.
- **Page that can't be shown:** in place of the section, a card with the heading "Something went wrong", one muted line and an underlined "Reload the page" link, 44px high. The navigation and the bottom line stay.

## Systems (proposed in #117, not yet confirmed by the owner)

- **One card per page.** The parts below the heading are separated by `--color-line` rules. Part headings are muted Michroma, 15px.
- **List:** underlined system names in main text, in rows at least 44px high with dividers. Sub-systems are indented by 24px. "active time system" follows a name in highlight and "archived" in muted text, both small lower-case JetBrains Mono.
- **Status message:** it stays at the top of the window while the page scrolls, so the answer to a button low on the page is seen.
- **Page heading:** it takes focus when a page opens but shows no focus outline, because it can't be operated.
- **Primitives (#118):** they are listed in the same rows as systems, with the kind as a small mark and the summary in small muted text. "unsaved changes" is small and muted. The notice about a stale save is orange, above the form, with its two buttons under the text.

## Forms

**First draft, built without a mockup. The owner hasn't seen it yet** (screenshots in PR #154).

Use the parts in `frontend/src/forms/` for Systems pages and new forms, and don't style a control anywhere else. The lapse log, the days off card, the reason prompt and Chat have their own earlier fields (above). Those have no fill: 44px high in the lapse log, the days off card and the reason prompt, two lines high with a line-colour border in Chat. The parts here are 48px high and filled, with an outline-colour border.

`npm run dev:ui` serves every part in every state at `http://localhost:5173/forms-preview.html`. A new kind of control is added there too, with invented text only.

- **Labels:** muted Geist, 15px, 8px above the control.
- **Text, number and select fields:** at least 48px high, filled with `--color-bg`, a 1px `--color-outline` border, 12px radius, 16px padding at the sides. The text is Geist 16px in the main colour, in the case it was typed. Placeholders are muted. A field fills its container up to 36rem, a number field up to 12rem.
- **Number fields and the wheel:** scrolling never changes a number. While a number field has focus, the wheel does nothing over it, and it keeps focus.
- **Text areas:** the same, with 12px padding above and below. Three rows by default, and only the height can be changed.
- **Selects:** a small muted arrow drawn in CSS, 20px from the right edge. The control and its menu are the browser's own.
- **Checkboxes:** the browser's own box, 20px, filled with highlight when ticked, in a row at least 44px high. The label is to its right in main text, 16px, and can be clicked.
- **Focus:** the usual highlight outline. On fields and buttons it follows their 12px corners. On a checkbox it has the usual 2px corners.
- **Field errors:** orange, Geist 15px, 8px below the control, whose border also turns orange. A checkbox's box doesn't change, and its error sits straight under its row.
- **Form errors:** orange, Geist 16px, as a bulleted list when there are several.
- **Disabled:** muted text and a `--color-line` border. An up or down button that can't move its row looks the same but keeps focus.
- **Ordinary buttons on hover:** the outline takes the text colour.
- **Lists:** the list's label is 16px main text, so it stands apart from the field labels. Rows have 16px above and below, with a `--color-line` divider between them. The fields are on the left, 16px apart. Small "up", "down" and "remove" buttons sit at the top right and wrap below the fields when the row is narrow. A small add button follows the last row. A nested list is inset by 24px, with no box.
- **Reordering:** with the row's buttons, or Alt+Up and Alt+Down anywhere inside the row, also on a select, which Space then opens. No drag and drop. Removing a row asks for no confirmation.
- **A list whose rows save one at a time** (the Hours checklist, proposed in #298, not yet confirmed by the owner): it sits in a card, and each row is one field with its label for screen readers only. Enter saves and Esc cancels, and a changed field has "Not saved. Enter saves, Esc cancels." under it in small text. Adding is a labelled field below the rows, with a small add button under it. A failed move is an orange line between the rows and the add field.

## Don't

- No gradients, glows, shadows, card borders, filled buttons, decorative icons or extra accent colours.
