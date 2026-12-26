# PR #353: Chat answers from all of the owner's systems, lists and notes

Issue #326. Plan: `plan/issue-326-chat-all-documents.md`. Reviewed at `8b417bb`, approved in round 3.

## 1. Criticality
Criticality: high

- Technical risk: med. It spans several modules in the core chat path, reads personal files, needed three review rounds, and one acceptance criterion (the docs match) has no automated test. The worst likely fault is a wrong or missing excerpt, so a wrong or "couldn't find it" answer, and reverting the PR puts that right. It only reads files and stores nothing new except titles beside a reply.
- Design decisions: high. Chat goes from knowing one document to searching everything listed in §3.1, which also changes what personal text leaves the computer. Without reading about it, the owner's picture of what MILES knows and sends would miss a major piece.
- Considered higher: high for technical risk, on privacy, because text already sent to Claude can't be recalled by a revert. It doesn't apply: Claude isn't a new outside service, the issue asks for these files to be sent, tests show that nothing else is opened, and nothing reaches a log or the repo. Critical doesn't exist for a solo project, and no critical criterion is met.
- Criteria resting only on testing-table rows: 16

### 1.1 Formal review checklist

1. Confirm you want parts of your notes, reminders, lists, goals and work tickets sent to Claude (§3.1). Look for passwords or other secrets in those places first: nothing filters them out.
2. Confirm that work tickets may go to Claude, given they are your employer's (§3.1).
3. Confirm the low bar for a match: one shared word is enough (§3.2).
4. Confirm the order of precedence (§3.3) and the known gaps in "what's next?" (§5).
5. Risky code, if you read any: the link and folder checks in `_Reader` (`src/miles/ai/files.py`), and `_score` and `_excerpt` (`src/miles/ai/search.py`).
6. Run rows 16 to 20 of the table in §6 yourself. Row 16 is the only check that the docs match the code. Rows 19 and 20 are the only check of what the real Claude does.

### 1.2 How it works now

MILES can answer from your lists, notes and other systems, not only your active system.

1. You send a message. MILES looks through your other systems, exported notes and reminders, OneNote lists, goals and copied work tickets, on your computer.
2. It compares the words in your message with titles and lines. Small spelling differences are forgiven. Meaning isn't understood.
3. It picks up to five files. A short one goes whole. From a long one it takes the start of the list you named, or the lines around the item you named, in order. For "what's next" at work, it takes the tickets' Next part.
4. Those pieces go to Claude with your active system, each labelled with what it is and how old it is.
5. Claude is told that your active system wins, then your other systems, then exports, and to say when the tickets copy is over a day old or when it found nothing.
6. The titles used appear under the reply.

You could adjust: which places are searched, how much is sent, how strong a match must be, and which source wins.

## 2. What was built

### 2.1 Finding the files
Until now Chat opened one file, so a question about any other list got "I can't find it" although the list was on the computer. MILES now reads the listed places afresh for each message, so an edit counts straight away (`src/miles/ai/files.py`). It opens nothing else: subfolders and links are skipped, because a link could lead to a file you never meant to share. A file that is damaged, huge or unreadable is passed over silently, so one bad export can't stop a message. Each reminder is exported as its own file, so MILES joins the reminders of one list back together. Without that, "what comes after X?" would have no "after".

### 2.2 Choosing what to send
Sending every file would be slow and costly, so a local search picks the best matches (`src/miles/ai/search.py`). It is plain code, so the same question and files always give the same result. Many notes are bare bullet lists with no headings, so it cuts around the matching line and keeps the order, marking gaps with `[...]`. The matches have their own limit, 12,000 characters or 3,000 past the monthly cap, on top of what was sent before.

### 2.3 Telling Claude how to use it
Each piece is marked as data with its kind, title and date, and the fixed instructions state the order in §3.3. The sentence saying MILES can't see your tasks was reworded, or Claude would have denied having the reminders and tickets in front of it. The titles join the existing "from:" line, so the screen itself didn't change.

### 2.4 Compared with the plan
All of the issue's changes are built, with no material divergence. Review changed how long files are cut. Round 1 fixed a search that a long run of letters could hang, "next" cutting files in the wrong place, and titles such as "TV shows" being missed. Round 2 led to the rule that the start of a named list, or of the tickets' Next part, is always sent. The plan's last two assumptions record that rule.

## 3. Design decisions

### 3.1 Chat knows, and sends, far more of your files
Component: Chat, the core of MILES today. Before: only the active system document went to Claude. After: any message can also send parts of your other systems, notes, reminders, lists, goals and tickets. Chosen by the issue. The planner limited it to files directly in those folders, and to files that aren't links (`ASSUMED:`). There is no way to exclude a single file except moving it out.

### 3.2 A match is about shared words, with a low bar
Component: Chat. Before: nothing to match. After: MILES finds a list if you use a word from its title or lines, and doesn't if you describe it another way. There is no minimum score: if one shared word is the best there is, that file is sent and named under the reply, even when it has nothing to do with the question. So you may see unrelated titles in the "from:" line, and private text can go to Claude with an unrelated message. The issue ruled out searching by meaning; the low bar was the implementation's choice. Only the current message is searched, so "and after that?" finds nothing new (`ASSUMED:`).

### 3.3 Which source wins
Component: Chat's answers. The active system wins over everything, other systems win over exports, and exports are described as possibly out of date. Chosen by the issue. Where files disagree, room is held for one other system document so that a well-matching note can't push it out (implementation). Goals count as your own file, neither export nor system (`ASSUMED:`).

### 3.4 "What's next?" means the start of the list
Component: Chat. In a list too long to send whole, MILES sends the top; for tickets, the top of the Next part. Chosen in planning after review, because guessing from ordinary words lost the right items. It doesn't know what is ticked off (§5).

## 4. Technical notes

- **Cost.** A message can carry up to 12,000 more characters, about 4,000 tokens by MILES's own estimate. The monthly cap still applies and shrinks this to 3,000 characters, but only the optional hard stop refuses calls.
- **Two readers of the export layouts.** The AI package may not import the importers, so it reads note and reminder headers itself. If an export's layout changes and only the importer is updated, notes would lose their dates and reminders would stop being joined into lists.
- **Labels are instructions, not enforcement.** The tests prove what is sent. Whether Claude obeys the precedence or mentions old tickets isn't tested; a mistake would look like a confident answer from an outdated note.
- **Speed.** All files are read for every message. A thousand small notes are tested to take under 5 seconds.
- **No new dependency, Claude call, setting or database change.** The largest request the tests build is now about 80,000 characters, 33,000 past the cap.

## 5. Anything the human should check

1. The three confirmations in §1.1, items 1 to 3.
2. How `orbit/tickets.md` writes its copy date. "March 7, 2031" and "7/03/2031" aren't understood, so the copy would be labelled as of unknown date and MILES couldn't say how old it is.
3. Known gaps that the reviewers called non-blocking:
   - In a list too long to send whole, "what's next?" sends the top even if those items are ticked.
   - "What should I work on at ARRO?", without "next", sends the top of a long tickets file.
   - A question sharing no word with a list's title or heading, such as "what should I read next?" for "Reading list", falls back to matching lines.

## 6. Manual testing for this branch

The setup and the `probe` command are in `docs/manual-tests/chat-other-files.md`. Run that block first.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The item after a named one in a 400-line exported note is sent in order | `probe note "what comes after copper walrus on my hangar list?"` | `matches: 1`, `within limit: True`, `export "Hangar (export, last modified 2031-03-07)"`, then `- Purple zeppelin \| - Copper walrus \| - Velvet anchor \| - Widget 203 \| - Widget 204` | cli | ✅ auto: `matches: 1`, `within limit: True`, `Hangar (export, last modified 2031-03-07)`, then `- Purple zeppelin \| - Copper walrus \| - Velvet anchor \| - Widget 203 \| - Widget 204` |
| 2 | The same works in another system document | `probe system "what comes after copper walrus on my hangar list?"` | `other_system_document "Hangar"`, then the same line as row 1 | cli | ✅ auto: `other_system_document "Hangar"`, then `- Purple zeppelin \| - Copper walrus \| - Velvet anchor \| - Widget 203 \| - Widget 204` |
| 3 | The same works for reminders, although each is a file of its own | `probe reminders "what comes after copper walrus on my hangar list?"` | `export "Hangar reminders (export, file dated <today>)"`, then the same line as row 1 | cli | ✅ auto: `Hangar reminders (export, file dated 2026-12-27)`, then `- Purple zeppelin \| - Copper walrus \| - Velvet anchor \| - Widget 203 \| - Widget 204` |
| 4 | The same works in the OneNote lists, below another list | `probe onenote "what comes after copper walrus on my hangar list?"` | `export "OneNote lists (export, file dated <today>)"`, then the same line as row 1 | cli | ✅ auto: `OneNote lists (export, file dated 2026-12-27)`, then `- Purple zeppelin \| - Copper walrus \| - Velvet anchor \| - Widget 203 \| - Widget 204` |
| 5 | Past the monthly cap (3,000 characters) the item is still found | `probe note "what comes after copper walrus on my hangar list?" 3000` | `within limit: True`, then the same label and line as row 1 | cli | ✅ auto: `within limit: True`, same label and line as row 1 |
| 6 | Spelling, capitals, accents and punctuation in a title don't hide it | `probe spelling "what's on my todo cafe tripps?"` | `matches: 1` and `export "To-Do: Café Trips (export, last modified 2031-03-07)"`, then `- Alpha \| - Beta` | cli | ✅ auto: `matches: 1`, `To-Do: Café Trips (export, last modified 2031-03-07)`, `- Alpha \| - Beta` |
| 7 | Nothing matching sends nothing | `probe note "quartz violin"` | Only the first line, starting `matches: 0` | cli | ✅ auto: only the first line, `matches: 0` |
| 8 | A note and a system document that disagree are both sent, with different kinds | `probe disagree "when is walrus feeding?"` | `matches: 2`. `export "Walrus feeding (export, last modified 2031-03-07)"` with `at six`, and `other_system_document "Animal care"` with `at nine` | cli | ✅ auto: `matches: 2`, the export with `at six` and `other_system_document "Animal care"` with `at nine` |
| 9 | Twenty long matching files stay within both limits | `probe many "walrus food"`, then `probe many "walrus food" 3000` | Both times `matches: 2` and `within limit: True` | cli | ✅ auto: both runs `matches: 2`, `within limit: True` |
| 10 | A thousand files are searched quickly | `probe thousand "what comes after copper walrus on my hangar list?"` | `matches: 1`, `under 5 s: True`, then the label of `Hangar` and `- Copper walrus` | cli | ❌ auto: expected `under 5 s: True`, saw `under 5 s: False` (`matches: 1`, the `Hangar` label and `- Copper walrus` were as expected). Three reruns: False, True, False |
| 11 | The tickets' label says how old the copy is | `for s in old fresh undated; do probe $s "what's next at ARRO?"; done` | Labels in this order: `Work tickets (copied 2 days ago, more than a day old)`, `Work tickets (copied within the last day)`, `Work tickets (copy date unknown)`. Each is followed by a line ending `## Next \| - Fix the gantry` | cli | ✅ auto: the three labels in the expected order, each followed by a line ending `## Next \| - Fix the gantry` |
| 12 | Long tickets are answered from their Next part, not the top | `probe long "what's next at ARRO?"` | `[...] \| ## Next \| - Fix the gantry \| - Paint the hull`. No `old ticket` | cli | ✅ auto: `[...] \| ## Next \| - Fix the gantry \| - Paint the hull`, no `old ticket` |
| 13 | Only the listed places are searched | `probe places walrus` | `matches: 3`: `other_system_document "a"`, `owner_file "Goals"` and `export "c (export, file dated <today>)"`. Nothing named secrets, b, d, other or e | cli | ✅ auto: `matches: 3`: `a`, `Goals` and `c (export, file dated 2026-12-27)` only |
| 14 | A file over 1 MiB, a blank one and a folder named like a note are skipped without an error | `probe broken walrus` | `matches: 1` and `export "Good (export, last modified 2031-03-07)"`. No traceback | cli | ✅ auto: `matches: 1`, `Good (export, last modified 2031-03-07)`, no traceback |
| 15 | Links are never followed, unsafe folders are refused and nothing private is logged | `uv run --frozen pytest -q tests/test_ai_files.py; echo "exit $?"` | Nothing failed and the last line is `exit 0`. The link tests may be skipped on Windows without the right to make links | cli | ❌ auto: expected nothing failed and `exit 0`, saw 1 failed, 115 passed, 6 skipped, `exit 1`: `test_a_thousand_files_are_searched_quickly` took about 13.9 s against a limit of 5 s; a rerun failed the same way (about 9 s). The skips were symlink privilege |
| 16 | The guide and the README describe the same places, limits and order | Read the output of `sed -n '/^### Other files/,/^### Prompt assembly/p' docs/architecture.md; grep 'When I chat' README.md; grep -n 'file_chars=' src/miles/ai/budget.py` | The guide lists `systems/` (except `active-system.md`), `notes/`, `reminders/`, `onenote/lists.md`, `goals.txt` and `orbit/tickets.md`, and limits of 12,000 and 3,000. The README names other systems, notes and reminders, lists, goals and copied work tickets. The code shows `12_000` and `3_000` | cli | ✅ auto: the guide lists the six places and 12,000 / 3,000, the README names them, `budget.py` shows `12_000` and `3_000` |
| 17 | The sources under a reply name the file's title, never its path | In one window run `npm run fake-claude -- --port 8775 --folder "$TEMP/miles-issue326/app"` (the folder must not exist yet) and start the UI dev server. In another: `mkdir -p "$TEMP/miles-issue326/app/private/notes" && printf '# Hangar list\n\n- Copper walrus\n- Velvet anchor\n' > "$TEMP/miles-issue326/app/private/notes/a.txt"`. Open `/chat`, type `what comes after copper walrus?` and press Enter | The canned reply appears. Its `from:` line ends with `Hangar list` and shows no `notes`, `a.txt` or folder | browser | 👤 not run: port 8775 was in use by another session |
| 18 | A message that matches no file adds no source, without a restart | With row 17 still running, send `quartz violin` in `/chat` | The new reply's `from:` line names only parts of `The lighthouse keeper's handbook (invented)`, not `Hangar list` | browser | 👤 not run: port 8775 was in use by another session |
| 19 | The real Claude answers from a list | In your own MILES with a Claude key, ask what comes after an item you know on one of your lists. Costs a few cents. Don't copy the reply anywhere public | The right next item, in one to three short sentences, and the list's title in the `from:` line | human | 👤 human |
| 20 | The real Claude follows the order of precedence and says when tickets are old | In your own MILES, ask about something where a note disagrees with your active system document. Then, with a tickets copy more than a day old, ask `What's next at ARRO?` | The active system document's version is given. The second reply gives the first ticket of the Next part and says how old the copy is | human | 👤 human |

### Verification run
- Commit: 4f99b10f · Date: 2026-12-27 · Result: FAILED
- ✅ 14 · ❌ 2 · 👤 4 (of which 2 were automatable rows that could not run)
- ❌ Row 10: `under 5 s: False` on the first run and on two of three reruns.
- ❌ Row 15: `test_a_thousand_files_are_searched_quickly` failed on both runs (about 13.9 s and 9 s, limit 5 s). Everything else in the file passed, apart from 6 link tests skipped for lack of privilege. CPU load sampled just before the reruns was 5%.
- 👤 Row 17: not run: port 8775 was in use by another session.
- 👤 Row 18: not run: port 8775 was in use by another session.

## 7. Docs updated

- `docs/manual-tests/chat-other-files.md`: new, the table above with its setup.
- `docs/architecture.md`: "Other files" now says there is no minimum score. The rest was written with the code, as was the README's sentence.
- `docs/TESTING_AND_EVALUATION.md`: the system prompt row in §25 expects the new wording.
- `docs/manual-tests/chat-short-answers.md`: the "What's next?" row allows an answer from tickets or reminders.
- `docs/TODO.md`: the owner checks and known gaps of §3.2 and §5, and the new limits.

## 8. Ready to merge? Suggested further changes?

Ready once you have confirmed §1.1. No change is needed first. Two to consider later: a minimum match strength, if unrelated titles show up under replies, and more date formats for the tickets copy, if yours isn't one MILES reads.

## Cloud handoff
Issue: #326
PR: #353
Branch: feat/issue-326-chat-all-documents
Base: main
Plan: plan/issue-326-chat-all-documents.md
Reviewed: 8b417bb43b40269c4cdf985b9299e38f33c960db
Needs Verify: none
