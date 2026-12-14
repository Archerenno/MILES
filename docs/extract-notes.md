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

`parse_line` is public so tests can check single lines. Other code uses `import_notes`.

## Known limits

- `✓` as ticked and `◦` as not ticked is an assumption. `body` keeps the original marker.
- Prose starting with `- ` or `1. ` is marked as a list item. A wrongly marked line gives no warning.
- A `Word: value` line directly under the title, with no blank line before it, is read as a header.
- The text of an unreadable date isn't kept. The warning names the file and field, and the original export still has it.
- Spaces, U+00A0 and U+2028 at either end of a line are only in `body`, not in `lines`.
- No nesting level is recorded, and a cut-off title isn't joined to its body.
- `id` is stable when the same files are imported again, but not between two exports.
- Tested with invented data only. The first check against the real notes is the owner's run of #59.

The record shape is cheap to change only until ML-04 (#10) reads it: edit this module and import again.

## Tests

`tests/synthetic_exports/notes.py` builds note files as bytes. `write_sample_notes(folder)` writes a small set with no skipped file and one `encoding_repaired` warning, for tests that need a clean run.
