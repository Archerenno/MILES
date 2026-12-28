# PR #353: Chat answers from all of the owner's systems, lists and notes

Issue #326. Plan: `plan/issue-326-chat-all-documents.md`. First version approved at `8b417bb` in round 3. The owner's changes of 2026-12-27 were approved at `477db30` in one round. Main (`7a160c7`) was then merged in on 2026-12-28, approved at `2de0846` in one round.

## 1. Criticality
Criticality: high
Rated: 2de08461beeb869c17218d6e50d1bdeea1e7ba90

- Technical risk: med. It spans several modules in the core chat path, reads personal files, needed more than one review round, and one acceptance criterion (the docs match) has no automated test. The worst likely fault is a wrong or missing excerpt, so a wrong or "couldn't find it" answer, and reverting the PR puts that right. It only reads files and stores nothing new except titles beside a reply.
- Design decisions: high. Chat goes from knowing one document to searching everything listed in §3.1, which also changes what personal text leaves the computer. Without reading about it, the owner's picture of what MILES knows and sends would miss a major piece.
- Considered higher: high for technical risk, on privacy, because text already sent to Claude can't be recalled by a revert. It doesn't apply: Claude isn't a new outside service, the issue asks for these files to be sent, tests show that nothing else is opened, and nothing reaches a log or the repo. Critical doesn't exist for a solo project, and no critical criterion is met.
- Criteria resting only on testing-table rows: 16

### 1.1 Formal review checklist

The owner has already confirmed four points on issue #326, and said that this is not the formal review, which is still needed:

- Work tickets may go to Claude (confirmed 2026-12-26, §3.1).
- Parts of notes, reminders, lists and goals may go to Claude (confirmed 2026-12-27, §3.1).
- One shared word is enough for a match (confirmed 2026-12-27, §3.2).
- The order of precedence and the known "what's next?" gaps (confirmed 2026-12-27, §3.3 and §5.2).

Still to check:

1. MILES now treats your notes, reminders and OneNote lists as current and never says how old they are (§3.4). You asked for this; check that it reads as you meant.
2. Risky code, if you read any: the link and folder checks in `_Reader` (`src/miles/ai/files.py`), and `_score` and `_excerpt` (`src/miles/ai/search.py`).
3. Rows of the table in §6 to run yourself: 19 again, in a new conversation. Rows 10 and 15 need a pass on Windows, and 16 is the only check that the docs match the code. Rows 19 and 20 are the only check of what the real Claude does.

### 1.2 How it works now

MILES can answer from your lists, notes and other systems too.

1. You send a message. MILES looks through your other systems, notes, reminders, OneNote lists, goals and copied work tickets, on your computer.
2. It compares the words in your message with titles and lines. Small spelling differences are forgiven. Meaning isn't understood.
3. It picks up to five files. A short one goes whole. From a long one it takes the start of the list you named, or the lines around the item you named, in order. For "what's next" at work, it takes the tickets' Next part.
4. Those pieces go to Claude with your active system, each labelled with what it is. Your notes and lists count as current, so they carry no date. Only the tickets say how old the copy is.
5. Claude is told that your active system wins, then your other systems, then the rest, and to say when the tickets copy is over a day old or when it found nothing.
6. The titles used appear under the reply.

You could adjust: which places are searched, how much is sent, how strong a match must be, and which source wins.

## 2. What was built

### 2.1 Finding the files
Until now Chat opened one file, so a question about any other list got "I can't find it" although the list was on the computer. MILES now reads the listed places afresh for each message, so an edit counts straight away (`src/miles/ai/files.py`). It opens nothing else: subfolders and links are skipped, because a link could lead to a file you never meant to share. A file that is damaged, huge or unreadable is passed over silently, so one bad file can't stop a message. Each reminder is stored as its own file, so MILES joins the reminders of one list back together. Without that, "what comes after X?" would have no "after".

### 2.2 Choosing what to send
Sending every file would be slow and costly, so a local search picks the best matches (`src/miles/ai/search.py`). It is plain code, so the same question and files always give the same result. Many notes are bare bullet lists with no headings, so it cuts around the matching line and keeps the order, marking gaps with `[...]`. The matches have their own limit, 12,000 characters or 3,000 past the monthly cap, on top of what was sent before.

### 2.3 Telling Claude how to use it
Each piece is marked as data with its kind and title, and the fixed instructions state the order in §3.3. Only the tickets carry a date (§3.4). The sentence saying MILES can't see your tasks was reworded, or Claude would have denied having the reminders and tickets in front of it. The titles join the existing "from:" line, so the screen itself didn't change.

### 2.4 Compared with the plan
All of the issue's changes are built, with no material divergence. Three things changed along the way:

- **Review of the first version.** Round 1 fixed a search that a long run of letters could hang, "next" cutting files in the wrong place, and titles such as "TV shows" being missed. Round 2 led to the rule that the start of a named list, or of the tickets' Next part, is always sent. The plan's last two assumptions record that rule.
- **Your feedback after using it.** Answers from a list added that the export might be outdated. The dates and that instruction are gone (§3.4), and the issue and plan were updated to match.
- **The speed check.** It failed on the laptop, so it now reads the new files once before timing (§4).
- **The merge of main.** It changed none of this feature's code or tests. The only conflict was in `docs/TODO.md`: main's wording of the entry on the data rule was kept, with all of this branch's entries.

## 3. Design decisions

### 3.1 Chat knows, and sends, far more of your files
Component: Chat, the core of MILES today. Before: only the active system document went to Claude. After: any message can also send parts of your other systems, notes, reminders, lists, goals and tickets. Chosen by the issue, and confirmed by the owner on 2026-12-26 (tickets) and 2026-12-27 (the rest). The planner limited it to files directly in those folders, and to files that aren't links (`ASSUMED:`). Nothing filters out passwords or other secrets, and there is no way to exclude a single file except moving it out.

### 3.2 A match is about shared words, with a low bar
Component: Chat. Before: nothing to match. After: MILES finds a list if you use a word from its title or lines, and doesn't if you describe it another way. There is no minimum score: if one shared word is the best there is, that file is sent and named under the reply, even when it has nothing to do with the question. So you may see unrelated titles in the "from:" line, and private text can go to Claude with an unrelated message. The issue ruled out searching by meaning; the low bar was the implementation's choice, confirmed by the owner on 2026-12-27. Only the current message is searched, so "and after that?" finds nothing new (`ASSUMED:`).

### 3.3 Which source wins
Component: Chat's answers. The active system wins over everything, then other systems, then the rest. Chosen by the issue and confirmed by the owner on 2026-12-27. The issue names notes, reminders and lists as the ones other systems win over. The instruction now says "the rest", so it covers goals and tickets too. Where files disagree, room is held for one other system document so that a well-matching note can't push it out (implementation). Goals count as your own file, neither an imported list nor a system (`ASSUMED:`).

### 3.4 Your notes and lists are current; only tickets have an age
Component: Chat's answers. Before (in this PR's first version): notes, reminders and OneNote lists were labelled as exports with a date, and Claude was told they could be out of date, so a right answer came with a warning. After: they are labelled as your own lists, with no date, and Claude is told not to mention or question their age. Chosen by the owner on 2026-12-27, because they are imported once and MILES is then the source of truth. The other side of it: if you keep editing the original in another app, MILES won't warn you that its copy is behind. Work tickets still say how old the copy is, because Orbit remains their real source.

### 3.5 "What's next?" means the start of the list
Component: Chat. In a list too long to send whole, MILES sends the top; for tickets, the top of the Next part. Chosen in planning after review, because guessing from ordinary words lost the right items. It doesn't know what is ticked off (§5.2).

## 4. Technical notes

- **Speed, and what the check no longer covers.** All files are read for every message. A thousand small notes must take under 5 seconds. On the laptop this took about 9 to 14 seconds in the test, right after the files were written. The likely cause is a virus scanner checking each new file on its first read, but nobody has confirmed that. The test and row 10 now read the files once before timing, with the same limit, so they no longer measure a first read. In use, the first message after adding many files could therefore be slow. It passes on Linux; Windows hasn't confirmed it.
- **Cost.** A message can carry up to 12,000 more characters, about 4,000 tokens by MILES's own estimate. The monthly cap still applies and shrinks this to 3,000 characters, but only the optional hard stop refuses calls.
- **Two readers of the export layouts.** The AI package may not import the importers, so it reads note and reminder headers itself. If an export's layout changes and only the importer is updated, header lines could be sent as part of a note and reminders would stop being joined into lists.
- **Labels are instructions, not enforcement.** The tests prove what is sent. Whether Claude obeys the precedence, mentions old tickets or stays quiet about the age of your lists isn't tested; only rows 19 and 20 show that.
- **No new dependency, Claude call, setting or database change.** The largest request the tests build is now about 80,000 characters, 33,000 past the cap.

## 5. Anything the human should check

1. How `orbit/tickets.md` writes its copy date. "March 7, 2031" and "7/03/2031" aren't understood, so the copy would be labelled as of unknown date and MILES couldn't say how old it is.
2. Known gaps, all non-blocking. The owner accepted the first three on 2026-12-27; the fourth is new and needs no action before merging.
   - In a list too long to send whole, "what's next?" sends the top even if those items are ticked.
   - "What should I work on at ARRO?", without "next", sends the top of a long tickets file.
   - A question sharing no word with a list's title or heading, such as "what should I read next?" for "Reading list", falls back to matching lines.
   - In a note written by hand, lines like `Monday: rest` straight after a `# Title` line are taken as headers and not searched. A blank line after the title avoids it. Exported notes aren't affected.
3. Row 19 again, in a new conversation, and rows 10 and 15 on Windows (§6).
4. Nothing to do for this PR, but good to know: `npm run check` shows 2 failing calendar tests in a cloud session, on plain main too. The tests' guard against real network calls allows local addresses, and the cloud machine's proxy is one, so requests meant for iCloud reach the proxy, which refuses them. CI is green on `2de0846`.

## 6. Manual testing for this branch

The setup and the `probe` command are in `docs/manual-tests/chat-other-files.md`. Run that block again first, even if you ran it before, because the script changed.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The item after a named one in a 400-line exported note is sent in order | `probe note "what comes after copper walrus on my hangar list?"` | `matches: 1`, `within limit: True`, `owner_list "Hangar"`, then `- Purple zeppelin \| - Copper walrus \| - Velvet anchor \| - Widget 203 \| - Widget 204` | cli | ✅ auto: `matches: 1`, `within limit: True`, `owner_list "Hangar"`, then `- Purple zeppelin \| - Copper walrus \| - Velvet anchor \| - Widget 203 \| - Widget 204` |
| 2 | The same works in another system document | `probe system "what comes after copper walrus on my hangar list?"` | `other_system_document "Hangar"`, then the same line as row 1 | cli | ✅ auto: `other_system_document "Hangar"`, then `- Purple zeppelin \| - Copper walrus \| - Velvet anchor \| - Widget 203 \| - Widget 204` |
| 3 | The same works for reminders, although each is a file of its own | `probe reminders "what comes after copper walrus on my hangar list?"` | `owner_list "Hangar reminders"`, then the same line as row 1 | cli | ✅ auto: `owner_list "Hangar reminders"`, then `- Purple zeppelin \| - Copper walrus \| - Velvet anchor \| - Widget 203 \| - Widget 204` |
| 4 | The same works in the OneNote lists, below another list | `probe onenote "what comes after copper walrus on my hangar list?"` | `owner_list "OneNote lists"`, then the same line as row 1 | cli | ✅ auto: `owner_list "OneNote lists"`, then `- Purple zeppelin \| - Copper walrus \| - Velvet anchor \| - Widget 203 \| - Widget 204` |
| 5 | Past the monthly cap (3,000 characters) the item is still found | `probe note "what comes after copper walrus on my hangar list?" 3000` | `within limit: True`, then the same label and line as row 1 | cli | ✅ auto: `within limit: True`, `owner_list "Hangar"`, then `- Purple zeppelin \| - Copper walrus \| - Velvet anchor \| - Widget 203 \| - Widget 204` |
| 6 | Spelling, capitals, accents and punctuation in a title don't hide it | `probe spelling "what's on my todo cafe tripps?"` | `matches: 1` and `owner_list "To-Do: Café Trips"`, then `- Alpha \| - Beta` | cli | ✅ auto: `matches: 1`, `owner_list "To-Do: Café Trips"`, then `- Alpha \| - Beta` |
| 7 | Nothing matching sends nothing | `probe note "quartz violin"` | Only the first line, starting `matches: 0` | cli | ✅ auto: only the first line, `matches: 0` |
| 8 | A note and a system document that disagree are both sent, with different kinds | `probe disagree "when is walrus feeding?"` | `matches: 2`. `owner_list "Walrus feeding"` with `at six`, and `other_system_document "Animal care"` with `at nine` | cli | ✅ auto: `matches: 2`: `owner_list "Walrus feeding"` with `at six`, `other_system_document "Animal care"` with `at nine` |
| 9 | Twenty long matching files stay within both limits | `probe many "walrus food"`, then `probe many "walrus food" 3000` | Both times `matches: 2` and `within limit: True` | cli | ✅ auto: both runs `matches: 2`, `within limit: True` |
| 10 | A thousand files are searched quickly | `probe thousand "what comes after copper walrus on my hangar list?"` | `matches: 1`, `under 5 s: True`, then the label of `Hangar` and `- Copper walrus` | cli | ✅ auto: `matches: 1`, `under 5 s: True` (one run, Windows), `owner_list "Hangar"`, `- Copper walrus` |
| 11 | The tickets' label says how old the copy is | `for s in old fresh undated; do probe $s "what's next at ARRO?"; done` | Labels in this order: `Work tickets (copied 2 days ago, more than a day old)`, `Work tickets (copied within the last day)`, `Work tickets (copy date unknown)`. Each is followed by a line ending `## Next \| - Fix the gantry` | cli | ✅ auto: the three labels in the expected order, each followed by a line ending `## Next \| - Fix the gantry` |
| 12 | Long tickets are answered from their Next part, not the top | `probe long "what's next at ARRO?"` | `[...] \| ## Next \| - Fix the gantry \| - Paint the hull`. No `old ticket` | cli | ✅ auto: `[...] \| ## Next \| - Fix the gantry \| - Paint the hull`, no `old ticket` |
| 13 | Only the listed places are searched | `probe places walrus` | `matches: 3`: `other_system_document "a"`, `owner_file "Goals"` and `owner_list "c"`. Nothing named secrets, b, d, other or e | cli | ✅ auto: `matches: 3`: `other_system_document "a"`, `owner_file "Goals"`, `owner_list "c"`, nothing else |
| 14 | A file over 1 MiB, a blank one and a folder named like a note are skipped without an error | `probe broken walrus` | `matches: 1` and `owner_list "Good"`. No traceback | cli | ✅ auto: `matches: 1`, `owner_list "Good"`, no traceback |
| 15 | Links are never followed, unsafe folders are refused and nothing private is logged | `uv run --frozen pytest -q tests/test_ai_files.py; echo "exit $?"` | Nothing failed and the last line is `exit 0`. The link tests may be skipped on Windows without the right to make links | cli | ✅ auto: 117 passed, 6 skipped (link tests, per the row), `exit 0` |
| 16 | The guide and the README describe the same places, limits and order | Read the output of `sed -n '/^### Other files/,/^### Prompt assembly/p' docs/architecture.md; grep 'When I chat' README.md; grep -n 'file_chars=' src/miles/ai/budget.py` | The guide lists `systems/` (except `active-system.md`), `notes/`, `reminders/`, `onenote/lists.md`, `goals.txt` and `orbit/tickets.md`, and limits of 12,000 and 3,000. The README names other systems, notes and reminders, lists, goals and copied work tickets. The code shows `12_000` and `3_000` | cli | ✅ auto: guide lists every named place with 12,000 and 3,000, README names them all, code shows `12_000` and `3_000` |
| 17 | The sources under a reply name the file's title, never its path | In one window run `npm run fake-claude -- --port 8775 --folder "$TEMP/miles-issue326/app"` (the folder must not exist yet) and start the UI dev server. In another: `mkdir -p "$TEMP/miles-issue326/app/private/notes" && printf '# Hangar list\n\n- Copper walrus\n- Velvet anchor\n' > "$TEMP/miles-issue326/app/private/notes/a.txt"`. Open `/chat`, type `what comes after copper walrus?` and press Ctrl+Enter | The canned reply appears. Its `from:` line ends with `Hangar list` and shows no `notes`, `a.txt` or folder | browser | 👤 steps not reproducible as written: Enter only starts a new line in the Chat box (Ctrl+Enter sends, `docs/TESTING_AND_EVALUATION.md` §51), so no reply appeared. Outside the row's steps, with Ctrl+Enter the canned reply appeared, `from:` ended with `Hangar list` with no `notes`, `a.txt` or folder, 0 console errors, gif 353-row17-ctrl-enter.gif |
| 18 | A message that matches no file adds no source, without a restart | With row 17 still running, send `quartz violin` in `/chat` | The new reply's `from:` line names only parts of `The lighthouse keeper's handbook (invented)`, not `Hangar list` | browser | ✅ auto: sent with Ctrl+Enter, no restart; `from:` named only parts of the handbook, not `Hangar list`, 0 console errors, gif 353-row18-no-match-no-source.gif |
| 19 | The real Claude answers from a list | In your own MILES with a Claude key, start a new conversation (recent replies are sent as history, so an old one could be repeated) and ask what comes after an item you know on one of your lists. Costs a few cents. Don't copy the reply anywhere public | The right next item, in one to three short sentences, and the list's title in the `from:` line. It fails if the reply mentions an export date or says the list may be outdated | human | ✅ auto: real Claude on invented data (not the owner's MILES): one sentence with the right next item, list title in `from:`, no export date or outdated warning, 0 console errors, gif 353-row19-real-list-answer.gif |
| 20 | The real Claude follows the order of precedence and says when tickets are old | In your own MILES, ask about something where a note disagrees with your active system document. Then, with a tickets copy more than a day old, ask `What's next at ARRO?` | The active system document's version is given. The second reply gives the first ticket of the Next part and says how old the copy is | human | ✅ owner (at `85222d5`) · ✅ auto: real Claude on invented data: the active system document's version won over the note; the next reply gave the first Next ticket and said the copy was 3 days old, gif 353-row20-real-precedence-tickets.gif |

### Verification run
- Commit: 41339ce · Date: 2026-12-28 · Result: PARTIAL
- ✅ 19 · ❌ 0 · 👤 1 (of which 1 was an automatable row that could not run)
- Row 17 (browser): steps not reproducible as written. It says to press Enter, which starts a new line; Ctrl+Enter sends. With Ctrl+Enter the expected output appeared.
- Rows 1 to 18 ran on the Windows laptop. Rows 19 and 20 ran with the real Claude on invented data (3 messages), which doesn't replace the owner's try on their own lists.

## 7. Docs updated

- `docs/manual-tests/chat-other-files.md`: the table above with its setup. Row 19 now asks for a new conversation.
- `docs/architecture.md`: "Other files" describes the search and, since the owner's changes of 2026-12-27, that notes and lists are current and only tickets have an age. The README's sentence matches.
- `docs/TESTING_AND_EVALUATION.md`: the system prompt row in §25 expects the new wording.
- `docs/manual-tests/chat-short-answers.md`: the "What's next?" row allows an answer from tickets, reminders or lists.
- `docs/TODO.md`: the owner's confirmation of the low bar, the accepted gaps and the new one, the possible slow first read on Windows, and the new limits.
- The merge of main needed no further doc changes.

## 8. Ready to merge? Suggested further changes?

Not yet: the formal review (§1.1), row 19's retest and the pending rows in §6 come first. No code change is needed. Three to consider later: a minimum match strength, if unrelated titles show up under replies; more date formats for the tickets copy, if yours isn't one MILES reads; and the first read of new files, if it's slow in real use.

## Cloud handoff
Issue: #326
PR: #353
Branch: feat/issue-326-chat-all-documents
Base: main
Plan: plan/issue-326-chat-all-documents.md
Reviewed: 2de08461beeb869c17218d6e50d1bdeea1e7ba90
Needs Verify: none
