# PR #65: Apple Reminders importer

Pre-merge summary. Issue #56, task T4 of epic #4 (ML-03, one-off data extraction). Branch `feat/issue-56-reminders-importer`, plan `plan/issue-56-reminders-importer.md`. Review: approved in round 1. CI: green.

**How this file came about.** The auto mode check stopped the first attempt to write this summary ("Undermining Oversight", with no further detail). The coordinating session reports that it told the owner this, including that the draft rating was med and that med lets the PR merge without a formal review by the owner, and that the owner then approved writing and pushing this file. The approval covers only this file. The rating below was made again from the rubric and the code, not copied from the stopped draft.

## 1. Criticality
Criticality: med

- Technical risk: med. Two acceptance criteria have no automated test: that the shared files and dependencies are unchanged (only row 19 of §6 checks it), and that the permanent doc exists (Finish adds it, §7.1). Otherwise the code is one new, isolated, well-tested module that nothing calls yet. It reads a folder and returns data, and it writes, deletes and sends nothing. If it were wrong, ML-04 would later get wrong dates, subtask links or repeat flags. Reverting or fixing the PR and importing again would put that right, because the exports are never changed.
- Design decisions: low. The owner can't see or run anything new until the import command (#59). The decisions in §3 fill in details of a format the epic's scope already fixed.
- Considered higher: high for technical risk, because this sets a format that will hold real data. It doesn't apply: no real data is stored in it yet, and staging can be rebuilt from the exports at any time.
- Criteria resting only on testing-table rows: row 19

The criterion "permanent documentation" isn't met yet. Finish meets it by committing §7.1. No row can check it before then.

## 2. What was built

### 2.1 The problem
The owner's open reminders were exported once, as one text file per reminder. ML-04 (#10) will turn them into MILES tasks, so it needs each one's list, title, dates, tags, notes and place under its parent as structured data. The shared base (#54) could decode files, read dates and write a staging file, but nothing could read a reminder.

### 2.2 Reading a folder of reminders
Given a folder, the importer reads every `.txt` file directly inside it, in the order of the numbers in the file names (2 before 10). It returns one `apple_reminders` document with the reminders, the files it had to skip and anything it had to repair. This is `import_reminders` in `src/miles/extract/reminders.py`.

The export mixes the lists together, so each reminder gets two numbers: its place overall and its place within its own list. The second one keeps the order the owner sees in each list.

If the folder is missing or has no text files, the import fails with a clear reason instead of giving an empty result that looks like success.

### 2.3 Reading one reminder
Every file has the same seven labels in the same order. The importer relies on that order and doesn't search for labels, because a note can contain a line such as `Parent: something`. Once the notes start, everything to the end of the file is notes.

A file that doesn't fit the order is skipped and listed as `bad_layout`, and the others are still read. Guessing at a broken file could produce a reminder that looks real but is wrong. A date that can't be read becomes empty, with a warning naming the file and field. Damaged characters are repaired and the reminder is flagged.

### 2.4 Linking subtasks to their parent
The export gives a subtask only its parent's title. After reading all the files, the importer looks for a reminder with exactly that title in the same list and stores its id. If several fit, it takes the nearest one above and adds a warning. If none fits, the link is empty, with a warning. The parent's title is always kept, so a wrong or missing link can be fixed later.

### 2.5 Marking lost repeat settings
The export doesn't say whether or how a reminder repeats. The importer never invents a repeat. It marks every reminder in the list named `recurring` as "repeats, but we don't know how", so ML-04 can ask about those.

### 2.6 Test data
`tests/synthetic_exports/reminders.py` builds invented reminder files in the real layout. #59 can reuse it.

### 2.7 Built vs. planned
The code matches the plan, with no divergence found. `docs/extract-reminders.md` isn't in the PR yet, because the pipeline drafts permanent docs here and commits them at Finish. The plan left `docs/extract-package.md` alone to avoid conflicts between parallel PRs. This summary proposes a one-sentence link from it (§7.2), as PR #66 did for Notes.

## 3. Design decisions

None changes what the owner sees today. They affect what ML-04 will receive, largest first. The component is the staging data, an intermediate step and not a core part of the product. Before this PR there was no structured form of the reminders.

### 3.1 Only the list named `recurring` is marked as repeating
Case and surrounding spaces are ignored. Chosen by the issue and the scope (§3.7). Having a due date plays no part, because the scope found another list where every item has one. A repeating reminder in any other list isn't marked, and nothing warns about it.

### 3.2 A due time of midnight means "no time"
Chosen by the scope. The export shows 12:00 AM for every due date, so a reminder really due at midnight can't be told apart from one with no time.

### 3.3 Which parent is chosen when the title isn't unique
The nearest earlier match comes from the scope. The planner added the rest as `ASSUMED:`. If no match is earlier, the nearest later one is taken. A single match that comes later is taken without a warning. A reminder is never its own parent. Titles must match exactly, including case and spaces.

### 3.4 Odd files are skipped, not guessed at
Labels must match exactly, and one that is out of place skips the whole file (planner, `ASSUMED:`). The alternative, accepting labels in any order, could store wrong data that looks right. A blank list or title is different: the reminder is kept with an empty value, because the rest of it is still useful.

### 3.5 Text is kept as written, except tags
List, title, parent and notes lose only the one space after the label. Tags have surrounding spaces removed and blank ones dropped, so a stray space can't split one tag into two (planner, `ASSUMED:`).

## 4. Technical notes

### 4.1 Choices
- **Two passes.** Parents are linked after all files are read, because a parent may come later in the order. So parent warnings come after all the others.
- **Nothing shared was edited.** Decoding, line splitting, dates and file order come from #54. This let #55 (PR #66, merged) and #57 (PR #67) be built at the same time. There are no new dependencies.
- **Warnings hold no reminder text**, only the file name, a field label or a count. #59 can't print private titles by accident.
- **All 15 `ASSUMED:` decisions are in the plan.** Those marked `[data]` change the stored format. The main ones are in §3, and §7.1 describes the resulting rules.

### 4.2 Risks and gotchas
- **Not yet run on the real reminders.** All tests use invented data built from the scope's description of the layout. If the real files differ, the #59 run will list skipped files or warnings.
- **A reminder's `id` is its file name.** It's stable when the same files are imported again, but a fresh export can number them differently. Don't use it to match reminders between two exports.
- **Damaged bytes in a skipped file aren't reported.** The file is listed as `bad_layout` only. The Notes importer also adds an `encoding_repaired` warning in that case. Nothing is hidden, because the file is listed either way.
- **An unreadable file stops the import.** If Windows refuses to open a file, the error isn't caught here. #59 has to handle it, as for Notes.
- **The format becomes harder to change once ML-04 reads it.** Until then, changing it means editing this module and importing again.

## 5. Before merging

### 5.1 Anything the human should check
None of these can be checked from the code or the invented data, and none blocks the merge.

1. Did any reminder have a due time that matters? The export lost them all (§3.2). The scope already asks this.
2. Does any reminder outside the `recurring` list repeat? It wouldn't be marked (§3.1).
3. Does the importer read the real export correctly? Only your run of #59 can show that. Nothing uses the importer before then.

### 5.2 Finish notes
- `main` now has the Notes docs (PR #66), and this branch doesn't yet. Bring `main` in before applying §7.
- PR #67 may add lines to the same docs. Whichever merges later keeps both sets and takes the next free section number in the testing doc.

## 6. Manual testing for this branch

No existing rows in `docs/TESTING_AND_EVALUATION.md` change. Finish adds these as a new section (§7.3).

Run `npm run setup` first if the worktree has no `.venv`, then run everything in **Git Bash** from the root of this branch's worktree. The app doesn't need to be running. All reminders are invented and go into new temporary folders. Never point a row at a real `private/` folder. A `VIRTUAL_ENV ... will be ignored` warning from uv doesn't matter.

Define these helpers once per shell:

```bash
PUT() { N=RemindersExport; [ "$2" = 1 ] || N="$N-$2"; printf "=== REMINDER\nList: $3\nTitle: $4\nDue: $5\nCreated: 5 Dec 2031 at 8:41\xe2\x80\xafPM\nTags: $6\nParent: $7\nNotes: $8" > "$1/$N.txt"; }
RLOAD() { uv run --frozen python -c "import sys, json, pathlib
from miles.extract.reminders import import_reminders
d = import_reminders(pathlib.Path(sys.argv[1])).model_dump()
for r in d['records']: print(*(f + '=' + json.dumps(r[f]) for f in sys.argv[2:]))
print('skipped=' + json.dumps(d['skipped']), 'warnings=' + json.dumps(d['warnings']), sep='\n')" "$@"; }
RSTAGING() { uv run --frozen python -c "import sys, pathlib
from miles.extract.reminders import import_reminders
from miles.extract.staging import to_json_bytes
sys.stdout.buffer.write(to_json_bytes(import_reminders(pathlib.Path(sys.argv[1]))))" "$1"; }
```

- `PUT <folder> <number> <list> <title> <due> <tags> <parent> <notes>` writes one reminder file, with no newline at the end, as in the real export. Number 1 is `RemindersExport.txt` and number 2 is `RemindersExport-2.txt`. Values left out are blank, and `\n` starts a new line.
- `RLOAD <folder> <fields>` imports a folder and prints one line per reminder with the named fields, then `skipped=` and `warnings=`. Special characters print as codes, e.g. `\u00e9` is `é`.
- `RSTAGING <folder>` prints the exact staging file content.

Unless a row says otherwise, `RLOAD` output also ends with `skipped=[]` and `warnings=[]`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Every field is read from a file with no final newline, and a subtask is linked to its parent | `D=$(mktemp -d); PUT "$D" 1 'Example list' 'Example category'; PUT "$D" 2 'Example list' 'Example task' '20 Jan 2032 at 12:00\xe2\x80\xafAM' 'exampletag\nsecondtag' 'Example category' 'First line\nsecond line'; RLOAD "$D" id list title due_date due_time created tags parent_title parent_id notes` | Two lines: `id="RemindersExport.txt" list="Example list" title="Example category" due_date=null due_time=null created="2031-12-05T20:41" tags=[] parent_title=null parent_id=null notes=""`, then `id="RemindersExport-2.txt" list="Example list" title="Example task" due_date="2032-01-20" due_time=null created="2031-12-05T20:41" tags=["exampletag", "secondtag"] parent_title="Example category" parent_id="RemindersExport.txt" notes="First line\nsecond line"` | cli | ✅ auto: both lines exactly as expected, `parent_id` linked, no skips or warnings |
| 2 | Blank values are empty, with or without a space after the label, and give no warning | `D=$(mktemp -d); printf '=== REMINDER\nList:\nTitle: \nDue:\nCreated: \nTags:\nParent: \nNotes:' > "$D/RemindersExport.txt"; RLOAD "$D" list title due_date due_time created tags parent_title parent_id notes` | `list=null title=null due_date=null due_time=null created=null tags=[] parent_title=null parent_id=null notes=""` | cli | ✅ auto: all values null, `tags=[]`, `notes=""`, `warnings=[]` |
| 3 | A byte-order mark, Windows newlines and a final newline make no difference | `D=$(mktemp -d); mkdir "$D/a" "$D/b"; PUT "$D/a" 1 A Task '20 Jan 2032 at 2:30 PM' 'one\ntwo' '' 'First\nsecond'; printf '\xef\xbb\xbf=== REMINDER\r\nList: A\r\nTitle: Task\r\nDue: 20 Jan 2032 at 2:30 PM\r\nCreated: 5 Dec 2031 at 8:41 PM\r\nTags: one\r\ntwo\r\nParent: \r\nNotes: First\r\nsecond\r\n' > "$D/b/RemindersExport.txt"; RSTAGING "$D/a" > "$D/a.out"; RSTAGING "$D/b" > "$D/b.out"; cmp "$D/a.out" "$D/b.out" && echo same; grep '"notes"' "$D/a.out"` | `same`, then `"notes": "First\nsecond",` | cli | ✅ auto: printed `same`, then `"notes": "First\nsecond",` |
| 4 | Notes stay one text, including lines that look like labels, blank lines and a soft line break | `D=$(mktemp -d); PUT "$D" 1 A Task '' '' '' 'One\nParent: Example\nNotes: again\n\nsoft\xe2\x80\xa8break'; RLOAD "$D" parent_title notes` | `parent_title=null notes="One\nParent: Example\nNotes: again\n\nsoft\u2028break"` | cli | ✅ auto: `parent_title=null`, notes kept whole, including ` ` |
| 5 | Tags are one per line, trimmed, with blank ones dropped, and a tag may look like the notes label | `D=$(mktemp -d); PUT "$D" 1 A Task '' 'one\n two \n\nNotes: three' '' text; RLOAD "$D" tags notes` | `tags=["one", "two", "Notes: three"] notes="text"` | cli | ✅ auto: `tags=["one", "two", "Notes: three"] notes="text"` |
| 6 | The first line starting with `Parent:` ends the tags, so a second one makes the layout bad | `D=$(mktemp -d); PUT "$D" 1 A Task '' 'one\nParent: early' late; RLOAD "$D" id` | No `id=` line. `skipped=[{"file": "RemindersExport.txt", "reason": "bad_layout"}]`, then `warnings=[]` | cli | ✅ auto: no `id=` line, file skipped as `bad_layout`, `warnings=[]` |
| 7 | Only midnight counts as "no time" | `D=$(mktemp -d); PUT "$D" 1 A T '20 Jan 2032 at 12:00\xe2\x80\xafAM'; PUT "$D" 2 A T '20 Jan 2032 at 12:05\xe2\x80\xafAM'; PUT "$D" 3 A T '20 Jan 2032 at 12:00\xe2\x80\xafPM'; PUT "$D" 4 A T '20 Jan 2032 at 2:30\xe2\x80\xafPM'; RLOAD "$D" due_date due_time` | Four lines, all with `due_date="2032-01-20"`. `due_time` is `null`, `"00:05"`, `"12:00"`, `"14:30"` in that order | cli | ✅ auto: `due_time` null, `"00:05"`, `"12:00"`, `"14:30"`, all dated `2032-01-20` |
| 8 | Unreadable dates are empty, with a warning naming each field | `D=$(mktemp -d); printf '=== REMINDER\nList: A\nTitle: T\nDue: someday\nCreated: 2031-12-05\nTags: \nParent: \nNotes: ' > "$D/RemindersExport.txt"; RLOAD "$D" due_date due_time created` | `due_date=null due_time=null created=null`, `skipped=[]`, then `warnings=[{"code": "date_unparsed", "file": "RemindersExport.txt", "detail": "Due"}, {"code": "date_unparsed", "file": "RemindersExport.txt", "detail": "Created"}]` | cli | ✅ auto: all three null, `date_unparsed` warnings for `Due` then `Created` |
| 9 | Files come in number order, each list is counted separately, and a skipped file takes no position | `D=$(mktemp -d); PUT "$D" 11 B T11; PUT "$D" 2 B T2; PUT "$D" 1 A T1; PUT "$D" 10 A T10; : > "$D/RemindersExport-3.txt"; RLOAD "$D" title position list list_position` | `title="T1" position=1 list="A" list_position=1`, `title="T2" position=2 list="B" list_position=1`, `title="T10" position=3 list="A" list_position=2`, `title="T11" position=4 list="B" list_position=2`, then `skipped=[{"file": "RemindersExport-3.txt", "reason": "bad_layout"}]` and `warnings=[]` | cli | ✅ auto: order T1, T2, T10, T11 with the expected positions, file 3 skipped |
| 10 | A parent is found in the same list only, also when it isn't next to the child or comes after it | `D=$(mktemp -d); PUT "$D" 1 A Group; PUT "$D" 2 B Group; PUT "$D" 3 A Other; PUT "$D" 4 A Child '' '' Group; PUT "$D" 5 B Early '' '' Late; PUT "$D" 6 B Late; RLOAD "$D" title parent_id` | `parent_id` is null for `Group`, `Group`, `Other` and `Late`. `Child` has `parent_id="RemindersExport.txt"` and `Early` has `parent_id="RemindersExport-6.txt"`. `warnings=[]` | cli | ✅ auto: `Child` linked to file 1, `Early` to file 6, others null, no warnings |
| 11 | With several possible parents, the nearest earlier one is taken, with a warning | `D=$(mktemp -d); PUT "$D" 1 A Group; PUT "$D" 2 A Group; PUT "$D" 3 A Other; PUT "$D" 4 A Child '' '' Group; PUT "$D" 5 A Group; RLOAD "$D" title parent_id` | `Child` has `parent_id="RemindersExport-2.txt"`, and the others have null. `warnings=[{"code": "parent_ambiguous", "file": "RemindersExport-4.txt", "detail": "3"}]` | cli | ✅ auto: `Child` linked to file 2, `parent_ambiguous` with detail `"3"` |
| 12 | With several possible parents that all come later, the nearest is taken, with a warning | `D=$(mktemp -d); PUT "$D" 1 A Child '' '' Group; PUT "$D" 2 A Group; PUT "$D" 3 A Group; RLOAD "$D" title parent_id` | `Child` has `parent_id="RemindersExport-2.txt"`, and the others have null. `warnings=[{"code": "parent_ambiguous", "file": "RemindersExport.txt", "detail": "2"}]` | cli | ✅ auto: `Child` linked to file 2, `parent_ambiguous` with detail `"2"` |
| 13 | A parent title that matches nothing, differs in case or is the reminder's own title gives no link, but is kept | `D=$(mktemp -d); PUT "$D" 1 A Group; PUT "$D" 2 A Two '' '' Missing; PUT "$D" 3 A Three '' '' group; PUT "$D" 4 A Same '' '' Same; RLOAD "$D" title parent_title parent_id` | Lines 2 to 4 have `parent_title` `"Missing"`, `"group"` and `"Same"`, each with `parent_id=null`. `warnings` has three entries with code `parent_not_found` and detail `""`, for `RemindersExport-2.txt`, `-3.txt` and `-4.txt` in that order | cli | ✅ auto: titles kept, all `parent_id` null, three `parent_not_found` warnings for files 2, 3, 4 |
| 14 | Only the `recurring` list is marked as repeating, with or without a due date | `D=$(mktemp -d); DUE='20 Jan 2032 at 12:00 AM'; PUT "$D" 1 recurring T; PUT "$D" 2 ' RECURRING ' T "$DUE"; PUT "$D" 3 'recurring items' T "$DUE"; PUT "$D" 4 'Example list' T "$DUE"; RLOAD "$D" list repeat_unknown repeat completed` | `list` is `"recurring"`, `" RECURRING "`, `"recurring items"`, `"Example list"`, with `repeat_unknown` `true`, `true`, `false`, `false`. Every line ends with `repeat=null completed=false` | cli | ✅ auto: `repeat_unknown` true, true, false, false; every line `repeat=null completed=false` |
| 15 | Files with a broken layout are skipped and listed, and the good ones are still read | `D=$(mktemp -d); for n in 1 2 3 4 5 7; do PUT "$D" $n A T$n; done; F="$D/RemindersExport"; sed -i '1s/$/ /' "$F-2.txt"; sed -i 's/^Due:/X:/; s/^Created:/Due:/; s/^X:/Created:/' "$F-3.txt"; sed -i '/^Parent:/d' "$F-4.txt"; sed -i '/^Parent:/a extra' "$F-5.txt"; : > "$F-6.txt"; RLOAD "$D" title position` (2: a space after the first line; 3: two labels swapped; 4: no parent line; 5: an extra line before the notes; 6: empty) | `title="T1" position=1`, `title="T7" position=2`, then `skipped` lists `RemindersExport-2.txt` to `RemindersExport-6.txt` in order, each with reason `bad_layout`. `warnings=[]` | cli | ✅ auto: T1 and T7 read as positions 1 and 2, files 2 to 6 skipped as `bad_layout` |
| 16 | Damaged characters are repaired and reported | `D=$(mktemp -d); PUT "$D" 1 A 'caf\xe9' '' '' '' 'na\xefve'; RLOAD "$D" title notes encoding_repaired` | `title="caf\u00e9" notes="na\u00efve" encoding_repaired=true`, `skipped=[]`, then `warnings=[{"code": "encoding_repaired", "file": "RemindersExport.txt", "detail": "2"}]` | cli | ✅ auto: both values repaired, `encoding_repaired` warning with detail `"2"` |
| 17 | A missing folder, or one with no text files, fails with a clear reason | `D=$(mktemp -d); RLOAD "$D/missing" id; touch "$D/Other.csv"; RLOAD "$D" id` | Two error traces. The first ends with `SourceFailed: input folder not found`, the second with `SourceFailed: no input files`. No `skipped=` line is printed | cli | ✅ auto: traces end with `input folder not found` and `no input files`, no `skipped=` line |
| 18 | The staging content has the agreed shape, is the same every time, and the import changes no input | `D=$(mktemp -d); mkdir "$D/in"; PUT "$D/in" 1 'Example list' 'Example task'; cksum "$D/in/"*; RSTAGING "$D/in" > "$D/1.out"; RSTAGING "$D/in" > "$D/2.out"; cmp "$D/1.out" "$D/2.out" && echo same; cksum "$D/in/"*; ls "$D/in"; cat "$D/1.out"` | `same`, with an identical checksum line before and after it, then only `RemindersExport.txt`. The JSON has `schema_version` 1, `source` `apple_reminders`, `records`, `skipped`, `warnings` in that order. The record's keys are `id`, `position`, `list`, `list_position`, `title`, `due_date`, `due_time`, `created`, `tags`, `parent_title`, `parent_id`, `notes`, `completed`, `repeat`, `repeat_unknown`, `encoding_repaired` in that order | cli | ✅ auto: `same`, identical checksums, one file in the folder, all keys in the expected order |
| 19 | No shared code or dependency changed (this PR only) | `git fetch origin; git diff --name-status origin/main...HEAD -- src tests pyproject.toml uv.lock` | Exactly three lines, all starting with `A` (added): `src/miles/extract/reminders.py`, `tests/synthetic_exports/reminders.py`, `tests/test_extract_reminders.py` | cli | ✅ auto: exactly the three `A` lines, with `origin/main` at 8a37739 |
| 20 | The full check passes on Windows (CI covers only Linux) | On Windows 11: `npm run check; echo "exit $?"` | ruff prints `All checks passed!`, pytest and vitest each report that all tests passed, Vite reports a build into `dist/`, and the last line is `exit 0` | cli | ✅ auto: ruff passed, pytest 192 passed, vitest 2 passed, Vite built `dist/`, `exit 0` |

### Verification run
- Commit: a6d8340 · Date: 2026-12-14 · Result: PASS
- ✅ 20 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- Tested on the branch as it stands, without `main`'s newer commits (PRs #66 and #67). No row's result was affected by them.

## 7. Proposed doc changes

Drafted here only. Finish applies them.

### 7.1 New file `docs/extract-reminders.md`

Full text:

````markdown
# The Apple Reminders importer

`miles.extract.reminders` turns a folder of exported Apple Reminders, one text file per open reminder, into the `apple_reminders` staging document (ML-03, epic #4). `import_reminders(folder)` returns a `RemindersDocument` and writes and prints nothing. The command that runs it and writes the file is #59. The shared rules for decoding, dates, file order and the staging file are in [`extract-package.md`](extract-package.md). (From PR #65, issue #56.)

## How a file is read

Every `.txt` file directly in the folder is read, in numeric file order. A missing folder, or one with no `.txt` file, raises `SourceFailed`. An `OSError` while reading a file propagates.

Invented example (there is a narrow no-break space, U+202F, before `AM` and `PM`, and no newline at the end of the file):

```
=== REMINDER
List: Example list
Title: Example task
Due: 20 Jan 2032 at 12:00 AM
Created: 5 Dec 2031 at 8:41 PM
Tags: exampletag
secondtag
Parent: Example category
Notes: First line of notes
second line of notes
```

Files are read by the fixed order of the labels, never by searching for them, because tags and notes can hold lines that look like labels:

1. Line 1 is exactly `=== REMINDER`.
2. Lines 2 to 6 start with `List:`, `Title:`, `Due:`, `Created:` and `Tags:`, in that order.
3. Tags continue, one per line, until the first line that starts with `Parent:`.
4. The next line starts with `Notes:`. Everything from there to the end of the file is notes.

A file that doesn't fit, including an empty one, gives no record and is listed in `skipped` as `bad_layout`. The other files are still read. Labels must match exactly, because a wrong guess would look like real data.

One newline at the end of the file is ignored. The label and one space after it are removed from a value, and the space may be missing.

## Record

The example above, given that `RemindersExport.txt` is titled `Example category` in the same list:

```json
{
  "id": "RemindersExport-2.txt",
  "position": 2,
  "list": "Example list",
  "list_position": 2,
  "title": "Example task",
  "due_date": "2032-01-20",
  "due_time": null,
  "created": "2031-12-05T20:41",
  "tags": ["exampletag", "secondtag"],
  "parent_title": "Example category",
  "parent_id": "RemindersExport.txt",
  "notes": "First line of notes\nsecond line of notes",
  "completed": false,
  "repeat": null,
  "repeat_unknown": false,
  "encoding_repaired": false
}
```

- `id` is the file name.
- `position` is the place among all records, and `list_position` the place among the records of the same list. Both start at 1 and follow file order. The export mixes the lists together, so use `list_position` for the order within a list. A skipped file takes no position.
- `list`, `title`, `parent_title` and `notes` are kept as written, including any extra spaces. A value of only whitespace is null, or `""` for `notes`.
- `tags` have surrounding whitespace removed, and blank ones are dropped. No tags gives `[]`.
- `due_time` is `HH:MM`, or null if the due time is 12:00 AM, which the export writes when there is no time.
- `due_date`, `due_time` and `created` are null if blank or unreadable. Only an unreadable value adds a warning.
- `completed` is always false, because only open reminders were exported.
- `repeat` is always null, because the export doesn't hold repeat settings. `repeat_unknown` is true for every record in the list named `recurring` (`RECURRING_LIST_NAME`), ignoring case and surrounding spaces. The due date plays no part, because other lists can have due dates too.
- `encoding_repaired` is true if the file had invalid bytes.

## Parent links

The export gives only the parent's title. Links are resolved after all files are read. `parent_id` is the id of another record in the same list whose title is exactly `parent_title`:

- One match is taken, wherever it is in the order.
- Of several, the nearest earlier one is taken, or the nearest later one if none is earlier, with a warning.
- With no match, `parent_id` is null, with a warning.

`parent_title` is always kept. Links aren't checked for loops or depth.

## Codes

| Kind | Code | `detail` |
|---|---|---|
| skip reason | `bad_layout` | (none) |
| warning | `encoding_repaired` | how many bytes were repaired, e.g. `"2"` |
| warning | `date_unparsed` | `Due` or `Created` |
| warning | `parent_ambiguous` | how many records matched, e.g. `"2"` |
| warning | `parent_not_found` | `""` |

Warnings about a file's own content come first, in file order, then the parent warnings. They never hold a title, list name or tag, so they are safe to print. A skipped file gets no `encoding_repaired` warning, unlike in the Notes importer.

## Known limits

- A reminder really due at 12:00 AM can't be told from one with no due time.
- A repeating reminder outside the `recurring` list isn't marked.
- The text of an unreadable date isn't kept. The warning names the file and field, and the original export still has it.
- `id` and the positions are stable when the same files are imported again, but not between two exports.
- Tested with invented data only. The first check against the real reminders is the owner's run of #59.

The record shape is cheap to change only until ML-04 (#10) reads it: edit this module and import again.

## Tests

`tests/synthetic_exports/reminders.py` builds reminder files as bytes in the real layout. `write_reminders(folder, exports)` names them as the real export does.
````

### 7.2 Link from `docs/extract-package.md`

On `main`, the first paragraph now ends with the sentence that links to `extract-notes.md`. Add after it:

```markdown
The Reminders importer's are in [`extract-reminders.md`](extract-reminders.md).
```

If #67 has already added a sentence for its importer, put the links together.

### 7.3 `docs/TESTING_AND_EVALUATION.md`

- Add a section after section 6, at the next free number: "Manual Reminders Importer Testing (dev/test-only)", with a matching Contents entry. Its intro: "Covers the Apple Reminders importer, `miles.extract.reminders` (PR #65, issue #56). See [`extract-reminders.md`](extract-reminders.md) for the rules. The automated tests cover most of this too."
- Copy in the setup text, helpers and table from §6. Leave out row 19, which only makes sense for this PR, row 20, which other sections already have, and the `#` and `Verified` columns. Change "this branch's worktree" to "a clean worktree".
- `## Local verification setup` needs no change.

### 7.4 `docs/TODO.md`, under "Data extraction (ML-03)"

Change the existing #59 entry about `import_notes` to cover both importers:

```markdown
- **#59: handle `OSError` from `import_notes` and `import_reminders`.** A file that can't be read stops the whole import, because the importers don't catch the error. (From PR #66 and PR #65.)
```

## 8. Ready to merge? / Suggested further changes?

**Ready to merge**, once the rows in §6 pass and Finish commits §7. No further changes are suggested. The points in §5.1 are for the first real run and ML-04, and don't block this PR.
