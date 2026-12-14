# PR #66: Apple Notes importer

Pre-merge summary. Issue #55, task T3 of epic #4 (ML-03, one-off data extraction). Branch `feat/issue-55-notes-importer`, plan `plan/issue-55-notes-importer.md`. Review: approved in round 1. CI: green.

## 1. Criticality
Criticality: med

- Technical risk: med. One acceptance criterion (the shared files and the dependencies are unchanged) has no automated test, only row 14 of §6. Otherwise the code is one new, isolated, well-tested module that nothing calls yet. It reads a folder and returns data, and it writes, deletes and sends nothing. If it were wrong, ML-04 would later get wrong list items or dates. Reverting or fixing the PR and importing again would put that right, because the original exports are never changed.
- Design decisions: low. The owner can't see or run anything new until the import command (#59). The decisions in §3 only fill in details of a format the epic's scope already fixed.
- Considered higher: high for technical risk, because this sets a format that will hold real data. It doesn't apply: no real data is stored in it yet, and staging can be rebuilt from the exports at any time.
- Criteria resting only on testing-table rows: row 14

The criterion "permanent documentation is updated" isn't met yet. Finish meets it by committing §7.1. No row can check it before then.

## 2. What was built

### 2.1 The problem
The owner's Apple Notes were exported once, as one text file per note. ML-04 (#10) will draft MILES systems from them, so it needs each note's title, folder, dates and text as structured data, with nothing lost. The shared base (#54) could decode files, read dates and write a staging file, but nothing could read a note.

### 2.2 Reading a folder of notes
Given a folder, the importer reads every `.txt` file directly inside it, in the order of the numbers in the file names (2 before 10), and returns one `apple_notes` document. The document lists the imported notes, the files it had to skip and anything it had to repair. This is `import_notes` in `src/miles/extract/notes.py`.

A file whose first line isn't `# <title>` is skipped and listed as `missing_header`, so one odd file never stops the rest. If the folder is missing or has no text files, the whole import fails with a clear reason instead of giving an empty result that looks like success.

### 2.3 Reading one note
The lines under the title give the folder, created date and modified date. Any other label, such as `Source:`, is kept as an extra header rather than dropped. A date that can't be read becomes empty, with a warning naming the file and field. Guessing would store a wrong date that looks real.

Everything after the header is the note's body, kept exactly as exported, including trailing spaces, blank lines and unusual characters. Only the blank line after the header and one final newline are left out. Characters that were damaged in the export are repaired, and the note is flagged. The body is the source of truth.

### 2.4 The parsed lines view
Beside the body, each note has a list with one entry per line, marking it as plain text, a bullet, a checklist item (ticked or not), a numbered item or blank. This saves later code from working out the markers again. If a line is marked wrongly, nothing is lost, because the body still has the original.

### 2.5 Test data
`tests/synthetic_exports/notes.py` builds invented note files, including a small sample set that imports with no skipped file. #59 can use it to test a normal run.

### 2.6 Built vs. planned
The code matches the plan, with no divergence found. `docs/extract-notes.md` isn't in the PR yet, because the pipeline drafts permanent docs here and commits them at Finish. The plan added no link to it and no manual-testing section. This summary proposes both (§7.2, §7.3).

## 3. Design decisions

None changes what the owner sees today. These affect what ML-04 will receive, largest first. The component is the staging data, which is an intermediate step and not a core part of the product. Before this PR there was no structured form of the notes at all.

### 3.1 `✓` means ticked and `◦` means not ticked
Chosen by the scope (§3.6). If it's wrong, finished items would look unfinished, or the reverse, when systems are drafted. The body keeps the original marker.

### 3.2 Prose that looks like a list is marked as a list
A line starting with `- ` or `1. ` counts as a list item even if it was meant as a sentence. Chosen by the scope, because the two can't be told apart. A line indented by two tabs counts as plain text (planner, `ASSUMED:`), because the scope found at most one leading tab in the real exports.

### 3.3 When the header ends
A line like `Reminder: example text` directly under the title, with no blank line between, is read as a header. It's kept as an extra header, not in the body. If a label appears twice, the second one starts the body, so neither value is lost (planner, `ASSUMED:`). The alternative, overwriting the first value, would lose data.

### 3.4 The text of an unreadable date isn't kept
Only the warning says which file and field it was (planner, `ASSUMED:`). The original export still has the text. This matters only if the real run shows `date_unparsed` warnings.

### 3.5 Absent and blank are different
A missing `Folder:` line gives null, and a blank one gives empty text (planner, `ASSUMED:`). A blank date gives null with no warning.

## 4. Technical notes

### 4.1 Choices
- **One model per kind of line.** A plain text line has no `marker` or `checked` key at all, as in the scope's example. A single shared model would have written nulls on most lines of every note.
- **`parse_line` is public** so tests can check odd lines directly. Other code should use `import_notes`.
- **Nothing shared was edited.** Decoding, line splitting, dates and file order come from #54. This lets #56 (PR #65) and #57 (PR #67) be built at the same time without conflicts. There are no new dependencies.
- **All 19 `ASSUMED:` decisions are in the plan.** Those marked `[data]` change the stored format. The main ones are in §3, and §7.1 describes the resulting rules.

### 4.2 Risks and gotchas
- **Not yet run on the real notes.** All tests use invented data built from the scope's description of the layout. If the real files differ, the owner may see skipped files or warnings in the #59 run. A wrongly tagged line gives no warning.
- **The format becomes harder to change once ML-04 reads it.** Until then, changing it means editing this module and importing again.
- **A note's `id` is its file name.** It's stable when the same files are imported again, but a fresh export can number notes differently. Don't use it to match notes between two exports.
- **An unreadable file stops the import.** If Windows refuses to open a file, the error isn't caught here. #59 has to handle it.

## 5. Before merging

### 5.1 Anything the human should check
1. Are `✓` and `◦` ticked and unticked checklist items in your notes (§3.1)? This can't be checked from the code or the invented data. It doesn't block the merge, and correcting it later is a small change plus a re-import.
2. Does the importer read the real export correctly? Only your run of #59 can show that. It doesn't block the merge, because nothing uses the importer before then.

### 5.2 Finish notes
PRs #65 and #67 may also add lines to `docs/extract-package.md`, `docs/TESTING_AND_EVALUATION.md` and `docs/TODO.md`. Whichever merges later should keep both sets of lines and take the next free section number in the testing doc.

## 6. Manual testing for this branch

No existing rows in `docs/TESTING_AND_EVALUATION.md` change. Finish adds these as a new section (§7.3).

Run `npm run setup` first if the worktree has no `.venv`, then run everything in **Git Bash** from the root of this branch's worktree. The app doesn't need to be running. All notes are invented and go into new temporary folders. Never point a row at a real `private/` folder. A `VIRTUAL_ENV ... will be ignored` warning from uv doesn't matter.

Define these helpers once per shell:

```bash
IMPORT() { uv run --frozen python -c "import sys, json, pathlib
from miles.extract.notes import import_notes
d = import_notes(pathlib.Path(sys.argv[1])).model_dump()
for r in d['records']: print(*(f + '=' + json.dumps(r[f]) for f in sys.argv[2:]), sep='\n')
print('skipped=' + json.dumps(d['skipped']), 'warnings=' + json.dumps(d['warnings']), sep='\n')" "$@"; }
NOTE() { D=$(mktemp -d); printf "$1" > "$D/NotesExport.txt"; shift; IMPORT "$D" "$@"; }
STAGING() { uv run --frozen python -c "import sys, pathlib
from miles.extract.notes import import_notes
from miles.extract.staging import to_json_bytes
sys.stdout.buffer.write(to_json_bytes(import_notes(pathlib.Path(sys.argv[1]))))" "$1"; }
```

- `IMPORT <folder> <fields>` imports a folder and prints the named fields of each note, then `skipped=` and `warnings=`. Special characters print as codes: `\u2043` is `⁃`, `\u2022` is `•`, `\u25e6` is `◦`, `\u2713` is `✓`, `\u2013` is `–`.
- `NOTE <text> <fields>` writes one note to a new folder and does the same.
- `STAGING <folder>` prints the exact staging file content.

Unless a row says otherwise, `IMPORT` and `NOTE` output also ends with `skipped=[]` and `warnings=[]`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Title, folder and dates are read, with a narrow or an ordinary space before PM | `NOTE '# Example note\nFolder: Notes\nCreated: 3 Jun 2031 at 7:02\xe2\x80\xafPM\nModified: 3 Jun 2031 at 7:02 PM\n\nText\n' title folder created modified extra_headers body` | `title="Example note"`, `folder="Notes"`, `created="2031-06-03T19:02"`, `modified="2031-06-03T19:02"`, `extra_headers={}`, `body="Text"` | cli | ✅ auto: title, folder, both dates `2031-06-03T19:02`, `{}` and body `Text` all as expected |
| 2 | Another header is kept, and missing dates are null | `NOTE '# Example\nFolder: Notes\nSource: an invented page\n\nText\n' created modified extra_headers` | `created=null`, `modified=null`, `extra_headers={"Source": "an invented page"}` | cli | ✅ auto: both dates null, `Source` kept in `extra_headers` |
| 3 | A title-only note has an empty body, and a cut-off title is kept as written | `NOTE '# Example cut-off ti\xe2\x80\xa6\nFolder: Notes\n' title body lines` | `title="Example cut-off ti\u2026"`, `body=""`, `lines=[]` | cli | ✅ auto: title ends `ti\u2026`, body `""`, lines `[]` |
| 4 | The body keeps soft breaks, fixed spaces, blank lines and trailing spaces | `NOTE '# Example\n\nSoft\xe2\x80\xa8break\n\nFixed\xc2\xa0space\nTwo spaces  \n\n' body lines` | `body="Soft\u2028break\n\nFixed\u00a0space\nTwo spaces  \n"`. `lines` has 5 entries of kind text, blank, text, text, blank, and the first has text `Soft\u2028break` | cli | ✅ auto: body matches exactly; 5 lines: text (`Soft\u2028break`), blank, text, text, blank |
| 5 | Every list marker is recognised | `NOTE '# Example\n\n\t\xe2\x81\x83\tA\n\xe2\x80\xa2\t\tB\n\xe2\x97\xa6 C\n\t\xe2\x9c\x93\tD\n\xe2\x80\x93 E\n- F\n\t12.\tG\n' lines` | 7 entries, A to G: bullet `\u2043`, bullet `\u2022`, check `\u25e6` with `"checked": false`, check `\u2713` with `"checked": true`, bullet `\u2013`, bullet `-`, numbered `12.` | cli | ✅ auto: 7 entries A to G with the expected kinds, markers and `checked` values |
| 6 | Lines that only resemble list items stay text | `NOTE '# Example\n\n-5 degrees\n3.5 hours\n\t\t- two tabs\n \t \n' lines` | 4 entries: text `-5 degrees`, text `3.5 hours`, text `- two tabs`, then a blank one with text `""` | cli | ✅ auto: 3 text entries as listed, then a blank with text `""` |
| 7 | A damaged character is repaired and reported, and the text around it is fine | `NOTE '# Example\nCreated: 3 Jun 2031 at 7:02 PM\n\n\t\xe2\x81\x83\tIt\x92s here\n' created lines encoding_repaired` | `created="2031-06-03T19:02"`, one bullet `\u2043` with text `It\u2019s here`, `encoding_repaired=true`, and `warnings=[{"code": "encoding_repaired", "file": "NotesExport.txt", "detail": "1"}]` | cli | ✅ auto: date read, bullet `It\u2019s here`, `encoding_repaired=true`, one warning with detail `1` |
| 8 | An unreadable date is null with a warning, and a blank date is null without one | `NOTE '# Example\nCreated: tomorrow\nModified:\n\nText\n' created modified` | `created=null`, `modified=null`, and exactly one warning: `warnings=[{"code": "date_unparsed", "file": "NotesExport.txt", "detail": "Created"}]` | cli | ✅ auto: both null, exactly one `date_unparsed` warning for `Created` |
| 9 | A repeated header label starts the body | `NOTE '# Example\nSource: a\nSource: b\nText\n' extra_headers body` | `extra_headers={"Source": "a"}`, `body="Source: b\nText"` | cli | ✅ auto: `{"Source": "a"}`, body `Source: b\nText` |
| 10 | Files come in number order, same-title notes are both kept, and files without a title line are skipped | `D=$(mktemp -d); for n in "" -10 -2 -3; do printf '# Same title\n\nText%s\n' "$n" > "$D/NotesExport$n.txt"; done; printf '#No space\n' > "$D/NotesExport-4.txt"; : > "$D/NotesExport-5.txt"; IMPORT "$D" id title` | `id` values in this order: `NotesExport.txt`, `NotesExport-2.txt`, `NotesExport-3.txt`, `NotesExport-10.txt`, each with `title="Same title"`. Then `skipped=[{"file": "NotesExport-4.txt", "reason": "missing_header"}, {"file": "NotesExport-5.txt", "reason": "missing_header"}]` | cli | ✅ auto: order is none, -2, -3, -10, all titled `Same title`; -4 and -5 skipped as `missing_header` |
| 11 | A missing folder, or one with no text files, fails with a clear reason | `D=$(mktemp -d); IMPORT "$D/missing" id; touch "$D/Other.csv"; IMPORT "$D" id` | Two error traces. The first ends with `SourceFailed: input folder not found`, the second with `SourceFailed: no input files`. No `skipped=` line is printed | cli | ✅ auto: two traces ending `input folder not found` and `no input files`; no `skipped=` line |
| 12 | A byte-order mark and Windows newlines make no difference | `D=$(mktemp -d); mkdir "$D/a" "$D/b"; printf '# Example\nFolder: Notes\n\nOne \n\t-\tTwo\n' > "$D/a/N.txt"; printf '\xef\xbb\xbf# Example\r\nFolder: Notes\r\n\r\nOne \r\n\t-\tTwo\r\n' > "$D/b/N.txt"; STAGING "$D/a" > "$D/a.out"; STAGING "$D/b" > "$D/b.out"; cmp "$D/a.out" "$D/b.out" && echo same; grep '"body"' "$D/a.out"` | `same`, then `"body": "One \n\t-\tTwo",` | cli | ✅ auto: `same`, then `"body": "One \n\t-\tTwo",` |
| 13 | The staging content has the agreed shape, is the same every time, and the import changes no input | `D=$(mktemp -d); mkdir "$D/in"; printf '# Example note\nFolder: Notes\n\nIntro line\n\t-\tFirst point\n' > "$D/in/NotesExport-2.txt"; cksum "$D/in/"*; STAGING "$D/in" > "$D/1.out"; STAGING "$D/in" > "$D/2.out"; cmp "$D/1.out" "$D/2.out" && echo same; cksum "$D/in/"*; ls "$D/in"; cat "$D/1.out"` | `same`, with an identical checksum line before and after it, then only `NotesExport-2.txt`. The JSON has `schema_version` 1, `source` `apple_notes`, `records`, `skipped`, `warnings` in that order. The record's keys are `id`, `title`, `folder`, `created`, `modified`, `extra_headers`, `body`, `lines`, `encoding_repaired` in that order. The text line has only `kind` and `text`, and the bullet also has `marker` | cli | ✅ auto: `same`, identical checksums before and after, only `NotesExport-2.txt`; keys and order as expected |
| 14 | No shared code or dependency changed (this PR only) | `git fetch origin; git diff --name-status origin/main...HEAD -- src tests pyproject.toml uv.lock` | Exactly three lines, all starting with `A` (added): `src/miles/extract/notes.py`, `tests/synthetic_exports/notes.py`, `tests/test_extract_notes.py` | cli | ✅ auto: exactly the three `A` lines listed |
| 15 | A realistic amount of notes imports quickly | `uv run --frozen python -c "import sys, time, pathlib; from miles.extract.notes import import_notes; p = pathlib.Path(sys.argv[1]); [(p / f'N-{n}.txt').write_bytes(b'# Example\n\n' + b'- item\n' * (17000 if n == 700 else 20)) for n in range(1, 701)]; t = time.perf_counter(); d = import_notes(p); print(len(d.records), len(d.records[-1].body), time.perf_counter() - t < 5)" "$(mktemp -d)"` | `700 118999 True` (700 notes, one of about 120 KB, in under 5 seconds) | cli | ✅ auto: printed `700 118999 True` |

### Verification run
- Commit: 7862bf5 · Date: 2026-12-14 · Result: PASS
- ✅ 15 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 7. Proposed doc changes

Drafted here only. Finish applies them.

### 7.1 New file `docs/extract-notes.md`

Full text:

````markdown
# The Apple Notes importer

`miles.extract.notes` turns a folder of exported Apple Notes, one text file per note, into the `apple_notes` staging document (ML-03, epic #4). `import_notes(folder)` returns a `NotesDocument` and writes and prints nothing. The command that runs it and writes the file is #59. The shared rules for decoding, dates, file order and the staging file are in [`extract-package.md`](extract-package.md). (From PR #66, issue #55.)

## How a file is read

Every `.txt` file directly in the folder is read, in numeric file order. A missing folder, or one with no `.txt` file, raises `SourceFailed`. An `OSError` while reading a file propagates.

1. **Title.** Line 1 must start with `# `. The rest of the line is the title, exactly as written, so a cut-off title keeps its `…`. Any other first line, or an empty file, puts the file in `skipped` as `missing_header`.
2. **Header.** The next lines are header lines while they look like `Word: value` or `Word:`, where the word is ASCII letters only. `Folder`, `Created` and `Modified` fill their fields, and any other label goes into `extra_headers`. Labels match with their exact case. A repeated label ends the header and starts the body, so neither value is lost.
3. **Blank line.** One exactly empty line after the header is dropped. A second one, or a line of spaces, is part of the body.
4. **Body.** The rest is `body`, unchanged except that one final newline is removed.

## Record

```json
{
  "id": "NotesExport-2.txt",
  "title": "Example note",
  "folder": "Notes",
  "created": "2031-06-03T19:02",
  "modified": "2031-11-14T10:15",
  "extra_headers": {},
  "body": "Intro line\n\t⁃\tFirst point\n\t✓\tDone thing",
  "lines": [
    {"kind": "text", "text": "Intro line"},
    {"kind": "bullet", "marker": "⁃", "text": "First point"},
    {"kind": "check", "marker": "✓", "text": "Done thing", "checked": true}
  ],
  "encoding_repaired": false
}
```

- `id` is the file name.
- `folder` is null if the header is absent and `""` if it's blank.
- `created` and `modified` are null if absent, blank or unreadable. Only an unreadable one adds a `date_unparsed` warning, with the label (`Created` or `Modified`) as `detail`.
- `extra_headers` keeps the order of the file. Header values have surrounding whitespace removed.
- `encoding_repaired` is true if the file had invalid bytes. The document then also gets an `encoding_repaired` warning with their count. A skipped file with invalid bytes gets the warning too.

## Lines view

`body` is the source of truth. `lines` is a parsed view of it with one entry per body line, and is `[]` for an empty body. A marker counts after at most one leading tab, or any number of leading spaces, and only if a tab or an ordinary space follows it.

| `kind` | The line starts with | Fields besides `kind` and `text` |
|---|---|---|
| `bullet` | `⁃`, `•`, `–` or `-` | `marker` |
| `check` | `✓` (ticked) or `◦` (not ticked) | `marker`, `checked` |
| `numbered` | digits and a full stop | `marker`, e.g. `1.` |
| `blank` | nothing but whitespace | none; `text` is `""` |
| `text` | anything else | none |

`text` has the marker and surrounding whitespace removed. Each kind is its own model, so a key that doesn't apply is left out and not written as null.

## Known limits

- `✓` as ticked and `◦` as not ticked is an assumption. `body` keeps the original marker.
- Prose starting with `- ` or `1. ` is marked as a list item.
- A `Word: value` line directly under the title, with no blank line before it, is read as a header.
- The text of an unreadable date isn't kept. The warning names the file and field, and the original export still has it.
- Spaces, U+00A0 and U+2028 at either end of a line are only in `body`, not in `lines`.
- No nesting level is recorded, and a cut-off title isn't joined to its body.
- `id` is stable when the same files are imported again, but not between two exports.
- Tested with invented data only. The first check against the real notes is the owner's run of #59.

## Tests

`tests/synthetic_exports/notes.py` builds note files as bytes. `write_sample_notes(folder)` writes a small set with no skipped file and one `encoding_repaired` warning, for tests that need a clean run.
````

### 7.2 Link from `docs/extract-package.md`

Add to the end of the first paragraph, after "(From PR #63, issue #54.)":

```markdown
The Notes importer's parsing rules and record shape are in [`extract-notes.md`](extract-notes.md).
```

If #65 or #67 has already added a similar sentence for its importer, put the links together.

### 7.3 `docs/TESTING_AND_EVALUATION.md`

- Add a section after section 5, at the next free number: "Manual Notes Importer Testing (dev/test-only)", with a matching Contents entry. Its intro: "Covers the Apple Notes importer, `miles.extract.notes` (PR #66, issue #55). See [`extract-notes.md`](extract-notes.md) for the rules. The automated tests cover most of this too."
- Copy in the setup text, helpers and table from §6. Leave out row 14, which only makes sense for this PR, and the `#` and `Verified` columns. Change "this branch's worktree" to "a clean worktree".
- `## Local verification setup` needs no change.

### 7.4 `docs/TODO.md`, under "Data extraction (ML-03)"

```markdown
- **#59: handle `OSError` from `import_notes`.** A note file that can't be read stops the whole import, because the importer doesn't catch the error. (From PR #66.)
- **Confirm what `✓` and `◦` mean in the real notes.** The importer reads them as ticked and unticked. Check this on the owner's first run of #59. (From PR #66.)
```

## 8. Ready to merge? / Suggested further changes?

**Ready to merge**, once the rows in §6 pass and Finish commits §7. No further changes are suggested. The two points in §5.1 are for the first real run and don't block this PR.
